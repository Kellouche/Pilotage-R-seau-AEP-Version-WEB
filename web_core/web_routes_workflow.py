from datetime import datetime
from pathlib import Path
import json
import os
import re
import shutil
import zipfile
import xml.etree.ElementTree as ET

from flask import Blueprint, jsonify, request

from core.decision_readiness import evaluate_data_readiness
from core.decision_intelligence import build_workflow_readiness_gate, indicateurs_scenario
from core.project_manager import ensure_units_reference
from web_core.garde_simulation import MESSAGE_DEJA_EN_COURS, simulation_en_cours
from scripts.visualize_branches_critiques import create_map as create_critical_profiles_map


_ALLOWED_DOC_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".xls", ".json", ".txt", ".csv"}
_DEFAULT_THRESHOLDS = {
    "pressure_min": 20.0,
    "pressure_max": 70.0,
    "velocity_min": 0.30,
    "velocity_max": 2.00,
}


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", str(name or "").strip())
    return cleaned or "document"


def _extract_text_from_document(file_path: Path, ext: str) -> str:
    ext = ext.lower()
    if ext in {".txt", ".csv"}:
        return file_path.read_text(encoding="utf-8-sig", errors="ignore")
    if ext == ".json":
        try:
            obj = json.loads(file_path.read_text(encoding="utf-8-sig", errors="ignore"))
            return json.dumps(obj, ensure_ascii=False, indent=2)
        except Exception:
            return file_path.read_text(encoding="utf-8-sig", errors="ignore")
    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(str(file_path))
        chunks = []
        for page in reader.pages:
            chunks.append(page.extract_text() or "")
        return "\n".join(chunks)
    if ext == ".docx":
        try:
            import docx
            doc = docx.Document(str(file_path))
            return "\n".join([p.text for p in doc.paragraphs if p.text])
        except Exception:
            with zipfile.ZipFile(file_path, "r") as zf:
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            texts = []
            for node in root.iter():
                if node.tag.endswith("}t") and node.text:
                    texts.append(node.text)
            return "\n".join(texts)
    if ext in {".xlsx", ".xls"}:
        import pandas as pd
        xls = pd.ExcelFile(file_path)
        lines = []
        for sheet in xls.sheet_names[:3]:
            df = xls.parse(sheet_name=sheet)
            lines.append(f"[Feuille: {sheet}]")
            lines.append(df.head(50).to_csv(index=False, sep=";"))
        return "\n".join(lines)
    return ""


def _extract_pdf_pages_text(file_path: Path) -> list:
    from pypdf import PdfReader

    reader = PdfReader(str(file_path))
    pages = []
    for idx, page in enumerate(reader.pages, start=1):
        pages.append({
            "page": idx,
            "text": page.extract_text() or "",
        })
    return pages


def _clean_context_excerpt(text: str, start: int, end: int, radius: int = 90) -> str:
    compact = " ".join(str(text or "").split())
    if not compact:
        return ""
    a = max(0, start - radius)
    b = min(len(compact), end + radius)
    return compact[a:b]


def _append_unique_evidence(target: list, seen: set, evidence: dict):
    key = (
        str(evidence.get("kind", "")),
        str(evidence.get("value", "")),
        str(evidence.get("unit", "")),
        int(evidence.get("page", 0) or 0),
        str(evidence.get("context", "")),
    )
    if key in seen:
        return
    seen.add(key)
    target.append(evidence)


def _extract_document_evidence(text: str, pages=None) -> dict:
    page_entries = list(pages or [])
    if not page_entries:
        page_entries = [{"page": 1, "text": str(text or "")}]

    pressure_evidence = []
    flow_evidence = []
    threshold_evidence = []
    entity_evidence = {"sectors": [], "pumping_systems": []}
    seen_pressure = set()
    seen_flow = set()
    seen_threshold = set()
    seen_sector = set()
    seen_pumping = set()

    pressure_patterns = [
        (r"(P\s*[<>]=?\s*([0-9]+(?:[.,][0-9]+)?)\s*bar)", "pressure_threshold", "bar", "high"),
        (r"([0-9]+(?:[.,][0-9]+)?)\s*bar", "pressure_measurement", "bar", "medium"),
    ]
    flow_patterns = [
        (r"([0-9]+(?:[.,][0-9]+)?)\s*m[³3]\s*/\s*h", "flow_measurement", "m3/h", "high"),
        (r"([0-9]+(?:[.,][0-9]+)?)\s*m[³3]\s*/\s*j", "flow_measurement", "m3/j", "medium"),
        (r"([+-]?\s*[0-9]+(?:[.,][0-9]+)?)\s*%", "flow_variation", "%", "low"),
    ]
    velocity_patterns = [
        (r"(?:vitesse|velocity)[^.:\n]{0,80}?([0-9]+(?:[.,][0-9]+)?)\s*m\s*/\s*s", "velocity_threshold", "m/s", "high"),
    ]
    sector_pattern = r"(Hassi\s+Mefsoukh\s+PH|Hassi\s+Mefsoukh\s+Centre|Bouamama)"
    pumping_pattern = r"(Station\s+de\s+pompage\s+[A-Z0-9_-]+|pompage\s+[A-Z0-9_-]+|pompe\s+[A-Z0-9_-]+)"

    for entry in page_entries:
        page_num = int(entry.get("page", 0) or 0)
        page_text = str(entry.get("text", "") or "")
        compact = " ".join(page_text.split())

        for pattern, kind, unit, reliability in pressure_patterns:
            for match in re.finditer(pattern, compact, flags=re.IGNORECASE):
                raw_value = match.group(2) if match.lastindex and match.lastindex >= 2 else match.group(1)
                value = _as_float(raw_value, default=None)
                if value is None:
                    continue
                if unit == "bar" and not (0.1 <= value <= 25.0):
                    continue
                _append_unique_evidence(
                    pressure_evidence,
                    seen_pressure,
                    {
                        "kind": kind,
                        "value": value,
                        "unit": unit,
                        "page": page_num,
                        "reliability": reliability,
                        "context": _clean_context_excerpt(compact, match.start(), match.end()),
                    },
                )

        for pattern, kind, unit, reliability in flow_patterns:
            for match in re.finditer(pattern, compact, flags=re.IGNORECASE):
                raw_value = match.group(1)
                value = _as_float(raw_value, default=None)
                if value is None:
                    continue
                if unit == "m3/h" and not (0.1 <= value <= 5000.0):
                    continue
                if unit == "m3/j" and not (1.0 <= value <= 200000.0):
                    continue
                if unit == "%" and not (-500.0 <= value <= 500.0):
                    continue
                _append_unique_evidence(
                    flow_evidence,
                    seen_flow,
                    {
                        "kind": kind,
                        "value": value,
                        "unit": unit,
                        "page": page_num,
                        "reliability": reliability,
                        "context": _clean_context_excerpt(compact, match.start(), match.end()),
                    },
                )

        for pattern, kind, unit, reliability in velocity_patterns:
            for match in re.finditer(pattern, compact, flags=re.IGNORECASE):
                value = _as_float(match.group(1), default=None)
                if value is None or not (0.05 <= value <= 10.0):
                    continue
                _append_unique_evidence(
                    threshold_evidence,
                    seen_threshold,
                    {
                        "kind": kind,
                        "key": "velocity_min",
                        "value": value,
                        "unit": unit,
                        "page": page_num,
                        "reliability": reliability,
                        "context": _clean_context_excerpt(compact, match.start(), match.end()),
                    },
                )

        for match in re.finditer(r"P\s*[<>]=?\s*([0-9]+(?:[.,][0-9]+)?)\s*bar", compact, flags=re.IGNORECASE):
            value = _as_float(match.group(1), default=None)
            if value is None:
                continue
            _append_unique_evidence(
                threshold_evidence,
                seen_threshold,
                {
                    "kind": "pressure_threshold",
                    "key": "pressure_min",
                    "value": round(value * 10.0, 2),
                    "unit": "mCE",
                    "page": page_num,
                    "reliability": "high",
                    "context": _clean_context_excerpt(compact, match.start(), match.end()),
                },
            )

        for match in re.finditer(sector_pattern, compact, flags=re.IGNORECASE):
            _append_unique_evidence(
                entity_evidence["sectors"],
                seen_sector,
                {
                    "name": match.group(1),
                    "page": page_num,
                    "context": _clean_context_excerpt(compact, match.start(), match.end()),
                },
            )

        for match in re.finditer(pumping_pattern, compact, flags=re.IGNORECASE):
            _append_unique_evidence(
                entity_evidence["pumping_systems"],
                seen_pumping,
                {
                    "name": " ".join(match.group(1).split()),
                    "page": page_num,
                    "context": _clean_context_excerpt(compact, match.start(), match.end()),
                },
            )

    return {
        "pressure_evidence": pressure_evidence,
        "flow_evidence": flow_evidence,
        "threshold_evidence": threshold_evidence,
        "entities": entity_evidence,
        "page_count": len(page_entries),
    }


def _build_document_quality_report(evidence: dict) -> dict:
    pressure_ev = list(evidence.get("pressure_evidence", []) or [])
    flow_ev = list(evidence.get("flow_evidence", []) or [])
    threshold_ev = list(evidence.get("threshold_evidence", []) or [])
    entities = dict(evidence.get("entities", {}) or {})
    sectors = list(entities.get("sectors", []) or [])
    pumping = list(entities.get("pumping_systems", []) or [])

    reliable_pressure = len([x for x in pressure_ev if x.get("reliability") in {"high", "medium"}])
    reliable_flow = len([x for x in flow_ev if x.get("reliability") == "high"])
    reliable_thresholds = len([x for x in threshold_ev if x.get("reliability") == "high"])
    ambiguous = len([x for x in flow_ev if x.get("unit") == "%"]) + len([x for x in pressure_ev if x.get("reliability") == "low"])
    score = min(100, reliable_pressure * 15 + reliable_flow * 20 + reliable_thresholds * 20 + min(len(sectors), 3) * 5 + min(len(pumping), 2) * 5 - ambiguous * 10)

    if reliable_pressure >= 1 and reliable_flow >= 1 and reliable_thresholds >= 1:
        status = "fiable_structurée"
        decision_support = "renforce_decisionnel"
    elif reliable_thresholds >= 1 or reliable_pressure >= 1 or reliable_flow >= 1:
        status = "partielle_indicative"
        decision_support = "indicatif"
    else:
        status = "faible_ambiguë"
        decision_support = "indicatif"

    return {
        "status": status,
        "score": max(0, score),
        "decision_support": decision_support,
        "reliable_pressure_count": reliable_pressure,
        "reliable_flow_count": reliable_flow,
        "reliable_threshold_count": reliable_thresholds,
        "ambiguous_value_count": ambiguous,
        "sector_count": len(sectors),
        "pumping_system_count": len(pumping),
        "pages_covered": evidence.get("page_count", 0),
    }


def _extract_simulation_insights(text: str, pages=None) -> dict:
    raw = str(text or "")
    compact = " ".join(raw.split())
    evidence = _extract_document_evidence(raw, pages=pages)
    pressure_hits = [str(item.get("value")) for item in evidence.get("pressure_evidence", [])[:50]]
    flow_hits = [str(item.get("value")) for item in evidence.get("flow_evidence", [])[:50]]
    datetime_hits = re.findall(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?", compact)
    keywords = {
        "pression": bool(re.search(r"\bpression\b|\bpressure\b", compact, flags=re.IGNORECASE)),
        "debit": bool(re.search(r"\bdébit\b|\bdebit\b|\bflow\b", compact, flags=re.IGNORECASE)),
        "horaire": bool(re.search(r"\bhoraire\b|\bpattern\b|\b24h\b", compact, flags=re.IGNORECASE)),
        "reservoir": bool(re.search(r"\br[ée]servoir\b|\brv\d*\b|\btank\b", compact, flags=re.IGNORECASE)),
        "pompage": bool(re.search(r"\bpompage\b|\bpump\b|\bpompe\b|\bstation de pompage\b", compact, flags=re.IGNORECASE)),
    }
    quality = _build_document_quality_report(evidence)
    recommended_thresholds = _extract_recommended_thresholds(raw)
    for item in evidence.get("threshold_evidence", []):
        key = str(item.get("key", "")).strip()
        value = _as_float(item.get("value"), default=None)
        if key and value is not None and key not in recommended_thresholds:
            recommended_thresholds[key] = value
    return {
        "pressure_values_detected": pressure_hits[:50],
        "flow_values_detected": flow_hits[:50],
        "datetime_detected": datetime_hits[:50],
        "keyword_flags": keywords,
        "recommended_thresholds": recommended_thresholds,
        "pressure_evidence": evidence.get("pressure_evidence", []),
        "flow_evidence": evidence.get("flow_evidence", []),
        "threshold_evidence": evidence.get("threshold_evidence", []),
        "entities_detected": evidence.get("entities", {}),
        "data_quality": quality,
    }


def _as_float(value, default=None):
    try:
        return float(str(value).strip().replace(",", "."))
    except Exception:
        return default


def _as_bool(value, default=False):
    if value is None:
        return bool(default)
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in {"1", "true", "yes", "on", "oui"}


def _extract_recommended_thresholds(text: str) -> dict:
    raw = str(text or "")
    compact = " ".join(raw.split())

    def _first(pattern):
        m = re.search(pattern, compact, flags=re.IGNORECASE)
        if not m:
            return None
        return _as_float(m.group(1), default=None)

    vmin = _first(r"(?:vitesse|velocity)[^0-9]{0,20}(?:min(?:imale)?|>=?)\s*([0-9]+(?:[.,][0-9]+)?)")
    vmax = _first(r"(?:vitesse|velocity)[^0-9]{0,20}(?:max(?:imale)?|<=?)\s*([0-9]+(?:[.,][0-9]+)?)")
    pmin = _first(r"(?:pression|pressure)[^0-9]{0,20}(?:min(?:imale)?|>=?)\s*([0-9]+(?:[.,][0-9]+)?)")
    pmax = _first(r"(?:pression|pressure)[^0-9]{0,20}(?:max(?:imale)?|<=?)\s*([0-9]+(?:[.,][0-9]+)?)")

    if pmin is None:
        pmin = _first(r"P\s*<\s*([0-9]+(?:[.,][0-9]+)?)\s*bar")
    if pmax is None:
        pmax = _first(r"P\s*>\s*([0-9]+(?:[.,][0-9]+)?)\s*bar")

    if pmin is not None and re.search(r"pression[^.]{0,30}bar|P\s*[<>]=?\s*[0-9]+(?:[.,][0-9]+)?\s*bar", compact, flags=re.IGNORECASE):
        pmin = pmin * 10.0
    if pmax is not None and re.search(r"pression[^.]{0,30}bar|P\s*[<>]=?\s*[0-9]+(?:[.,][0-9]+)?\s*bar", compact, flags=re.IGNORECASE):
        pmax = pmax * 10.0

    out = {}
    if vmin is not None and 0.05 <= vmin <= 5.0:
        out["velocity_min"] = round(vmin, 3)
    if vmax is not None and 0.1 <= vmax <= 8.0:
        out["velocity_max"] = round(vmax, 3)
    if pmin is not None and 1.0 <= pmin <= 120.0:
        out["pressure_min"] = round(pmin, 2)
    if pmax is not None and 5.0 <= pmax <= 160.0:
        out["pressure_max"] = round(pmax, 2)
    return out


def _load_latest_document_insights(project_path: Path) -> dict:
    try:
        latest = project_path / "inputs" / "extracted" / "document_insights_latest.json"
        if not latest.exists():
            return {}
        payload = json.loads(latest.read_text(encoding="utf-8"))
        return dict(payload.get("insights", {}) or {})
    except Exception:
        return {}


def _apply_document_thresholds(payload: dict, project_path: Path, sim_config: dict):
    payload = dict(payload or {})
    if not _as_bool(payload.get("useDocumentThresholds") or payload.get("use_document_thresholds"), default=False):
        return sim_config, {}
    insights = _load_latest_document_insights(project_path)
    thresholds = dict(insights.get("recommended_thresholds", {}) or {})
    if not thresholds:
        return sim_config, {}

    changed = {}
    mappings = [
        ("pressure_min", ("pressureMin", "pressure_min"), "seuil"),
        ("pressure_max", ("pressureMax", "pressure_max"), "seuil_max"),
        ("velocity_min", ("velocityMin", "velocity_min"), "seuil_vitesse_min"),
        ("velocity_max", ("velocityMax", "velocity_max"), "seuil_vitesse_max"),
    ]
    for key, payload_keys, target_key in mappings:
        rec_val = _as_float(thresholds.get(key), default=None)
        if rec_val is None:
            continue
        user_raw = None
        for payload_key in payload_keys:
            if payload_key in payload:
                user_raw = payload.get(payload_key, None)
                break
        user_val = _as_float(user_raw, default=None)
        default_val = float(_DEFAULT_THRESHOLDS.get(key))
        user_overrode = (user_val is not None) and (abs(user_val - default_val) > 1e-9)
        if user_overrode:
            continue
        sim_config[target_key] = rec_val
        changed[target_key] = rec_val
    return sim_config, changed


def _normalize_pump_mode(value: str) -> str:
    text = str(value or "").strip().lower()
    if text in {"speed", "vitesse variable", "variable speed", "vv"}:
        return "speed"
    if text in {"on/off", "onoff", "on-off", "on off"}:
        return "onoff"
    if text in {"on", "off"}:
        return "onoff"
    if text in {"onoff", "speed"}:
        return text
    return "onoff"


def _normalize_time_step_seconds(value) -> float:
    raw = _as_float(value, default=None)
    if raw is None or raw <= 0:
        return 0.0
    # L'UI envoie des heures (0.25/0.5/1). Si la valeur est petite, convertir en secondes.
    if raw <= 24:
        return float(raw) * 3600.0
    return float(raw)


def _get_first(payload: dict, keys: list, default=None):
    for key in keys:
        if key in payload:
            return payload.get(key)
    return default


def _normalize_datetime_text(value: str) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    # Accepter "YYYY-MM-DDTHH:MM" ou "YYYY-MM-DD HH:MM"
    text = text.replace("T", " ")
    if len(text) == 16:
        return f"{text}:00"
    return text


def _read_daily_csv(path: Path, value_key: str) -> list:
    if not path.exists():
        return []
    rows = []
    try:
        content = path.read_text(encoding="utf-8").strip().splitlines()
    except Exception:
        return []
    if not content:
        return []
    headers = [h.strip() for h in content[0].split(";")]
    for line in content[1:]:
        parts = [p.strip() for p in line.split(";")]
        if len(parts) < 3:
            continue
        row = dict(zip(headers, parts))
        rows.append(
            {
                "date_heure": row.get("date_heure", ""),
                "point_id": row.get("point_id", ""),
                value_key: row.get(value_key, row.get("pression_bar") or row.get("debit_m3_h") or ""),
                "source": row.get("source", ""),
                "qualite": row.get("qualite", ""),
            }
        )
    return rows


def _write_daily_csv(path: Path, rows: list, value_key: str, default_point_id: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    if value_key == "pression_bar":
        header = "date_heure;point_id;pression_bar;source;qualite"
    else:
        header = "date_heure;point_id;debit_m3_h;source;qualite"
    lines = [header]
    for row in rows:
        date_heure = _normalize_datetime_text(row.get("date_heure", ""))
        if not date_heure:
            continue
        point_id = str(row.get("point_id") or default_point_id)
        val = _as_float(row.get(value_key), default=None)
        if val is None:
            continue
        source = str(row.get("source") or "manual_entry")
        qualite = str(row.get("qualite") or "ok")
        lines.append(f"{date_heure};{point_id};{val:.2f};{source};{qualite}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _read_inp_units(project_path: Path) -> dict:
    try:
        payload = ensure_units_reference(project_path)
        epanet = dict((payload or {}).get("epanet", {}) or {})
        working = dict((payload or {}).get("working", {}) or {})
        return {
            "flow_epanet": str(epanet.get("flow", "CMH") or "CMH"),
            "flow_ui": str(working.get("flow_input", "l/s") or "l/s"),
            "flow_internal": str(working.get("flow_internal", "m3/h") or "m3/h"),
            "pressure_epanet": str(epanet.get("pressure", "METERS") or "METERS"),
            "pressure_ui": str(working.get("pressure_input", "m") or "m"),
            "pressure_internal": str(working.get("pressure_internal", "m") or "m"),
            "reference_source": str((payload or {}).get("reference_source", "default") or "default"),
            "reference_inp": (payload or {}).get("reference_inp"),
            "generated_at": (payload or {}).get("generated_at"),
        }
    except Exception:
        return {
            "flow_epanet": "CMH",
            "flow_ui": "l/s",
            "flow_internal": "m3/h",
            "pressure_epanet": "METERS",
            "pressure_ui": "m",
            "pressure_internal": "m",
            "reference_source": "default",
            "reference_inp": None,
            "generated_at": None,
        }


def _m3_h_to_l_s(value):
    val = _as_float(value, default=None)
    if val is None:
        return None
    return float(val) / 3.6


def _l_s_to_m3_h(value):
    val = _as_float(value, default=None)
    if val is None:
        return None
    return float(val) * 3.6


def _business_bounds_path(project_path: Path) -> Path:
    return project_path / "inputs" / "config" / "business_bounds.json"


def _load_business_bounds(project_path: Path) -> dict:
    default_payload = {
        "inlet_flow_bounds": {
            "global": {"min_m3_h": 0.0, "max_m3_h": 1e6},
            "by_point_id": {},
        }
    }
    try:
        p = _business_bounds_path(project_path)
        if not p.exists():
            return default_payload
        payload = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            return default_payload
        out = dict(default_payload)
        out.update(payload)
        return out
    except Exception:
        return default_payload


def _save_business_bounds(project_path: Path, payload: dict):
    p = _business_bounds_path(project_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


bp_workflow = Blueprint('workflow', __name__)


def _register_routes_on(app):
    @app.route('/run_simulation', methods=['POST'])
    def run_simulation():
        """Exécuter la simulation EPANET avec les paramètres"""
        try:
            data = request.get_json()
            project_id = data.get('project_id')
            project_path = f'projects/{project_id}'

            if not Path(project_path).exists():
                return jsonify({'error': 'Projet non trouvé'}), 404
            if simulation_en_cours(project_path):
                return jsonify({'error': MESSAGE_DEJA_EN_COURS, 'deja_en_cours': True}), 409

            def _resolve_inp_path() -> str:
                data_dir_local = Path(project_path) / 'data'
                inp_files = sorted(data_dir_local.glob('*.inp')) if data_dir_local.exists() else []
                if not inp_files:
                    raise FileNotFoundError(f"Aucun fichier .inp trouvé dans {data_dir_local}")
                return str(inp_files[0])

            def _build_sim_config(payload):
                payload = dict(payload or {})
                config_overrides = payload.get('config_overrides') or payload
                return {
                    'scenario': _get_first(config_overrides, ['scenario', 'scenario_name'], default='normal'),
                    'mode_pompe': _normalize_pump_mode(_get_first(config_overrides, ['pumpMode', 'pump_mode', 'mode_pompe'])),
                    'seuil': float(_get_first(config_overrides, ['pressureMin', 'pressure_min'], default=20)),
                    'seuil_max': float(_get_first(config_overrides, ['pressureMax', 'pressure_max'], default=70)),
                    'seuil_vitesse_min': float(_get_first(config_overrides, ['velocityMin', 'velocity_min'], default=0.3)),
                    'seuil_vitesse_max': float(_get_first(config_overrides, ['velocityMax', 'velocity_max'], default=2)),
                    'speed_start': float(_get_first(config_overrides, ['consigneStart', 'consigne_start', 'start_setpoint'], default=0.75)),
                    'max_rounds': int(_get_first(config_overrides, ['maxRounds', 'max_rounds', 'max_iterations'], default=10)),
                    'time_step_s': _normalize_time_step_seconds(_get_first(config_overrides, ['timeStep', 'time_step'], default=0.0)),
                    'seuil_recurrence_pression': float(_get_first(config_overrides, ['seuilRecurrencePression', 'seuil_recurrence_pression'], default=30)),
                    'seuil_recurrence_energie': float(_get_first(config_overrides, ['seuilRecurrenceEnergie', 'seuil_recurrence_energie'], default=30)),
                    'seuil_recurrence_vitesse': float(_get_first(config_overrides, ['seuilRecurrenceVitesse', 'seuil_recurrence_vitesse'], default=30)),
                    'seuil_listing_non_conformites': float(_get_first(config_overrides, ['seuilListingNonConformites', 'seuil_listing_non_conformites'], default=5)),
                    'comparatif_scope': _get_first(config_overrides, ['comparatifScope', 'comparatif_scope'], default='all'),
                    'skip_courbes': _as_bool(_get_first(config_overrides, ['skipCourbes', 'skip_courbes'], default=False), default=False),
                    'skip_audit_hydraulique': _as_bool(_get_first(config_overrides, ['skipAuditHydraulique', 'skip_audit_hydraulique'], default=False), default=False),
                    'console_compact': _as_bool(_get_first(config_overrides, ['consoleCompact', 'console_compact', 'compact_console'], default=True), default=True),
                    'etat_start': int(_get_first(config_overrides, ['etatStart', 'etat_start', 'initial_state'], default=1)),
                    'profile': _get_first(config_overrides, ['selectedProfile', 'profile', 'demand_profile', 'demandProfile'], default='DEFAUT'),
                    'use_document_daily_inputs': _as_bool(_get_first(config_overrides, ['useDocumentDailyInputs', 'use_document_daily_inputs'], default=False), default=False),
                    'use_hourly_pattern': _as_bool(_get_first(config_overrides, ['useHourlyPattern', 'use_hourly_pattern'], default=False), default=False),
                    'genererGraphiquesHauteResolution': _as_bool(_get_first(config_overrides, ['genererGraphiquesHauteResolution', 'generer_graphiques_haute_resolution'], default=False), default=False),
                    'skipPdfReports': _as_bool(_get_first(config_overrides, ['skipPdfReports', 'skip_pdf_reports'], default=False), default=False),
                    'skipPressureProfiles': _as_bool(_get_first(config_overrides, ['skipPressureProfiles', 'skip_pressure_profiles'], default=False), default=False),
                }

            data_dir = Path(project_path) / 'data'
            inp_candidates = sorted(data_dir.glob('*.inp')) if data_dir.exists() else []
            inp_for_gate = str(inp_candidates[0]) if inp_candidates else None
            readiness = evaluate_data_readiness(project_dir=project_path, inp_path=inp_for_gate)
            readiness_gate = build_workflow_readiness_gate(readiness)
            simulation_mode = 'admissible_decisionnel' if readiness_gate.get('is_decisional') else 'indicatif_non_decisionnel'

            import threading
            from web_core.web_simulation_pipeline import run_web_simulation

            payload = dict((data or {}).get('config') or {})
            if not payload:
                payload = dict(data or {})
            
            inp_path = _resolve_inp_path()
            sim_config = _build_sim_config(payload)
            sim_config, doc_thresholds_applied = _apply_document_thresholds(payload, Path(project_path), sim_config)

            # Enregistrement du Job multi-tenant et contrôle des quotas de simultanéité
            job_id = None
            quota_error = None
            try:
                from sqlalchemy import select
                from core.database import get_db_session
                from core.jobs import create_job
                from core.models import Project, Organization
                from core.quotas import check_concurrent_simulations_quota

                with get_db_session() as db_session:
                    proj_db = db_session.execute(
                        select(Project).where((Project.slug == project_id) | (Project.id == project_id))
                    ).scalar_one_or_none()

                    if proj_db:
                        org_obj = db_session.get(Organization, proj_db.org_id)
                        allowed_sim, err_sim = check_concurrent_simulations_quota(db_session, org_obj)
                        if not allowed_sim:
                            quota_error = err_sim

                    if not quota_error:
                        org_id = proj_db.org_id if proj_db else "default-org"
                        job_obj = create_job(
                            session=db_session,
                            org_id=org_id,
                            project_id=proj_db.id if proj_db else project_id,
                            job_type="simulation",
                            payload=payload,
                        )
                        job_id = job_obj.id
            except Exception as je:
                print(f"[WARNING] Enregistrement Job DB: {je}")

            if quota_error:
                return jsonify({'error': quota_error, 'quota_exceeded': 'concurrent_simulations'}), 429

            with open(f'{project_path}/simulation_status.json', 'w', encoding='utf-8') as f:
                json.dump({
                    'job_id': job_id,
                    'status': 'running',
                    'progress': 0,
                    'message': 'Initialisation...',
                    'simulation_mode': simulation_mode,
                    'readiness_gate': readiness_gate,
                }, f, ensure_ascii=False, indent=2)

            from core.tasks.simulation_tasks import execute_simulation_task

            def run_simulation_async_task():
                try:
                    execute_simulation_task(
                        job_id=job_id or "job-local",
                        project_id=project_id,
                        inp_path=inp_path,
                        scenario=sim_config.get('scenario', 'normal'),
                        config_overrides=sim_config,
                        doc_thresholds_applied=doc_thresholds_applied,
                        simulation_mode=simulation_mode,
                        readiness_gate=readiness_gate,
                    )
                except Exception as ex:
                    if "Simulation arrêtée" in str(ex):
                        print(f"ℹ️ Simulation interrompue par l'utilisateur: {ex}")
                        return
                    try:
                        with open(f'{project_path}/simulation_status.json', 'r', encoding='utf-8') as rf:
                            cur_data = json.load(rf)
                            if cur_data.get('status') == 'cancelled':
                                return
                    except Exception:
                        pass
                    print(f"❌ Erreur simulation worker: {ex}")
                    try:
                        with open(f'{project_path}/simulation_status.json', 'w', encoding='utf-8') as f:
                            json.dump({
                                'job_id': job_id,
                                'status': 'failed',
                                'progress': 0,
                                'message': f"Erreur de calcul: {str(ex)}",
                                'error': str(ex)
                            }, f, ensure_ascii=False, indent=2)
                    except Exception:
                        pass

            thread = threading.Thread(target=run_simulation_async_task)
            thread.daemon = True
            thread.start()

            return jsonify({
                'success': True,
                'job_id': job_id,
                'message': 'Simulation démarrée en arrière-plan',
                'status': 'running',
                'simulation_mode': simulation_mode,
                'readiness': readiness,
                'readiness_gate': readiness_gate,
                'document_thresholds_applied': _apply_document_thresholds(payload, Path(project_path), _build_sim_config(payload))[1],
            })

        except Exception as e:
            return jsonify({'error': f'Erreur lors du démarrage: {str(e)}'}), 500

    @app.route('/extract_simulation_document', methods=['POST'])
    def extract_simulation_document():
        try:
            project_id = str(request.form.get('project_id', '')).strip()
            if not project_id:
                return jsonify({'success': False, 'error': 'project_id manquant'}), 400
            if 'document' not in request.files:
                return jsonify({'success': False, 'error': 'Fichier manquant'}), 400

            file_obj = request.files['document']
            if not file_obj or not file_obj.filename:
                return jsonify({'success': False, 'error': 'Nom de fichier invalide'}), 400

            ext = Path(file_obj.filename).suffix.lower()
            if ext not in _ALLOWED_DOC_EXTENSIONS:
                return jsonify({
                    'success': False,
                    'error': f"Format non supporté: {ext}. Formats acceptés: {', '.join(sorted(_ALLOWED_DOC_EXTENSIONS))}",
                }), 400

            project_path = Path('projects') / project_id
            extract_dir = project_path / 'inputs' / 'extracted'
            extract_dir.mkdir(parents=True, exist_ok=True)

            safe_name = _safe_filename(file_obj.filename)
            saved_path = extract_dir / safe_name
            file_obj.save(str(saved_path))

            pages = _extract_pdf_pages_text(saved_path) if ext == ".pdf" else []
            text = "\n".join([str(p.get("text", "")) for p in pages]) if pages else _extract_text_from_document(saved_path, ext)
            insights = _extract_simulation_insights(text, pages=pages)
            preview = (text or "").strip()[:5000]

            ts = datetime.now().strftime('%Y%m%d_%H%M%S')
            out_json = extract_dir / f"extraction_{saved_path.stem}_{ts}.json"
            out_payload = {
                "file": saved_path.name,
                "extension": ext,
                "created_at": datetime.now().isoformat(),
                "preview": preview,
                "insights": insights,
            }
            out_json.write_text(json.dumps(out_payload, ensure_ascii=False, indent=2), encoding='utf-8')
            latest_json = extract_dir / "document_insights_latest.json"
            latest_json.write_text(json.dumps(out_payload, ensure_ascii=False, indent=2), encoding='utf-8')

            return jsonify({
                'success': True,
                'file': file_obj.filename,
                'stored_as': safe_name,
                'extraction_json': str(out_json),
                'insights': insights,
                'preview': preview,
                'document_quality': insights.get('data_quality', {}),
            })
        except Exception as e:
            return jsonify({'success': False, 'error': f'Extraction échouée: {str(e)}'}), 500

    @app.route('/get_document_simulation_defaults/<project_id>', methods=['GET'])
    def get_document_simulation_defaults(project_id):
        try:
            project_path = Path("projects") / str(project_id)
            insights = _load_latest_document_insights(project_path)
            thresholds = dict(insights.get("recommended_thresholds", {}) or {})
            flags = dict(insights.get("keyword_flags", {}) or {})
            return jsonify({
                "success": True,
                "recommended_thresholds": thresholds,
                "keyword_flags": flags,
                "data_quality": dict(insights.get("data_quality", {}) or {}),
                "entities_detected": dict(insights.get("entities_detected", {}) or {}),
                "has_document_defaults": bool(thresholds),
                "source": str(project_path / "inputs" / "extracted" / "document_insights_latest.json"),
            })
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500

    @app.route('/get_business_bounds/<project_id>', methods=['GET'])
    def get_business_bounds(project_id):
        try:
            project_path = Path("projects") / str(project_id)
            payload = _load_business_bounds(project_path)
            return jsonify({"success": True, "bounds": payload})
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500

    @app.route('/save_business_bounds/<project_id>', methods=['POST'])
    def save_business_bounds(project_id):
        try:
            body = request.get_json() or {}
            project_path = Path("projects") / str(project_id)
            payload = dict(body.get("bounds", {}) or {})
            if not payload:
                return jsonify({"success": False, "error": "Payload bounds manquant"}), 400
            _save_business_bounds(project_path, payload)
            return jsonify({"success": True, "bounds_path": str(_business_bounds_path(project_path))})
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500

    @app.route('/apply_extraction_to_daily_inputs', methods=['POST'])
    def apply_extraction_to_daily_inputs():
        try:
            data = request.get_json() or {}
            project_id = str(data.get('project_id', '')).strip()
            extraction_json = str(data.get('extraction_json', '')).strip()
            if not project_id:
                return jsonify({'success': False, 'error': 'project_id manquant'}), 400

            project_path = Path('projects') / project_id
            extract_dir = project_path / 'inputs' / 'extracted'
            daily_dir = project_path / 'inputs' / 'daily'
            daily_dir.mkdir(parents=True, exist_ok=True)

            payload_path = None
            if extraction_json:
                candidate = Path(extraction_json)
                if not candidate.is_absolute():
                    candidate = (Path.cwd() / extraction_json)
                try:
                    candidate_resolved = candidate.resolve()
                    extract_resolved = extract_dir.resolve()
                    if str(candidate_resolved).startswith(str(extract_resolved)) and candidate_resolved.exists():
                        payload_path = candidate_resolved
                except Exception:
                    payload_path = None
            if payload_path is None:
                latest = extract_dir / "document_insights_latest.json"
                if latest.exists():
                    payload_path = latest
            if payload_path is None or not payload_path.exists():
                return jsonify({'success': False, 'error': 'Aucune extraction disponible à appliquer'}), 400

            payload = json.loads(payload_path.read_text(encoding='utf-8'))
            insights = dict(payload.get('insights', {}) or {})
            pressure_hits = list(insights.get('pressure_values_detected', []) or [])
            flow_hits = list(insights.get('flow_values_detected', []) or [])
            pressure_evidence = list(insights.get('pressure_evidence', []) or [])
            flow_evidence = list(insights.get('flow_evidence', []) or [])
            data_quality = dict(insights.get('data_quality', {}) or {})
            datetime_hits = list(insights.get('datetime_detected', []) or [])

            def _to_floats(values):
                out = []
                for raw in values:
                    s = str(raw).strip().replace(',', '.')
                    try:
                        out.append(float(s))
                    except Exception:
                        continue
                return out

            pressure_vals = []
            for item in pressure_evidence:
                reliability = str(item.get('reliability', '')).strip().lower()
                unit = str(item.get('unit', '')).strip().lower()
                val = _as_float(item.get('value'), default=None)
                if reliability not in {'high', 'medium'} or val is None or unit != 'bar':
                    continue
                if 0.1 <= val <= 16.0:
                    pressure_vals.append(round(val, 2))
            if not pressure_vals:
                for val in _to_floats(pressure_hits):
                    if val > 20 and val <= 120:
                        val = val / 10.0
                    if 0.1 <= val <= 16.0:
                        pressure_vals.append(round(val, 2))
            if len(pressure_vals) < 3:
                pressure_vals = [3.20, 2.85, 2.40]
            else:
                pressure_vals = pressure_vals[:3]

            flow_vals = []
            for item in flow_evidence:
                reliability = str(item.get('reliability', '')).strip().lower()
                unit = str(item.get('unit', '')).strip().lower()
                val = _as_float(item.get('value'), default=None)
                if reliability != 'high' or val is None:
                    continue
                if unit == 'm3/j':
                    val = val / 24.0
                elif unit != 'm3/h':
                    continue
                if 1.0 <= val <= 1500.0:
                    flow_vals.append(round(val, 2))
            if not flow_vals:
                for val in _to_floats(flow_hits):
                    if val > 300:
                        val = val / 24.0
                    if 1.0 <= val <= 1500.0:
                        flow_vals.append(round(val, 2))
            if len(flow_vals) < 3:
                flow_vals = [120.0, 145.0, 138.0]
            else:
                flow_vals = flow_vals[:3]

            if datetime_hits:
                date_prefix = str(datetime_hits[0]).replace('T', ' ').split(' ')[0]
            else:
                date_prefix = datetime.now().strftime('%Y-%m-%d')
            timestamps = [f"{date_prefix} 00:00:00", f"{date_prefix} 06:00:00", f"{date_prefix} 18:00:00"]

            row_quality = 'ok' if str(data_quality.get('decision_support', '')).strip().lower() == 'renforce_decisionnel' else 'document_indicatif'
            pressure_lines = ["date_heure;point_id;pression_bar;source;qualite"]
            for ts, val in zip(timestamps, pressure_vals):
                pressure_lines.append(f"{ts};GD03PP;{val:.2f};document_extraction_auto;{row_quality}")
            pressure_path = daily_dir / "pressure_timeseries.csv"
            pressure_path.write_text("\n".join(pressure_lines) + "\n", encoding='utf-8')

            inlet_lines = ["date_heure;point_id;debit_m3_h;source;qualite"]
            for ts, val in zip(timestamps, flow_vals):
                inlet_lines.append(f"{ts};RV800_OUTLET;{val:.2f};document_extraction_auto;{row_quality}")
            inlet_path = daily_dir / "inlet_flow_timeseries.csv"
            inlet_path.write_text("\n".join(inlet_lines) + "\n", encoding='utf-8')

            return jsonify({
                'success': True,
                'message': 'Chroniques daily mises à jour depuis l’extraction documentaire',
                'pressure_file': str(pressure_path),
                'inlet_file': str(inlet_path),
                'pressure_values_applied': pressure_vals,
                'flow_values_applied': flow_vals,
                'data_quality': data_quality,
                'rows_quality': row_quality,
            })
        except Exception as e:
            return jsonify({'success': False, 'error': f'Application extraction impossible: {str(e)}'}), 500

    @app.route('/get_daily_inputs/<project_id>', methods=['GET'])
    def get_daily_inputs(project_id):
        try:
            project_path = Path('projects') / str(project_id)
            daily_dir = project_path / 'inputs' / 'daily'
            bounds_payload = _load_business_bounds(project_path)
            inlet_bounds = dict((bounds_payload.get("inlet_flow_bounds", {}) or {}).get("global", {}) or {})
            units_payload = _read_inp_units(project_path)
            pressure_path = daily_dir / "pressure_timeseries.csv"
            inlet_path = daily_dir / "inlet_flow_timeseries.csv"
            demand_path = daily_dir / "hourly_demand_pattern.csv"

            pressure_rows = _read_daily_csv(pressure_path, "pression_bar")
            inlet_rows = _read_daily_csv(inlet_path, "debit_m3_h")
            inlet_rows_ui = []
            for row in inlet_rows:
                row_ui = dict(row)
                row_ui["debit_ls"] = (
                    f"{_m3_h_to_l_s(row.get('debit_m3_h')):.2f}"
                    if _m3_h_to_l_s(row.get("debit_m3_h")) is not None
                    else ""
                )
                inlet_rows_ui.append(row_ui)
            demand_values = []
            if demand_path.exists():
                try:
                    lines = demand_path.read_text(encoding="utf-8").strip().splitlines()
                    if lines:
                        for line in lines[1:]:
                            parts = [p.strip() for p in line.split(";")]
                            if len(parts) >= 2:
                                demand_values.append(parts[1])
                except Exception:
                    demand_values = []

            return jsonify({
                "success": True,
                "pressure_rows": pressure_rows,
                "inlet_rows": inlet_rows_ui,
                "hourly_demand_pattern": demand_values,
                "bounds": {
                    "pressure_m": {
                        "min": 0.1,
                        "max": 70.0,
                    },
                    "inlet_flow_ls": {
                        "min": float(_m3_h_to_l_s(inlet_bounds.get("min_m3_h", 0.0) or 0.0) or 0.0),
                        "max": float(_m3_h_to_l_s(inlet_bounds.get("max_m3_h", 1e6) or 1e6) or 0.0),
                    },
                },
                "units": units_payload,
            })
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500

    @app.route('/save_daily_inputs/<project_id>', methods=['POST'])
    def save_daily_inputs(project_id):
        try:
            body = request.get_json() or {}
            project_path = Path('projects') / str(project_id)
            daily_dir = project_path / 'inputs' / 'daily'
            daily_dir.mkdir(parents=True, exist_ok=True)

            pressure_rows = list(body.get("pressure_rows", []) or [])
            inlet_rows = list(body.get("inlet_rows", []) or [])
            demand_values = list(body.get("hourly_demand_pattern", []) or [])
            if demand_values:
                if len(demand_values) != 24:
                    return jsonify({"success": False, "error": "Profil horaire : 24 valeurs attendues."}), 400
                for v in demand_values:
                    x = _as_float(v, default=None)
                    if x is None or x <= 0:
                        return jsonify({"success": False, "error": "Profil horaire : valeurs numériques positives attendues."}), 400

            # Règle imposée : au moins un point, 3 mesures minimum par point, à des heures
            # distinctes, avec la même série (points et heures) pour la pression et le débit.
            def _series_par_point(lignes, cle, nom):
                par_point = {}
                for r in lignes:
                    point = str(r.get("point_id") or "").strip()
                    if not point:
                        return None, f"{nom} : point de mesure manquant."
                    if _as_float(r.get(cle), default=None) is None:
                        return None, f"{nom} : valeur manquante."
                    instant = _normalize_datetime_text(r.get("date_heure", ""))
                    if not instant:
                        return None, f"{nom} : date et heure manquantes."
                    par_point.setdefault(point, []).append(instant)
                return par_point, None

            points_p, erreur_serie = _series_par_point(pressure_rows, "pression_bar", "Pression")
            points_q = None
            if not erreur_serie:
                points_q, erreur_serie = _series_par_point(inlet_rows, "debit_ls", "Débit entrant")
            if not erreur_serie:
                for point, instants in points_p.items():
                    if len(set(instants)) < 3:
                        erreur_serie = f"{point} : 3 mesures de pression minimum attendues, à des heures distinctes."
                        break
            if not erreur_serie:
                for point, instants in points_q.items():
                    if len(set(instants)) < 3:
                        erreur_serie = f"{point} : 3 mesures de débit minimum attendues, à des heures distinctes."
                        break
            if not erreur_serie:
                if set(points_p) != set(points_q):
                    erreur_serie = "Pression et débit : mêmes points de mesure attendus."
                else:
                    for point in points_p:
                        if set(points_p[point]) != set(points_q[point]):
                            erreur_serie = f"{point} : mêmes heures attendues pour la pression et le débit."
                            break
            if erreur_serie:
                return jsonify({"success": False, "error": erreur_serie}), 400

            inlet_rows_m3_h = []
            for row in inlet_rows:
                normalized = dict(row)
                debit_ls = row.get("debit_ls", row.get("debit_m3_h"))
                converted_m3_h = _l_s_to_m3_h(debit_ls)
                normalized["debit_m3_h"] = "" if converted_m3_h is None else f"{converted_m3_h:.2f}"
                inlet_rows_m3_h.append(normalized)

            pressure_path = daily_dir / "pressure_timeseries.csv"
            inlet_path = daily_dir / "inlet_flow_timeseries.csv"
            _write_daily_csv(pressure_path, pressure_rows, "pression_bar", "GD03PP")
            _write_daily_csv(inlet_path, inlet_rows_m3_h, "debit_m3_h", "RV800_OUTLET")

            demand_path = daily_dir / "hourly_demand_pattern.csv"
            if demand_values:
                lines = ["hour;multiplier;source;qualite"]
                for idx, raw in enumerate(demand_values[:24]):
                    val = _as_float(raw, default=None)
                    if val is None:
                        continue
                    lines.append(f"{idx:02d};{val:.3f};manual_entry;manuel")
                demand_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

            return jsonify({
                "success": True,
                "pressure_file": str(pressure_path),
                "inlet_file": str(inlet_path),
                "demand_file": str(demand_path) if demand_values else None,
            })
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500

    @app.route('/run_auto_workflow', methods=['POST'])
    def run_auto_workflow():
        """Phase 1: screening multi-scénarios (sans lancer la simulation détaillée)."""
        try:
            data = request.get_json() or {}
            project_id = data.get('project_id')
            if not project_id:
                return jsonify({'success': False, 'error': 'project_id manquant'}), 400

            project_path = f'projects/{project_id}'
            if simulation_en_cours(project_path):
                return jsonify({'success': False, 'error': MESSAGE_DEJA_EN_COURS, 'deja_en_cours': True}), 409
            data_dir = Path(project_path) / 'data'
            inp_candidates = sorted(data_dir.glob('*.inp')) if data_dir.exists() else []
            if not inp_candidates:
                return jsonify({'success': False, 'error': 'Aucun fichier .inp trouvé dans le projet'}), 400
            inp_for_gate = str(inp_candidates[0])

            readiness = evaluate_data_readiness(project_dir=project_path, inp_path=inp_for_gate)
            readiness_gate = build_workflow_readiness_gate(readiness)
            simulation_mode = 'admissible_decisionnel' if readiness_gate.get('is_decisional') else 'indicatif_non_decisionnel'

            import threading
            from web_core.web_simulation_pipeline import run_web_simulation

            def _build_sim_config(payload):
                payload = dict(payload or {})
                config_overrides = payload.get('config_overrides') or payload
                return {
                    'scenario': _get_first(config_overrides, ['scenario', 'scenario_name'], default='normal'),
                    'mode_pompe': _normalize_pump_mode(_get_first(config_overrides, ['pumpMode', 'pump_mode', 'mode_pompe'])),
                    'seuil': float(_get_first(config_overrides, ['pressureMin', 'pressure_min'], default=20)),
                    'seuil_max': float(_get_first(config_overrides, ['pressureMax', 'pressure_max'], default=70)),
                    'seuil_vitesse_min': float(_get_first(config_overrides, ['velocityMin', 'velocity_min'], default=0.3)),
                    'seuil_vitesse_max': float(_get_first(config_overrides, ['velocityMax', 'velocity_max'], default=2)),
                    'speed_start': float(_get_first(config_overrides, ['consigneStart', 'consigne_start', 'start_setpoint'], default=0.75)),
                    'max_rounds': int(_get_first(config_overrides, ['maxRounds', 'max_rounds', 'max_iterations'], default=10)),
                    'time_step_s': _normalize_time_step_seconds(_get_first(config_overrides, ['timeStep', 'time_step'], default=0.0)),
                    'seuil_recurrence_pression': float(_get_first(config_overrides, ['seuilRecurrencePression', 'seuil_recurrence_pression'], default=30)),
                    'seuil_recurrence_energie': float(_get_first(config_overrides, ['seuilRecurrenceEnergie', 'seuil_recurrence_energie'], default=30)),
                    'seuil_recurrence_vitesse': float(_get_first(config_overrides, ['seuilRecurrenceVitesse', 'seuil_recurrence_vitesse'], default=30)),
                    'seuil_listing_non_conformites': float(_get_first(config_overrides, ['seuilListingNonConformites', 'seuil_listing_non_conformites'], default=5)),
                    'comparatif_scope': _get_first(config_overrides, ['comparatifScope', 'comparatif_scope'], default='all'),
                    'skip_courbes': _as_bool(_get_first(config_overrides, ['skipCourbes', 'skip_courbes'], default=False), default=False),
                    'skip_audit_hydraulique': _as_bool(_get_first(config_overrides, ['skipAuditHydraulique', 'skip_audit_hydraulique'], default=False), default=False),
                    'console_compact': _as_bool(_get_first(config_overrides, ['consoleCompact', 'console_compact', 'compact_console'], default=True), default=True),
                    'etat_start': int(_get_first(config_overrides, ['etatStart', 'etat_start', 'initial_state'], default=1)),
                    'profile': _get_first(config_overrides, ['selectedProfile', 'profile', 'demand_profile', 'demandProfile'], default='DEFAUT'),
                    'use_document_daily_inputs': _as_bool(_get_first(config_overrides, ['useDocumentDailyInputs', 'use_document_daily_inputs'], default=False), default=False),
                    'use_hourly_pattern': _as_bool(_get_first(config_overrides, ['useHourlyPattern', 'use_hourly_pattern'], default=False), default=False),
                    'genererGraphiquesHauteResolution': _as_bool(_get_first(config_overrides, ['genererGraphiquesHauteResolution', 'generer_graphiques_haute_resolution'], default=False), default=False),
                    'skipPdfReports': _as_bool(_get_first(config_overrides, ['skipPdfReports', 'skip_pdf_reports'], default=False), default=False),
                    'skipPressureProfiles': _as_bool(_get_first(config_overrides, ['skipPressureProfiles', 'skip_pressure_profiles'], default=False), default=False),
                }

            def _extract_non_conformity_rates(result_payload):
                result_payload = result_payload or {}
                summary = dict(result_payload.get('summary', {}) or {})
                desktop = dict(result_payload.get('desktop_result', {}) or {})
                kpis = dict(desktop.get('kpis', {}) or {})
                service = dict(kpis.get('service', {}) or {})
                vitesse = dict(kpis.get('vitesse_risque', {}) or {})

                nodes_total = int(summary.get('nodes_total', 0) or 0)
                nodes_non_conform = int(summary.get('nodes_non_conform', 0) or 0)
                pressure_conformity_pct = service.get('pressure_conformity_pct')
                if pressure_conformity_pct is None:
                    pressure_non_conformity_pct = (100.0 * nodes_non_conform / max(1, nodes_total)) if nodes_total > 0 else 0.0
                else:
                    pressure_non_conformity_pct = max(0.0, 100.0 - float(pressure_conformity_pct or 0.0))

                velocity_non_ok_nodes = int(vitesse.get('velocity_non_ok_nodes_count', summary.get('links_non_conform', 0)) or 0)
                velocity_non_conformity_pct = (100.0 * velocity_non_ok_nodes / max(1, nodes_total)) if nodes_total > 0 else 0.0

                return {
                    'nodes_total': nodes_total,
                    'pressure_non_conformity_pct': round(float(pressure_non_conformity_pct), 2),
                    'velocity_non_conformity_pct': round(float(velocity_non_conformity_pct), 2),
                    'velocity_non_ok_nodes': velocity_non_ok_nodes,
                }

            def _write_screening_traceability(screening_payload):
                reports_dir = Path(project_path) / 'reports' / 'rapports'
                reports_dir.mkdir(parents=True, exist_ok=True)
                ts = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
                txt_path = reports_dir / f'workflow_auto_screening_{ts}.txt'
                json_path = reports_dir / f'workflow_auto_screening_{ts}.json'

                workflow = screening_payload.get('workflow_auto', {}) or {}
                lines = [
                    '=== WORKFLOW AUTO - SYNTHESE SCREENING 4 SCENARIOS ===',
                    f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                    f"Projet: {project_id}",
                    f"Profil de demande: {workflow.get('selected_profile', 'DEFAUT')}",
                    '',
                    'Classement des scenarios (du plus defavorable au plus favorable):',
                ]
                ranked = list(workflow.get('screening_summary', []) or [])
                ranked.sort(key=lambda x: float(x.get('score', 0) or 0), reverse=True)
                for idx, item in enumerate(ranked, start=1):
                    lines.append(
                        f"{idx}. {item.get('scenario', 'N/A')} | score={item.get('score', 0):.2f} | "
                        f"status={item.get('overall_status', 'N/A')} | critical_issues={item.get('critical_issues', 0)} | "
                        f"warnings={item.get('warnings', 0)} | nodes_non_conform={item.get('nodes_non_conform', 0)} | "
                        f"non_conformite_pression={float(item.get('pressure_non_conformity_pct', 0) or 0):.2f}% | "
                        f"non_conformite_vitesse={float(item.get('velocity_non_conformity_pct', 0) or 0):.2f}%"
                    )
                lines.append('')
                ex_aequo = list(workflow.get('worst_scenarios_ex_aequo', []) or [])
                if ex_aequo:
                    lines.append(f"Scenarios ex aequo (defavorables): {', '.join(ex_aequo)}")
                lines.append(f"Scenario defavorable retenu: {workflow.get('worst_scenario', 'N/A')}")
                lines.append('Simulation detaillee non lancee automatiquement (confirmation utilisateur requise).')

                txt_path.write_text('\n'.join(lines), encoding='utf-8')
                json_path.write_text(json.dumps(screening_payload, ensure_ascii=False, indent=2), encoding='utf-8')

                return {
                    'screening_report_txt': str(txt_path),
                    'screening_report_json': str(json_path),
                }

            payload = dict((data or {}).get('config') or {})
            if not payload:
                payload = dict(data or {})

            def run_auto_workflow_async():
                try:
                    inp_path = str(inp_candidates[0])
                    base_config = _build_sim_config(payload)
                    base_config, _ = _apply_document_thresholds(payload, Path(project_path), base_config)
                    selected_profile = base_config.get('profile', 'DEFAUT')

                    screening_scenarios = ['NORMAL', 'JOUR', 'NUIT', 'POINTE']
                    screening_results = []
                    comparaison = {}
                    series_p_brutes, series_v_brutes = {}, {}
                    pires_p_ids, pires_v_ids = {}, {}
                    from core.epanet_patterns import get_available_scenarios
                    scenarios_info = get_available_scenarios()

                    with open(f'{project_path}/simulation_status.json', 'w', encoding='utf-8') as f:
                        json.dump({
                            'status': 'running',
                            'progress': 10,
                            'message': f'Workflow auto: profil {selected_profile} sélectionné, démarrage du screening 4 scénarios...',
                            'simulation_mode': simulation_mode,
                            'readiness_gate': readiness_gate,
                        }, f, ensure_ascii=False, indent=2)

                    def _annule():
                        try:
                            with open(f'{project_path}/simulation_status.json', 'r', encoding='utf-8') as sf:
                                return str(json.load(sf).get('status', '')).lower() == 'cancelled'
                        except Exception:
                            return False

                    for idx, scenario_name in enumerate(screening_scenarios, start=1):
                        if _annule():
                            return
                        progress = 10 + int((idx / len(screening_scenarios)) * 45)
                        with open(f'{project_path}/simulation_status.json', 'w', encoding='utf-8') as f:
                            json.dump({
                                'status': 'running',
                                'progress': progress,
                                'message': f'Screening sommaire: scénario {scenario_name} ({idx}/{len(screening_scenarios)})...',
                                'simulation_mode': simulation_mode,
                                'readiness_gate': readiness_gate,
                            }, f, ensure_ascii=False, indent=2)

                        screening_config = dict(base_config)
                        screening_config.update({
                            'max_rounds': int(base_config.get('max_rounds', 10) or 10),  # Utiliser le nombre de tours configuré
                            'skip_courbes': False,  # Générer les courbes pour chaque scénario
                            'skip_audit_hydraulique': False,  # Faire l'audit complet
                            'console_compact': True,
                            'demand_factor': float((scenarios_info.get(scenario_name) or {}).get('demand_factor', 1.0)),
                        })

                        result = run_web_simulation(
                            project_id=project_id,
                            inp_path=inp_path,
                            scenario=scenario_name,
                            config_overrides=screening_config,
                        )
                        # Conserver chaque scénario pour pouvoir basculer entre eux sur la page résultats.
                        dossier_scenario = Path(project_path) / 'outputs' / 'scenarios' / scenario_name
                        dossier_scenario.mkdir(parents=True, exist_ok=True)
                        for nom_fichier in ('results_core.json', 'results_export.json'):
                            source = Path(project_path) / nom_fichier
                            if source.exists():
                                shutil.copy2(source, dossier_scenario / nom_fichier)

                        summary = (result or {}).get('summary', {}) or {}
                        non_conf = _extract_non_conformity_rates(result)

                        # Jeu de comparaison compact : min/max par nœud et par conduite, et
                        # séries horaires des 5 éléments les plus défavorables du scénario.
                        sim = (result or {}).get('simulation', {}) or {}
                        stats_p = sim.get('node_pressure_stats', {}) or {}
                        stats_v = sim.get('link_velocity_stats', {}) or {}
                        serie_p = sim.get('node_pressure_ts', {}) or {}
                        serie_v = sim.get('link_velocity_ts', {}) or {}
                        pires_p = sorted(stats_p.items(), key=lambda kv: float((kv[1] or {}).get('min', 0) or 0))[:5]
                        pires_v = sorted(stats_v.items(), key=lambda kv: float((kv[1] or {}).get('max', 0) or 0), reverse=True)[:5]
                        indicateurs = indicateurs_scenario(stats_p, stats_v, screening_config)

                        screening_results.append({
                            'scenario': scenario_name,
                            'overall_status': summary.get('overall_status', 'N/A'),
                            'critical_issues': summary.get('critical_issues', 0),
                            'warnings': summary.get('warnings', 0),
                            'nodes_non_conform': summary.get('nodes_non_conform', 0),
                            'nodes_total': non_conf.get('nodes_total', 0),
                            'pressure_non_conformity_pct': non_conf.get('pressure_non_conformity_pct', 0.0),
                            'velocity_non_conformity_pct': non_conf.get('velocity_non_conformity_pct', 0.0),
                            'worst_node': summary.get('worst_node', 'N/A'),
                            'worst_pressure': summary.get('worst_pressure', 0),
                            'score': indicateurs.get('score', 0.0),
                            'indicateurs': indicateurs,
                        })

                        comparaison[scenario_name] = {
                            'facteur_demande': float((scenarios_info.get(scenario_name) or {}).get('demand_factor', 1.0)),
                            'pression_stats': {k: {'min': v.get('min'), 'max': v.get('max'), 'mean': v.get('mean')} for k, v in stats_p.items()},
                            'vitesse_stats': {k: {'min': v.get('min'), 'max': v.get('max'), 'mean': v.get('mean')} for k, v in stats_v.items()},
                            'heures': list(sim.get('time_hours', []) or []),
                        }
                        series_p_brutes[scenario_name] = serie_p
                        series_v_brutes[scenario_name] = serie_v
                        pires_p_ids[scenario_name] = [str(k) for k, _ in pires_p]
                        pires_v_ids[scenario_name] = [str(k) for k, _ in pires_v]

                    # Union des éléments les plus défavorables : chaque scénario garde sa courbe
                    # pour chacun, même s'il ne fait pas partie de son propre top 5.
                    union_p = sorted({i for ids in pires_p_ids.values() for i in ids})
                    union_v = sorted({i for ids in pires_v_ids.values() for i in ids})
                    for scenario_name, bloc in comparaison.items():
                        bloc['pressions_serie'] = {i: list(series_p_brutes.get(scenario_name, {}).get(i, []) or []) for i in union_p}
                        bloc['vitesses_serie'] = {i: list(series_v_brutes.get(scenario_name, {}).get(i, []) or []) for i in union_v}

                    if _annule():
                        return
                    if not screening_results:
                        raise RuntimeError('Aucun résultat de screening généré.')

                    ranked_summary = sorted(screening_results, key=lambda x: float(x.get('score', 0) or 0), reverse=True)
                    top_score = float(ranked_summary[0].get('score', 0) or 0)
                    tie_tolerance = 1e-9
                    worst_scenarios_ex_aequo = [
                        str(item.get('scenario', 'N/A')).upper()
                        for item in ranked_summary
                        if abs(float(item.get('score', 0) or 0) - top_score) <= tie_tolerance
                    ]
                    worst_scenario = str(worst_scenarios_ex_aequo[0] if worst_scenarios_ex_aequo else ranked_summary[0].get('scenario', 'NORMAL')).upper()

                    worst = ranked_summary[0]
                    for item in ranked_summary:
                        if str(item.get('scenario', '')).upper() == worst_scenario:
                            worst = item
                            break

                    screening_payload = {
                        'project_info': {
                            'name': project_id,
                            'inp_path': inp_path,
                            'mode': 'workflow_auto_screening',
                            'timestamp': datetime.now().isoformat(),
                        },
                        'summary': {
                            'overall_status': worst.get('overall_status', 'N/A'),
                            'critical_issues': worst.get('critical_issues', 0),
                            'warnings': worst.get('warnings', 0),
                            'nodes_non_conform': worst.get('nodes_non_conform', 0),
                            'nodes_total': worst.get('nodes_total', 0),
                            'pressure_non_conformity_pct': worst.get('pressure_non_conformity_pct', 0.0),
                            'velocity_non_conformity_pct': worst.get('velocity_non_conformity_pct', 0.0),
                            'worst_node': worst.get('worst_node', 'N/A'),
                            'worst_pressure': worst.get('worst_pressure', 0),
                        },
                        'params_used': {
                            'seuil': float(base_config.get('seuil', 0) or 0),
                            'seuil_max': float(base_config.get('seuil_max', 0) or 0),
                            'seuil_vitesse_min': float(base_config.get('seuil_vitesse_min', 0) or 0),
                            'seuil_vitesse_max': float(base_config.get('seuil_vitesse_max', 0) or 0),
                            'profile': selected_profile,
                        },
                        'workflow_auto': {
                            'enabled': True,
                            'phase': 'screening_completed',
                            'selected_profile': selected_profile,
                            'screening_scenarios': screening_scenarios,
                            'screening_summary': ranked_summary,
                            'worst_scenario': worst_scenario,
                            'worst_scenarios_ex_aequo': worst_scenarios_ex_aequo,
                            'is_ex_aequo': len(worst_scenarios_ex_aequo) > 1,
                            'requires_confirmation': True,
                            'continuation_endpoint': '/run_auto_workflow_continue',
                            'detailed_simulation_scenario': None,
                            'comparaison': comparaison,
                            'scenarios_disponibles': screening_scenarios,
                        },
                    }

                    traces = _write_screening_traceability(screening_payload)
                    screening_payload['workflow_auto']['traceability'] = traces

                    pending_state = {
                        'project_id': project_id,
                        'inp_path': inp_path,
                        'base_config': base_config,
                        'selected_profile': selected_profile,
                        'worst_scenario': worst_scenario,
                        'worst_scenarios_ex_aequo': worst_scenarios_ex_aequo,
                        'screening_summary': ranked_summary,
                        'simulation_mode': simulation_mode,
                        'readiness_gate': readiness_gate,
                        'traceability': traces,
                        'created_at': datetime.now().isoformat(),
                    }
                    with open(f'{project_path}/workflow_auto_pending.json', 'w', encoding='utf-8') as f:
                        json.dump(pending_state, f, ensure_ascii=False, indent=2)

                    from core.results_manager import write_split_results, load_results
                    # La page par défaut montre le scénario le plus défavorable en entier (actions,
                    # chemins, priorités), avec les métadonnées de la comparaison.
                    try:
                        resultat_pire = load_results(Path(project_path) / 'outputs' / 'scenarios' / worst_scenario, load_export=False)
                    except Exception:
                        resultat_pire = dict(screening_payload)
                    resultat_pire['workflow_auto'] = screening_payload['workflow_auto']
                    if not resultat_pire.get('params_used'):
                        resultat_pire['params_used'] = screening_payload['params_used']
                    write_split_results(Path(project_path), resultat_pire, write_export=False)
                    # Ses séries remplacent celles du dernier scénario simulé.
                    export_pire = Path(project_path) / 'outputs' / 'scenarios' / worst_scenario / 'results_export.json'
                    if export_pire.exists():
                        shutil.copy2(export_pire, Path(project_path) / 'results_export.json')
                    # Métadonnées de comparaison conservées à part : une simulation ultérieure
                    # peut réécrire results_core.json sans faire disparaître la comparaison.
                    try:
                        (Path(project_path) / 'outputs').mkdir(parents=True, exist_ok=True)
                        (Path(project_path) / 'outputs' / 'workflow_auto.json').write_text(
                            json.dumps(screening_payload['workflow_auto'], ensure_ascii=False, indent=2), encoding='utf-8')
                    except OSError:
                        pass

                    with open(f'{project_path}/simulation_status.json', 'w', encoding='utf-8') as f:
                        ex_aequo_note = ''
                        if len(worst_scenarios_ex_aequo) > 1:
                            ex_aequo_note = f" Ex aequo: {', '.join(worst_scenarios_ex_aequo)}."
                        json.dump({
                            'status': 'awaiting_confirmation',
                            'progress': 100,
                            'message': f'Finalisation de l\'analyse et génération des rapports... Scénario défavorable retenu: {worst_scenario}.{ex_aequo_note}',
                            'simulation_mode': simulation_mode,
                            'readiness_gate': readiness_gate,
                            'results': screening_payload,
                        }, f, ensure_ascii=False, indent=2)

                except Exception as e:
                    if _annule():
                        return
                    with open(f'{project_path}/simulation_status.json', 'w', encoding='utf-8') as f:
                        json.dump({
                            'status': 'error',
                            'progress': 0,
                            'message': f'Erreur workflow auto: {str(e)}',
                            'error': str(e),
                        }, f, ensure_ascii=False, indent=2)

            with open(f'{project_path}/simulation_status.json', 'w', encoding='utf-8') as f:
                json.dump({
                    'status': 'running',
                    'progress': 0,
                    'message': 'Initialisation du workflow automatique (phase screening)...',
                    'simulation_mode': simulation_mode,
                    'readiness_gate': readiness_gate,
                }, f, ensure_ascii=False, indent=2)

            thread = threading.Thread(target=run_auto_workflow_async)
            thread.daemon = True
            thread.start()

            return jsonify({
                'success': True,
                'message': 'Workflow automatique (screening) démarré en arrière-plan',
                'status': 'running',
                'simulation_mode': simulation_mode,
                'readiness': readiness,
                'readiness_gate': readiness_gate,
                'workflow': {
                    'phase': 'screening',
                    'scenarios': ['NORMAL', 'JOUR', 'NUIT', 'POINTE'],
                    'selected_profile': data.get('selectedProfile') or data.get('profile') or 'DEFAUT',
                    'requires_confirmation': True,
                    'continuation_endpoint': '/run_auto_workflow_continue',
                },
            })

        except Exception as e:
            return jsonify({'success': False, 'error': f'Erreur lors du démarrage workflow auto: {str(e)}'}), 500

    @app.route('/run_auto_workflow_continue', methods=['POST'])
    def run_auto_workflow_continue():
        """Phase 2: lance la simulation détaillée multi-agents après confirmation utilisateur."""
        try:
            data = request.get_json() or {}
            project_id = data.get('project_id')
            if not project_id:
                return jsonify({'success': False, 'error': 'project_id manquant'}), 400

            project_path = f'projects/{project_id}'
            if simulation_en_cours(project_path):
                return jsonify({'success': False, 'error': MESSAGE_DEJA_EN_COURS, 'deja_en_cours': True}), 409
            pending_file = f'{project_path}/workflow_auto_pending.json'
            if not os.path.exists(pending_file):
                return jsonify({'success': False, 'error': 'Aucun screening en attente de confirmation trouvé.'}), 400

            with open(pending_file, 'r', encoding='utf-8') as f:
                pending = json.load(f)

            import threading
            from web_core.web_simulation_pipeline import run_web_simulation

            def run_detailed_async():
                try:
                    inp_path = pending.get('inp_path')
                    worst_scenario = str(pending.get('worst_scenario', 'NORMAL')).upper()
                    base_config = dict(pending.get('base_config', {}) or {})
                    screening_summary = list(pending.get('screening_summary', []) or [])
                    selected_profile = pending.get('selected_profile', 'DEFAUT')
                    traces = dict(pending.get('traceability', {}) or {})
                    worst_scenarios_ex_aequo = [str(x).upper() for x in list(pending.get('worst_scenarios_ex_aequo', []) or [])]

                    worst_before = {}
                    for item in screening_summary:
                        if str(item.get('scenario', '')).upper() == worst_scenario:
                            worst_before = item
                            break

                    with open(f'{project_path}/simulation_status.json', 'w', encoding='utf-8') as f:
                        json.dump({
                            'status': 'running',
                            'progress': 15,
                            'message': f'Simulation détaillée confirmée. Lancement du scénario critique {worst_scenario}...',
                        }, f, ensure_ascii=False, indent=2)

                    detailed_results = run_web_simulation(
                        project_id=project_id,
                        inp_path=inp_path,
                        scenario=worst_scenario,
                        config_overrides=base_config,
                    )

                    workflow_payload = dict(detailed_results or {})
                    final_summary = dict((workflow_payload.get('summary', {}) or {}))
                    desktop = dict(workflow_payload.get('desktop_result', {}) or {})
                    kpis = dict(desktop.get('kpis', {}) or {})
                    service_kpi = dict(kpis.get('service', {}) or {})
                    vitesse_kpi = dict(kpis.get('vitesse_risque', {}) or {})
                    comparatif_futur = dict(kpis.get('comparatif_futur', {}) or {})
                    pressure_diag = dict(desktop.get('pressure_diag', {}) or {})
                    energy_diag = dict(desktop.get('energy_diag', {}) or {})
                    agents_payload = dict(workflow_payload.get('agents', {}) or {})
                    outputs = dict(workflow_payload.get('outputs', {}) or {})
                    maps_payload = dict(outputs.get('maps', {}) or {})
                    dialogue_entries = list(desktop.get('agent_dialogue', []) or [])
                    technical_actions = list(desktop.get('agent_actions_technique', []) or [])
                    operations_actions = list(desktop.get('agent_actions_exploitation', []) or [])
                    future_variants = list(desktop.get('future_variants', []) or [])
                    future_actions = list(comparatif_futur.get('future_actions', []) or [])

                    def _safe_float(value, default=0.0):
                        try:
                            return float(value)
                        except Exception:
                            return float(default)

                    def _to_web_path(raw_path):
                        if not raw_path:
                            return ''
                        text = str(raw_path).strip().replace('\\', '/')
                        if text.upper() in {'N/A', 'NONE'}:
                            return ''
                        if '/projects/' in text:
                            idx = text.find('/projects/')
                            text = text[idx:]
                        if text.startswith('/'):
                            return text
                        return f"/{text}"

                    def _web_path_exists(web_path):
                        text = str(web_path or '').strip()
                        if not text:
                            return False
                        local = Path(text.lstrip('/'))
                        return local.exists()

                    def _extract_rounds_count(dialogue):
                        rounds = set()
                        pattern = re.compile(r'(?:round|tour|iteration)\s*[:#\-]?\s*(\d+)', re.IGNORECASE)
                        for entry in dialogue:
                            if isinstance(entry, dict):
                                for key in ('round', 'round_id', 'iteration', 'tour'):
                                    if key in entry:
                                        try:
                                            rounds.add(int(entry.get(key)))
                                        except Exception:
                                            pass
                                entry_text = json.dumps(entry, ensure_ascii=False)
                            else:
                                entry_text = str(entry)
                            for match in pattern.finditer(entry_text):
                                try:
                                    rounds.add(int(match.group(1)))
                                except Exception:
                                    pass
                        return len(rounds)

                    def _extract_injected_organs(actions):
                        add_markers = ('ajout', 'injection', 'installer', 'creation', 'création', 'renforcement')
                        organ_keywords = {
                            'vanne': 'Vanne',
                            'clapet': 'Clapet',
                            'prv': 'PRV',
                            'pompe': 'Pompe',
                            'regulation': 'Organe de régulation',
                            'régulation': 'Organe de régulation',
                            'purge': 'Organe de purge',
                            'bypass': 'Bypass',
                            'by-pass': 'Bypass',
                            'diametre': 'Conduite (diamètre)',
                            'diamètre': 'Conduite (diamètre)',
                            'conduite': 'Conduite',
                            'pipe': 'Conduite',
                        }
                        node_pattern = re.compile(r'\bBD\d+\b', re.IGNORECASE)

                        extracted = []
                        for action in actions:
                            if isinstance(action, dict):
                                text = ' | '.join(str(v) for v in action.values() if v is not None)
                            else:
                                text = str(action)
                            text_lower = text.lower()
                            if not any(marker in text_lower for marker in add_markers):
                                continue

                            organ_type = 'Organe hydraulique'
                            for keyword, label in organ_keywords.items():
                                if keyword in text_lower:
                                    organ_type = label
                                    break

                            locations = sorted({m.upper() for m in node_pattern.findall(text)})
                            location = ', '.join(locations) if locations else 'Localisation non précisée'
                            extracted.append({
                                'organ_type': organ_type,
                                'location': location,
                                'action': text.strip(),
                            })

                        unique = {}
                        for item in extracted:
                            key = f"{item['organ_type']}|{item['location']}|{item['action']}"
                            unique[key] = item
                        items = list(unique.values())

                        by_type = {}
                        for item in items:
                            by_type[item['organ_type']] = int(by_type.get(item['organ_type'], 0)) + 1

                        return {
                            'total_count': len(items),
                            'counts_by_type': by_type,
                            'items': items,
                        }

                    def _extract_asset_tokens(text):
                        pattern = re.compile(r'\b(?:BD\d+|PPBD\d+|wNode_\d+|[A-Za-z]{1,4}\d{2,})\b', re.IGNORECASE)
                        return sorted({m.group(0).upper() for m in pattern.finditer(str(text or ''))})

                    def _extract_priority_bd_nodes(text_items, limit=6):
                        pattern = re.compile(r'\bBD\d+\b', re.IGNORECASE)
                        scores = {}
                        for text in list(text_items or []):
                            for token in pattern.findall(str(text or '')):
                                node = token.upper()
                                scores[node] = int(scores.get(node, 0)) + 1
                        ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
                        return [node for node, _ in ranked[:max(1, int(limit))]]

                    def _build_agent_role_overview(
                        pressure_pct_before,
                        velocity_pct_before,
                        pressure_nodes_non_conform,
                        velocity_nodes_non_conform,
                        total_nodes,
                        pressure_diag_payload,
                        energy_diag_payload,
                        crossing_rows_payload,
                        dialogue_payload,
                        technical_actions_payload,
                        operations_actions_payload,
                    ):
                        under_nodes = list((pressure_diag_payload or {}).get('persistent_under_nodes', []) or [])
                        top_under_node = str(under_nodes[0][0]) if under_nodes else 'N/A'
                        top_under_ratio = 100.0 * _safe_float(under_nodes[0][1], 0.0) if under_nodes else 0.0

                        low_velocity_nodes = len(list((energy_diag_payload or {}).get('persistent_low_velocity_nodes', []) or []))
                        high_velocity_nodes = int(vitesse_kpi.get('high_velocity_nodes_count', 0) or 0)
                        if high_velocity_nodes <= 0:
                            high_velocity_nodes = max(0, int(velocity_nodes_non_conform) - int(low_velocity_nodes))

                        rows = [row for row in list(crossing_rows_payload or []) if isinstance(row, dict)]
                        max_drop = 0.0
                        length_for_max_drop_m = None
                        anomaly_count = 0
                        for row in rows:
                            drop = _safe_float(row.get('segment_delta_p', row.get('max_drop', row.get('delta_h_total_m', 0.0))), 0.0)
                            length_km = _safe_float(row.get('length_km', 0.0), 0.0)
                            if drop > max_drop:
                                max_drop = drop
                                length_for_max_drop_m = int(round(length_km * 1000.0)) if length_km > 0 else None
                            if length_km <= 0.0 and drop > 0.0:
                                anomaly_count += 1
                                continue
                            if length_km > 0.0:
                                slope_m_per_km = drop / length_km
                                if slope_m_per_km > 120.0:
                                    anomaly_count += 1

                        critical_segments_count = len(rows)
                        zone_candidates = _extract_priority_bd_nodes(
                            list(dialogue_payload or []) + list(technical_actions_payload or []) + list(operations_actions_payload or []),
                            limit=6,
                        )

                        confidence_score = 100
                        # Données manquantes ou valeur à 0 - vérifier si c'est une donnée manquante ou un réseau parfait
                        data_missing_penalty = 0
                        if pressure_pct_before <= 0.0 and velocity_pct_before <= 0.0:
                            # Si les deux sont à 0, soit les données sont manquantes, soit le réseau est parfait
                            # On applique une petite pénalité pour données manquantes
                            data_missing_penalty = 10
                            confidence_score -= data_missing_penalty
                        else:
                            # Au moins une valeur est présente - appliquer les pénalités normales
                            if pressure_pct_before >= 50.0:
                                confidence_score -= 35
                            elif pressure_pct_before >= 30.0:
                                confidence_score -= 20
                            elif pressure_pct_before > 0:
                                confidence_score -= 5  # Pénalité légère pour petite non-conformité
                            if velocity_pct_before >= 80.0:
                                confidence_score -= 35
                            elif velocity_pct_before >= 50.0:
                                confidence_score -= 20
                            elif velocity_pct_before > 0:
                                confidence_score -= 5  # Pénalité légère pour petite non-conformité
                        if anomaly_count > 0:
                            confidence_score -= 15
                        if critical_segments_count <= 0:
                            confidence_score -= 10
                        confidence_score = max(0, min(100, confidence_score))

                        if confidence_score < 45:
                            confidence_level = 'Low'
                        elif confidence_score < 70:
                            confidence_level = 'Medium'
                        else:
                            confidence_level = 'High'

                        hydraulic_constat = (
                            f"{critical_segments_count} segment(s) critique(s), chute max {max_drop:.2f} m"
                            + (f" sur {length_for_max_drop_m} m" if length_for_max_drop_m else '')
                            + '.'
                        )
                        if anomaly_count > 0:
                            hydraulic_constat += f" {anomaly_count} incohérence(s) potentielle(s) de pente/données détectée(s)."

                        return {
                            'pressure': {
                                'constat': (
                                    f"{int(pressure_nodes_non_conform)} nœud(s) en non-conformité pression"
                                    + (f", dont {top_under_node} en dépression ({top_under_ratio:.2f}% des pas)." if top_under_node != 'N/A' else '.')
                                ),
                                'directives': [
                                    'Prioriser les zones à plus forte non-conformité pression.',
                                    'Déclencher une alerte sanitaire en cas de dépression persistante.',
                                    'Proposer un recalibrage automatique des coefficients de rugosité.',
                                ],
                            },
                            'energy': {
                                'constat': (
                                    f"{int(velocity_nodes_non_conform)} nœud(s) avec vitesse non conforme (~{velocity_pct_before:.1f}% du réseau)."
                                ),
                                'directives': [
                                    f"Identifier les zones de stagnation ({int(low_velocity_nodes)} nœud(s) à basse vitesse).",
                                    f"Vérifier la surconsommation sur les points à haute vitesse ({int(high_velocity_nodes)} nœud(s)).",
                                    "Générer des scénarios d'optimisation de pompage (pression + énergie).",
                                ],
                            },
                            'hydraulic': {
                                'constat': hydraulic_constat,
                                'directives': [
                                    'Cartographier les pertes de charge excessives sur les couloirs critiques.',
                                    'Détecter les incohérences de pente et qualifier les anomalies de données.',
                                    'Proposer une re-sectorisation et/ou adaptation des diamètres.',
                                ],
                            },
                            'coordinator': {
                                'constat': (
                                    f"Non-conformité globalisée (~{pressure_pct_before:.1f}% pression, {velocity_pct_before:.1f}% vitesse)."
                                ),
                                'confidence': {
                                    'score': confidence_score,
                                    'level': confidence_level,
                                },
                                'priority_zones': zone_candidates,
                                'directives': [
                                    f"Fusionner les verdicts et publier un score de confiance multi-agents ({confidence_level}).",
                                    'Déclencher un plan combiné: recalibrage pression + optimisation pompage + correction des données.',
                                    'Prioriser les interventions sur les zones critiques détectées.',
                                ],
                            },
                            'synthesis': [
                                'Pression -> sécuriser les zones en dépression.',
                                'Énergie -> optimiser pompage et vitesses.',
                                'Hydraulique -> corriger pertes de charge et incohérences.',
                                'Coordinateur -> consolider les verdicts et piloter le plan global.',
                            ],
                            'network': {
                                'total_nodes': int(total_nodes),
                            },
                        }

                    def _build_sectorization_impact(injected_items, future_actions_list, compare_future_payload, crossing_rows):
                        pressure_current = _safe_float(((compare_future_payload.get('pressure', {}) or {}).get('current', {}) or {}).get('mean_rate', 0.0), 0.0)
                        pressure_future = _safe_float(((compare_future_payload.get('pressure', {}) or {}).get('future', {}) or {}).get('mean_rate', pressure_current), pressure_current)
                        velocity_current = _safe_float(((compare_future_payload.get('velocity', {}) or {}).get('current', {}) or {}).get('mean_rate', 0.0), 0.0)
                        velocity_future = _safe_float(((compare_future_payload.get('velocity', {}) or {}).get('future', {}) or {}).get('mean_rate', velocity_current), velocity_current)

                        reduction_ratio_pressure = 0.0
                        if pressure_current > 1e-9:
                            reduction_ratio_pressure = max(0.0, min(1.0, (pressure_current - pressure_future) / pressure_current))

                        targeted_tokens = set()
                        for item in injected_items:
                            targeted_tokens.update(_extract_asset_tokens(item.get('location', '')))
                            targeted_tokens.update(_extract_asset_tokens(item.get('action', '')))
                        for action in future_actions_list:
                            targeted_tokens.update(_extract_asset_tokens(action))

                        impacts = []
                        seen_segments = set()
                        crossing_rows = list(crossing_rows or [])
                        if targeted_tokens and crossing_rows:
                            for row in crossing_rows:
                                if not isinstance(row, dict):
                                    continue
                                segment_id = str(row.get('segment_id', 'N/A'))
                                segment_tokens = set(_extract_asset_tokens(segment_id))
                                segment_tokens.update(_extract_asset_tokens(row.get('representative_node', '')))
                                for n in list(row.get('under_pressure_nodes', []) or []):
                                    segment_tokens.update(_extract_asset_tokens(n))
                                for n in list(row.get('over_pressure_nodes', []) or []):
                                    segment_tokens.update(_extract_asset_tokens(n))
                                if not (segment_tokens & targeted_tokens):
                                    continue

                                seg_key = segment_id.upper()
                                if seg_key in seen_segments:
                                    continue
                                seen_segments.add(seg_key)

                                delta_p_before = _safe_float(row.get('segment_delta_p', 0.0), 0.0)
                                delta_p_after = max(0.0, delta_p_before * (1.0 - reduction_ratio_pressure))
                                affected_before = int(row.get('affected_nodes_count', 0) or 0)
                                affected_after = int(round(max(0.0, affected_before * (1.0 - reduction_ratio_pressure))))

                                impacts.append({
                                    'segment_id': segment_id,
                                    'representative_node': row.get('representative_node', 'N/A'),
                                    'targeted_assets': sorted(segment_tokens & targeted_tokens),
                                    'affected_nodes_before': affected_before,
                                    'affected_nodes_after': affected_after,
                                    'affected_nodes_delta': affected_after - affected_before,
                                    'segment_delta_p_before': round(delta_p_before, 3),
                                    'segment_delta_p_after': round(delta_p_after, 3),
                                    'segment_delta_p_gain': round(delta_p_before - delta_p_after, 3),
                                    'pressure_non_conformity_pct_before': round(pressure_current, 2),
                                    'pressure_non_conformity_pct_after': round(pressure_future, 2),
                                    'pressure_non_conformity_pct_gain': round(pressure_current - pressure_future, 2),
                                    'velocity_non_conformity_pct_before': round(velocity_current, 2),
                                    'velocity_non_conformity_pct_after': round(velocity_future, 2),
                                    'velocity_non_conformity_pct_gain': round(velocity_current - velocity_future, 2),
                                    'estimation_basis': 'Projection locale calculée à partir du gain comparatif futur global et du croisement temporel-spatial.',
                                })

                        if not impacts and targeted_tokens:
                            fallback_tokens = sorted(targeted_tokens)
                            for token in fallback_tokens[:8]:
                                impacts.append({
                                    'segment_id': token,
                                    'representative_node': token,
                                    'targeted_assets': [token],
                                    'affected_nodes_before': None,
                                    'affected_nodes_after': None,
                                    'affected_nodes_delta': None,
                                    'segment_delta_p_before': None,
                                    'segment_delta_p_after': None,
                                    'segment_delta_p_gain': None,
                                    'pressure_non_conformity_pct_before': round(pressure_current, 2),
                                    'pressure_non_conformity_pct_after': round(pressure_future, 2),
                                    'pressure_non_conformity_pct_gain': round(pressure_current - pressure_future, 2),
                                    'velocity_non_conformity_pct_before': round(velocity_current, 2),
                                    'velocity_non_conformity_pct_after': round(velocity_future, 2),
                                    'velocity_non_conformity_pct_gain': round(velocity_current - velocity_future, 2),
                                    'estimation_basis': 'Tronçon/actif ciblé identifié dans les actions, sans métrique crossing locale disponible.',
                                })

                        return {
                            'targeted_assets': sorted(targeted_tokens),
                            'items': impacts[:20],
                            'is_estimated': True,
                        }

                    before_critical = float(worst_before.get('critical_issues', 0) or 0)
                    after_critical = float(final_summary.get('critical_issues', 0) or 0)
                    before_warnings = float(worst_before.get('warnings', 0) or 0)
                    after_warnings = float(final_summary.get('warnings', 0) or 0)
                    before_pressure_non_conformity = _safe_float(worst_before.get('pressure_non_conformity_pct', 0.0), 0.0)
                    before_velocity_non_conformity = _safe_float(worst_before.get('velocity_non_conformity_pct', 0.0), 0.0)
                    pressure_conformity_after = _safe_float(service_kpi.get('pressure_conformity_pct', 0.0), 0.0)
                    after_pressure_non_conformity = max(0.0, 100.0 - pressure_conformity_after)
                    nodes_total_after = int(final_summary.get('nodes_total', 0) or 0)
                    velocity_nodes_after = int(vitesse_kpi.get('velocity_non_ok_nodes_count', final_summary.get('links_non_conform', 0)) or 0)
                    after_velocity_non_conformity = (100.0 * velocity_nodes_after / max(1, nodes_total_after)) if nodes_total_after > 0 else 0.0

                    pressure_cf_current = _safe_float(((comparatif_futur.get('pressure', {}) or {}).get('current', {}) or {}).get('mean_rate', before_pressure_non_conformity), before_pressure_non_conformity)
                    pressure_cf_future = _safe_float(((comparatif_futur.get('pressure', {}) or {}).get('future', {}) or {}).get('mean_rate', after_pressure_non_conformity), after_pressure_non_conformity)
                    velocity_cf_current = _safe_float(((comparatif_futur.get('velocity', {}) or {}).get('current', {}) or {}).get('mean_rate', before_velocity_non_conformity), before_velocity_non_conformity)
                    velocity_cf_future = _safe_float(((comparatif_futur.get('velocity', {}) or {}).get('future', {}) or {}).get('mean_rate', after_velocity_non_conformity), after_velocity_non_conformity)

                    dialogue_rounds_count = _extract_rounds_count(dialogue_entries)
                    if dialogue_rounds_count <= 0 and len(dialogue_entries) > 0:
                        dialogue_rounds_count = max(1, (len(dialogue_entries) + 1) // 2)
                    injected_organs = _extract_injected_organs(future_actions + technical_actions)
                    crossing_payload = dict((workflow_payload.get('analysis', {}) or {}).get('crossing', {}) or {})
                    temporal_spatial = dict(crossing_payload.get('temporal_spatial_crossing', {}) or {})
                    crossing_rows = list(temporal_spatial.get('crossing_results', []) or [])
                    sectorization_impact = _build_sectorization_impact(
                        injected_items=injected_organs.get('items', []),
                        future_actions_list=future_actions,
                        compare_future_payload=comparatif_futur,
                        crossing_rows=crossing_rows,
                    )
                    role_overview = _build_agent_role_overview(
                        pressure_pct_before=before_pressure_non_conformity,
                        velocity_pct_before=before_velocity_non_conformity,
                        pressure_nodes_non_conform=int(worst_before.get('nodes_non_conform', final_summary.get('nodes_non_conform', 0)) or 0),
                        velocity_nodes_non_conform=int(worst_before.get('velocity_non_ok_nodes', worst_before.get('links_non_conform', final_summary.get('links_non_conform', 0))) or 0),
                        total_nodes=int(worst_before.get('nodes_total', final_summary.get('nodes_total', 0)) or 0),
                        pressure_diag_payload=pressure_diag,
                        energy_diag_payload=energy_diag,
                        crossing_rows_payload=crossing_rows,
                        dialogue_payload=[json.dumps(entry, ensure_ascii=False) if isinstance(entry, dict) else str(entry) for entry in dialogue_entries],
                        technical_actions_payload=technical_actions,
                        operations_actions_payload=operations_actions,
                    )
                    map_current_web = _to_web_path(maps_payload.get('current'))
                    map_future_web = _to_web_path(maps_payload.get('future'))
                    map_branches_web = _to_web_path(maps_payload.get('branches'))
                    cartes_dir = Path(project_path) / 'outputs' / 'cartes'
                    ensemble_branch_map = cartes_dir / f'branches_critiques_{project_id}_ensemble.png'
                    try:
                        create_critical_profiles_map(
                            project_path=Path(project_path),
                            output_dir=cartes_dir,
                            top_per_zone=5,
                            scenario_name=str(worst_scenario or '').strip() or None,
                        )
                    except Exception:
                        pass
                    if ensemble_branch_map.exists():
                        map_branches_ensemble_web = _to_web_path(ensemble_branch_map.as_posix())
                    else:
                        map_branches_ensemble_web = map_branches_web

                    map_branches_sources_web = []
                    for source_map in sorted(cartes_dir.glob(f'branches_critiques_{project_id}_source_*.png')):
                        source_suffix = source_map.stem.replace(f'branches_critiques_{project_id}_source_', '')
                        map_branches_sources_web.append(
                            {
                                'source': source_suffix,
                                'label': f"Source {source_suffix.replace('_', ' ')}",
                                'url': _to_web_path(source_map.as_posix()),
                            }
                        )

                    if (not _web_path_exists(map_branches_ensemble_web)) and _web_path_exists(map_branches_web):
                        map_branches_ensemble_web = map_branches_web

                    selected_map_web = map_future_web or map_branches_ensemble_web or map_current_web

                    workflow_payload['workflow_auto'] = {
                        'enabled': True,
                        'phase': 'detailed_completed',
                        'selected_profile': selected_profile,
                        'screening_scenarios': ['NORMAL', 'JOUR', 'NUIT', 'POINTE'],
                        'screening_summary': screening_summary,
                        'worst_scenario': worst_scenario,
                        'worst_scenarios_ex_aequo': worst_scenarios_ex_aequo,
                        'is_ex_aequo': len(worst_scenarios_ex_aequo) > 1,
                        'detailed_simulation_scenario': worst_scenario,
                        'requires_confirmation': False,
                        'traceability': traces,
                        'agent_role_overview': role_overview,
                        'agent_interventions': {
                            'technical_actions_count': len(technical_actions),
                            'operations_actions_count': len(operations_actions),
                            'future_variants_count': len(future_variants),
                            'pressure_agent': {
                                'status': str((agents_payload.get('pressure', {}) or {}).get('status', 'N/A')),
                                'recurrence_detected': bool(pressure_diag.get('recurrence')),
                                'recurrence_ratio_pct': round(100.0 * _safe_float(pressure_diag.get('recurrence_ratio', 0.0), 0.0), 2),
                                'persistent_under_nodes_count': len(list(pressure_diag.get('persistent_under_nodes', []) or [])),
                                'analysis': str((agents_payload.get('pressure', {}) or {}).get('analysis', '')),
                            },
                            'energy_agent': {
                                'status': str((agents_payload.get('energy', {}) or {}).get('status', 'N/A')),
                                'recurrence_detected': bool(energy_diag.get('recurrence')),
                                'oscillation_detected': bool(energy_diag.get('oscillation')),
                                'persistent_low_velocity_nodes_count': len(list(energy_diag.get('persistent_low_velocity_nodes', []) or [])),
                                'analysis': str((agents_payload.get('energy', {}) or {}).get('analysis', '')),
                            },
                            'hydraulic_agent': {
                                'critical_segments_count': len(crossing_rows),
                                'max_pressure_drop_m': round(max([_safe_float(row.get('segment_delta_p', row.get('max_drop', row.get('delta_h_total_m', 0.0))), 0.0) for row in crossing_rows if isinstance(row, dict)] + [0.0]), 3),
                                'analysis': str((((desktop.get('crossing_analysis', {}) or {}).get('summary', '')) or '')),
                            },
                            'coordinator_agent': {
                                'confidence_level': str((((role_overview.get('coordinator', {}) or {}).get('confidence', {}) or {}).get('level', 'N/A'))),
                                'confidence_score': int((((role_overview.get('coordinator', {}) or {}).get('confidence', {}) or {}).get('score', 0) or 0)),
                                'priority_zones': list(((role_overview.get('coordinator', {}) or {}).get('priority_zones', []) or [])),
                            },
                            'iterations': {
                                'dialogue_turns_count': len(dialogue_entries),
                                'dialogue_rounds_count': int(dialogue_rounds_count),
                                'max_rounds_config': int((desktop.get('params_used', {}) or {}).get('max_rounds', 0) or 0),
                                'future_variants_evaluated': len(future_variants),
                                'optimization_iterations': int(comparatif_futur.get('optimization_iterations', 0) or 0),
                            },
                            'agent_assessment': list(comparatif_futur.get('agent_assessment', []) or []),
                        },
                        'gains_after_actions': {
                            'reference_scenario': worst_scenario,
                            'source_mode': 'comparatif_futur' if bool(comparatif_futur) else 'global_summary',
                            'critical_issues_before': before_critical,
                            'critical_issues_after': after_critical,
                            'critical_issues_delta': after_critical - before_critical,
                            'warnings_before': before_warnings,
                            'warnings_after': after_warnings,
                            'warnings_delta': after_warnings - before_warnings,
                            'pressure_non_conformity_pct_before': round(pressure_cf_current, 2),
                            'pressure_non_conformity_pct_after': round(pressure_cf_future, 2),
                            'pressure_non_conformity_pct_gain': round(pressure_cf_current - pressure_cf_future, 2),
                            'velocity_non_conformity_pct_before': round(velocity_cf_current, 2),
                            'velocity_non_conformity_pct_after': round(velocity_cf_future, 2),
                            'velocity_non_conformity_pct_gain': round(velocity_cf_current - velocity_cf_future, 2),
                            'sectorization_impact': sectorization_impact,
                        },
                        'injected_organs': {
                            'total_count': injected_organs.get('total_count', 0),
                            'counts_by_type': injected_organs.get('counts_by_type', {}),
                            'items': injected_organs.get('items', []),
                        },
                        'maps': {
                            'current_map': map_current_web,
                            'future_map': map_future_web,
                            'critical_branches_map': map_branches_web,
                            'critical_branches_map_ensemble': map_branches_ensemble_web,
                            'critical_branches_source_maps': map_branches_sources_web,
                            'selected_visual_map': selected_map_web,
                        },
                    }

                    from core.results_manager import write_split_results
                    write_split_results(Path(project_path), workflow_payload, write_export=False)

                    with open(f'{project_path}/simulation_status.json', 'w', encoding='utf-8') as f:
                        json.dump({
                            'status': 'completed',
                            'progress': 100,
                            'message': f'Workflow automatique terminé après confirmation. Scénario critique traité: {worst_scenario}.',
                            'results': workflow_payload,
                        }, f, ensure_ascii=False, indent=2)

                    if os.path.exists(pending_file):
                        os.remove(pending_file)

                except Exception as e:
                    with open(f'{project_path}/simulation_status.json', 'w', encoding='utf-8') as f:
                        json.dump({
                            'status': 'error',
                            'progress': 0,
                            'message': f'Erreur workflow auto (phase détaillée): {str(e)}',
                            'error': str(e),
                        }, f, ensure_ascii=False, indent=2)

            with open(f'{project_path}/simulation_status.json', 'w', encoding='utf-8') as f:
                json.dump({
                    'status': 'running',
                    'progress': 0,
                    'message': 'Initialisation de la simulation détaillée après confirmation...',
                }, f, ensure_ascii=False, indent=2)

            thread = threading.Thread(target=run_detailed_async)
            thread.daemon = True
            thread.start()

            return jsonify({
                'success': True,
                'message': 'Simulation détaillée lancée après confirmation',
                'status': 'running',
            })

        except Exception as e:
            return jsonify({'success': False, 'error': f'Erreur lors du lancement détaillé: {str(e)}'}), 500

    @app.route('/simulation_status/<project_id>')
    def simulation_status(project_id):
        """Statut de la simulation ; un « running » sans activité depuis 30 minutes est interrompu."""
        try:
            project_path = Path(f'projects/{project_id}')
            status_file = project_path / 'simulation_status.json'

            if status_file.exists():
                try:
                    with open(status_file, 'r', encoding='utf-8') as f:
                        status = json.load(f)
                except json.JSONDecodeError:
                    return jsonify({
                        'status': 'interrupted',
                        'progress': 0,
                        'message': 'État du calcul illisible : relancez la simulation.'
                    })
                if str(status.get('status', '')).lower() == 'running' and not simulation_en_cours(project_path):
                    status = dict(status)
                    status['status'] = 'interrupted'
                    status['message'] = "Calcul interrompu : aucune activité depuis 30 minutes. Relancez la simulation."
                return jsonify(status)
            return jsonify({'status': 'not_started'})

        except Exception as e:
            return jsonify({
                'status': 'interrupted',
                'progress': 0,
                'message': f'Statut temporairement indisponible: {str(e)}'
            })

    @app.route('/stop_simulation/<project_id>', methods=['POST'])
    def stop_simulation(project_id):
        """Arrête la simulation en cours pour un projet."""
        from datetime import datetime, timezone
        from core.jobs import cancel_job

        reason = "Simulation arrêtée par l'utilisateur"
        if request.is_json and request.json:
            reason = request.json.get('reason', reason)

        project_path = Path(f'projects/{project_id}')
        status_file = project_path / 'simulation_status.json'
        job_id = None

        if status_file.exists():
            try:
                with open(status_file, 'r', encoding='utf-8') as f:
                    cur_data = json.load(f)
                    job_id = cur_data.get('job_id')
            except Exception:
                cur_data = {}
        else:
            cur_data = {}

        if job_id:
            try:
                cancel_job(job_id, reason=reason)
            except Exception:
                pass

        cur_data['status'] = 'cancelled'
        cur_data['message'] = reason
        cur_data['error'] = reason
        cur_data['updated_at'] = datetime.now(timezone.utc).isoformat()

        try:
            project_path.mkdir(parents=True, exist_ok=True)
            with open(status_file, 'w', encoding='utf-8') as f:
                json.dump(cur_data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning("Échec écriture status_file pour annulation: %s", e)

        return jsonify({'success': True, 'message': reason, 'status': 'cancelled'})

    @app.route('/api/jobs/<job_id>')
    def api_get_job(job_id):
        """Endpoint JSON retournant l'état d'un job asynchrone."""
        from core.jobs import get_job_info
        info = get_job_info(job_id)
        if not info:
            return jsonify({'error': f'Job {job_id} introuvable'}), 404
        return jsonify({'success': True, 'job': info})

    @app.route('/api/projects/<project_id>/jobs')
    def api_list_project_jobs(project_id):
        """Endpoint JSON listant l'historique des jobs d'un projet."""
        from core.jobs import list_project_jobs
        limit = request.args.get('limit', 10, type=int)
        jobs = list_project_jobs(project_id, limit=limit)
        return jsonify({'success': True, 'project_id': project_id, 'jobs': jobs})

    @app.route('/api/jobs/<job_id>/cancel', methods=['POST'])
    def api_cancel_job(job_id):
        """Endpoint JSON permettant d'annuler un job en cours ou en attente."""
        from core.jobs import cancel_job
        reason = request.json.get('reason', "Annulé par l'utilisateur") if request.is_json else "Annulé par l'utilisateur"
        ok = cancel_job(job_id, reason=reason)
        if not ok:
            return jsonify({'success': False, 'error': f"Impossible d'annuler le job {job_id} (introuvable ou déjà terminé)"}), 400
        return jsonify({'success': True, 'message': f'Job {job_id} annulé avec succès'})

    @app.route('/api/projects/<project_id>/simulations')
    def api_list_project_simulations(project_id):
        """Endpoint JSON listant l'historique des simulations d'un projet."""
        from sqlalchemy import select, desc
        from core.database import get_db_session
        from core.models import Simulation, Project

        limit = request.args.get('limit', 20, type=int)
        with get_db_session() as session:
            sims = session.execute(
                select(Simulation)
                .join(Project, Project.id == Simulation.project_id)
                .where((Project.slug == project_id) | (Project.id == project_id))
                .order_by(desc(Simulation.created_at))
                .limit(limit)
            ).scalars().all()

            sims_data = [
                {
                    'id': s.id,
                    'scenario_name': s.scenario_name,
                    'variant_key': s.variant_key,
                    'status': s.status,
                    'summary_kpis': s.summary_kpis,
                    'execution_time_seconds': s.execution_time_seconds,
                    'created_at': s.created_at.isoformat() if s.created_at else None,
                }
                for s in sims
            ]
            return jsonify({'success': True, 'project_id': project_id, 'simulations': sims_data})


_register_routes_on(bp_workflow)


def register_workflow_routes(app):
    """Enregistre le blueprint du workflow (compatibilité descendante)."""
    if 'workflow' not in app.blueprints:
        app.register_blueprint(bp_workflow)
