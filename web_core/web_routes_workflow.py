from datetime import datetime
from pathlib import Path
import json
import logging
import os
import re
import zipfile
import xml.etree.ElementTree as ET

from flask import Blueprint, jsonify, request

from core.decision_readiness import evaluate_data_readiness
from core.decision_intelligence import build_workflow_readiness_gate
from core.etat_calcul import ecrire_etat, lire_etat
from core.project_manager import ensure_units_reference
from core.tasks.workflow_tasks import lancer_en_arriere_plan
from web_core.etat_resultats import decrire_resultats
from web_core.garde_simulation import MESSAGE_DEJA_EN_COURS, simulation_en_cours

logger = logging.getLogger(__name__)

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

            ecrire_etat(project_path, {
                'job_id': job_id,
                'status': 'running',
                'progress': 0,
                'message': 'Initialisation...',
                'simulation_mode': simulation_mode,
                'readiness_gate': readiness_gate,
            })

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

            payload = dict((data or {}).get('config') or {})
            if not payload:
                payload = dict(data or {})

            base_config, _ = _apply_document_thresholds(payload, Path(project_path), _build_sim_config(payload))
            etat_commun = {'simulation_mode': simulation_mode, 'readiness_gate': readiness_gate}

            def etat_final(resultat):
                workflow = resultat['workflow_auto']
                ex_aequo = workflow['worst_scenarios_ex_aequo']
                note = f" Ex aequo : {', '.join(ex_aequo)}." if len(ex_aequo) > 1 else ''
                return {
                    'status': 'awaiting_confirmation',
                    'message': f"Comparaison terminée. Scénario le plus défavorable : {workflow['worst_scenario']}.{note}",
                    'results': resultat,
                }

            lancer_en_arriere_plan(
                tache='comparaison',
                project_id=project_id,
                arguments={'inp_path': str(inp_candidates[0]), 'base_config': base_config, **etat_commun},
                message_initial='Initialisation de la comparaison des 4 scénarios...',
                etat_final=etat_final,
                etat_commun=etat_commun,
                nb_calculs=4,
            )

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

            lancer_en_arriere_plan(
                tache='calcul_detaille',
                project_id=project_id,
                arguments={'pending': pending},
                message_initial='Initialisation de la simulation détaillée après confirmation...',
                etat_final=lambda resultat: {
                    'status': 'completed',
                    'message': 'Workflow automatique terminé après confirmation. Scénario critique traité: '
                               f"{str(pending.get('worst_scenario', 'NORMAL')).upper()}.",
                    'results': resultat,
                },
                a_supprimer=pending_file,
            )

            return jsonify({
                'success': True,
                'message': 'Simulation détaillée lancée après confirmation',
                'status': 'running',
            })

        except Exception as e:
            return jsonify({'success': False, 'error': f'Erreur lors du lancement détaillé: {str(e)}'}), 500

    @app.route('/simulation_status/<project_id>')
    def simulation_status(project_id):
        """Statut de la simulation et présence de résultats lisibles, même si le dernier calcul a échoué."""
        etat = _lire_etat_simulation(project_id)
        return jsonify({**etat, **decrire_resultats(project_id, etat.get('status', ''))})

    def _lire_etat_simulation(project_id):
        """État enregistré ; un « running » sans activité depuis 30 minutes est interrompu."""
        try:
            project_path = Path(f'projects/{project_id}')
            status_file = project_path / 'simulation_status.json'

            if status_file.exists():
                status = lire_etat(project_path)
                if not status:
                    return {
                        'status': 'interrupted',
                        'progress': 0,
                        'message': 'État du calcul illisible : relancez la simulation.'
                    }
                if str(status.get('status', '')).lower() == 'running' and not simulation_en_cours(project_path):
                    status = dict(status)
                    status['status'] = 'interrupted'
                    status['message'] = "Calcul interrompu : aucune activité depuis 30 minutes. Relancez la simulation."
                return status
            return {'status': 'not_started'}

        except Exception as e:
            return {
                'status': 'interrupted',
                'progress': 0,
                'message': f'Statut temporairement indisponible: {str(e)}'
            }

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
            ecrire_etat(project_path, cur_data)
        except OSError as e:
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
