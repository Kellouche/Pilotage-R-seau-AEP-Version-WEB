"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Lecture d'un document joint à un projet (PDF, Word, tableur, texte) : texte, pressions, débits et seuils relevés
        avec leur page et leur contexte, qualité de ces relevés, puis application des seuils lus aux réglages du
        calcul quand l'utilisateur ne les a pas modifiés. Aucune route ici : web_core/web_routes_workflow.py.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

EXTENSIONS_ADMISES = {".pdf", ".docx", ".xlsx", ".xls", ".json", ".txt", ".csv"}
SEUILS_PAR_DEFAUT = {
    "pressure_min": 20.0,
    "pressure_max": 70.0,
    "velocity_min": 0.30,
    "velocity_max": 2.00,
}


def nom_de_fichier_sur(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", str(name or "").strip())
    return cleaned or "document"


def texte_du_document(file_path: Path, ext: str) -> str:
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


def pages_du_pdf(file_path: Path) -> list:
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
                # Un seuil n'est retenu que si le document dit lequel ; une vitesse sans « min » ni « max » est une mesure.
                maximum = re.search(r"max|<", match.group(0), flags=re.IGNORECASE)
                minimum = re.search(r"min|>", match.group(0), flags=re.IGNORECASE)
                cle = "" if bool(maximum) == bool(minimum) else "velocity_max" if maximum else "velocity_min"
                _append_unique_evidence(
                    threshold_evidence,
                    seen_threshold,
                    {
                        "kind": kind if cle else "velocity_measurement",
                        "key": cle,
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


def analyser_document(text: str, pages=None) -> dict:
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


def dernieres_indications(project_path: Path) -> dict:
    try:
        latest = project_path / "inputs" / "extracted" / "document_insights_latest.json"
        if not latest.exists():
            return {}
        payload = json.loads(latest.read_text(encoding="utf-8"))
        return dict(payload.get("insights", {}) or {})
    except Exception:
        return {}


def appliquer_seuils_du_document(payload: dict, project_path: Path, sim_config: dict):
    payload = dict(payload or {})
    if not _as_bool(payload.get("useDocumentThresholds") or payload.get("use_document_thresholds"), default=False):
        return sim_config, {}
    insights = dernieres_indications(project_path)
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
        default_val = float(SEUILS_PAR_DEFAUT.get(key))
        user_overrode = (user_val is not None) and (abs(user_val - default_val) > 1e-9)
        if user_overrode:
            continue
        sim_config[target_key] = rec_val
        changed[target_key] = rec_val
    return sim_config, changed
