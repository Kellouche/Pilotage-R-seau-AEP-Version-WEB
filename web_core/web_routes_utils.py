"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 10/04/2026
Date de modification : 10/04/2026
Descriptif        : Fonctions utilitaires pour le traitement des requêtes web et workflow.
"""

from __future__ import annotations
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, List, Optional, Set
import pandas as pd

_ALLOWED_DOC_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".xls", ".json", ".txt", ".csv"}
_DEFAULT_THRESHOLDS = {"pressure_min": 20.0, "pressure_max": 70.0, "velocity_min": 0.30, "velocity_max": 2.00}

def _safe_filename(name: str) -> str:
    """Nettoie un nom de fichier pour éviter les caractères spéciaux et injections de chemin."""
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(name or "").strip()) or "document"

def _as_float(value: Any, default: Optional[float] = None) -> Optional[float]:
    """Convertit de manière sécurisée une donnée en float."""
    try: return float(str(value).strip().replace(",", "."))
    except (ValueError, TypeError): return default

def _as_bool(value: Any, default: bool = False) -> bool:
    """Interprète une valeur comme un booléen (gère chaînes, entiers, booléens)."""
    if value is None: return default
    if isinstance(value, bool): return value
    if isinstance(value, (int, float)): return bool(value)
    return str(value).strip().lower() in {"1", "true", "yes", "on", "oui"}

def _get_first(payload: Dict[str, Any], keys: List[str], default: Any = None) -> Any:
    """Récupère la première clé existante dans un dictionnaire parmi une liste."""
    for k in keys:
        if k in payload: return payload[k]
    return default

def _normalize_pump_mode(value: str) -> str:
    """Normalise le mode de régulation de la pompe (speed ou onoff)."""
    t = str(value or "").strip().lower()
    if t in {"speed", "vitesse variable", "variable speed", "vv"}: return "speed"
    return "onoff"

def _normalize_time_step_seconds(value: Any) -> float:
    """Normalise le pas de temps (heures ou secondes) en secondes."""
    raw = _as_float(value, default=0.0)
    return float(raw) * 3600.0 if (0.0 < raw <= 24.0) else float(raw)

def _normalize_datetime_text(value: str) -> str:
    """Assure un format datetime standard YYYY-MM-DD HH:MM:SS."""
    t = str(value or "").strip().replace("T", " ")
    return f"{t}:00" if len(t) == 16 else t

def _to_web_path(raw_path: Any) -> str:
    """Convertit un chemin système en chemin relatif accessible par le serveur web."""
    if not raw_path: return ""
    t = str(raw_path).strip().replace("\\", "/")
    if t.upper() in {"N/A", "NONE"}: return ""
    if "/projects/" in t: t = t[t.find("/projects/"):]
    return t if t.startswith("/") else f"/{t}"

def _extract_text_from_document(path: Path, ext: str) -> str:
    """Extrait le texte brut depuis divers formats de documents (PDF, DOCX, XLSX, etc.)."""
    e = ext.lower()
    if e in {".txt", ".csv"}: return path.read_text(encoding="utf-8-sig", errors="ignore")
    if e == ".json":
        try: return json.dumps(json.loads(path.read_text(encoding="utf-8-sig", errors="ignore")), ensure_ascii=False, indent=2)
        except: return path.read_text(encoding="utf-8-sig", errors="ignore")
    if e == ".pdf":
        from pypdf import PdfReader
        return "\n".join([(p.extract_text() or "") for p in PdfReader(str(path)).pages])
    if e == ".docx":
        try:
            import docx; return "\n".join([p.text for p in docx.Document(str(path)).paragraphs if p.text])
        except:
            with zipfile.ZipFile(path, "r") as zf: root = ET.fromstring(zf.read("word/document.xml"))
            return "\n".join([n.text for n in root.iter() if n.tag.endswith("}t") and n.text])
    if e in {".xlsx", ".xls"}:
        xls = pd.ExcelFile(path)
        return "\n".join([f"[Feuille: {s}]\n{xls.parse(s).head(50).to_csv(index=False, sep=';')}" for s in xls.sheet_names[:3]])
    return ""

def _extract_pdf_pages_text(path: Path) -> List[Dict[str, Any]]:
    """Extrait le texte page par page d'un PDF pour une analyse granulaire."""
    from pypdf import PdfReader
    return [{"page": i, "text": p.extract_text() or ""} for i, p in enumerate(PdfReader(str(path)).pages, 1)]

def _clean_context_excerpt(text: str, start: int, end: int, radius: int = 90) -> str:
    """Extrait un fragment de texte autour d'une position donnée (nettoyage blancs)."""
    c = " ".join(str(text or "").split())
    if not c: return ""
    return c[max(0, start-radius) : min(len(c), end+radius)]

def _extract_document_evidence(text: str, pages: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Identifie les preuves (pression, débit, unités) par analyse de motifs (regex)."""
    pgs = pages or [{"page": 1, "text": str(text or "")}]
    res = {"pressure": [], "flow": [], "thresholds": [], "entities": {"sectors": [], "pumping": []}, "page_count": len(pgs)}
    seen_p, seen_f, seen_t, seen_s, seen_pm = set(), set(), set(), set(), set()
    
    pat_p = [(r"(P\s*[<>]=?\s*([0-9]+(?:[.,][0-9]+)?)\s*bar)", "bar", "high"), (r"([0-9]+(?:[.,][0-9]+)?)\s*bar", "bar", "medium")]
    pat_f = [(r"([0-9]+(?:[.,][0-9]+)?)\s*m[³3]\s*/\s*h", "m3/h", "high"), (r"([0-9]+(?:[.,][0-9]+)?)\s*m[³3]\s*/\s*j", "m3/j", "medium")]
    ext_s = r"(Hassi\s+Mefsoukh\s+PH|Hassi\s+Mefsoukh\s+Centre|Bouamama)"
    ext_pm = r"(Station\s+de\s+pompage\s+[A-Z0-9_-]+|pompage\s+[A-Z0-9_-]+|pompe\s+[A-Z0-9_-]+)"

    for pg in pgs:
        p_num, p_txt = int(pg["page"]), " ".join(str(pg["text"]).split())
        for pat, unit, rel in pat_p:
            for m in re.finditer(pat, p_txt, re.IGNORECASE):
                val = _as_float(m.group(2) if m.lastindex >= 2 else m.group(1))
                if val and 0.1 <= val <= 25.0:
                    k = ("pressure", val, unit, p_num, _clean_context_excerpt(p_txt, m.start(), m.end()))
                    if k not in seen_p: seen_p.add(k); res["pressure"].append({"kind": "pressure_measurement", "value": val, "unit": unit, "page": p_num, "reliability": rel, "context": k[4]})
        for pat, unit, rel in pat_f:
            for m in re.finditer(pat, p_txt, re.IGNORECASE):
                val = _as_float(m.group(1))
                if val:
                    k = ("flow", val, unit, p_num, _clean_context_excerpt(p_txt, m.start(), m.end()))
                    if k not in seen_f: seen_f.add(k); res["flow"].append({"kind": "flow_measurement", "value": val, "unit": unit, "page": p_num, "reliability": rel, "context": k[4]})
        for m in re.finditer(ext_s, p_txt, re.IGNORECASE):
            k = (m.group(1), p_num); 
            if k not in seen_s: seen_s.add(k); res["entities"]["sectors"].append({"name": k[0], "page": p_num, "context": _clean_context_excerpt(p_txt, m.start(), m.end())})
        for m in re.finditer(ext_pm, p_txt, re.IGNORECASE):
            k = (" ".join(m.group(1).split()), p_num)
            if k not in seen_pm: seen_pm.add(k); res["entities"]["pumping"].append({"name": k[0], "page": p_num, "context": _clean_context_excerpt(p_txt, m.start(), m.end())})
    return res

def _extract_simulation_insights(text: str, pages: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Synthétise les informations clés pour la configuration de la simulation."""
    raw = str(text or ""); c = " ".join(raw.split()); ev = _extract_document_evidence(raw, pages)
    rel_p = len([x for x in ev["pressure"] if x["reliability"] in {"high", "medium"}])
    rel_f = len([x for x in ev["flow"] if x["reliability"] == "high"])
    amb = len([x for x in ev["flow"] if x["unit"] == "%"]) + len([x for x in ev["pressure"] if x["reliability"] == "low"])
    score = max(0, min(100, rel_p*15 + rel_f*20 + min(len(ev["entities"]["sectors"]),3)*5 + min(len(ev["entities"]["pumping"]),2)*5 - amb*10))
    qual = {"status": "fiable_structurée" if rel_p>=1 and rel_f>=1 else "partielle", "score": score, "decision_support": "renforce_decisionnel" if score>60 else "indicatif"}
    
    kws = {k: bool(re.search(p, c, re.IGNORECASE)) for k,p in [("pression",r"\bpression\b|\bpressure\b"), ("debit",r"\bdébit\b|\bflow\b"), ("horaire",r"\bhoraire\b|\bpattern\b"), ("reservoir",r"\br[ée]servoir\b|\btank\b"), ("pompage",r"\bpompage\b|\bpump\b")]}
    return {"pressure_values_detected": [str(x["value"]) for x in ev["pressure"][:20]], "flow_values_detected": [str(x["value"]) for x in ev["flow"][:20]], "datetime_detected": re.findall(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}", c)[:10], "keyword_flags": kws, "data_quality": qual, "entities": ev["entities"]}

def _apply_document_thresholds(payload: Dict[str, Any], project_path: Path, sim_config: Dict[str, Any]) -> tuple[Dict[str, Any], Dict[str, Any]]:
    """Surcharge les seuils de simulation par ceux extraits des documents du projet."""
    if not _as_bool(_get_first(payload, ["use_document_thresholds", "useDocumentThresholds"])): return sim_config, {}
    try:
        latest = project_path / "inputs" / "extracted" / "document_insights_latest.json"
        if not latest.exists(): return sim_config, {}
        ins = json.loads(latest.read_text(encoding="utf-8")).get("insights", {})
        th = ins.get("recommended_thresholds", {})
        if not th: return sim_config, {}
        changed = {}
        for k, src, dst in [("pressure_min", ["pressureMin","pressure_min"], "seuil"), ("pressure_max", ["pressureMax","pressure_max"], "seuil_max"), ("velocity_min", ["velocityMin","velocity_min"], "seuil_vitesse_min"), ("velocity_max", ["velocityMax","velocity_max"], "seuil_vitesse_max")]:
            v = _as_float(th.get(k))
            if v and not (_as_float(_get_first(payload, src, _DEFAULT_THRESHOLDS[k])) != _DEFAULT_THRESHOLDS[k]):
                sim_config[dst] = v; changed[dst] = v
        return sim_config, changed
    except: return sim_config, {}

def _read_daily_csv(path: Path, val_key: str) -> List[Dict[str, str]]:
    """Lit une chronique journalière au format CSV délimité par des points-virgules."""
    if not path.exists(): return []
    try:
        lines = path.read_text(encoding="utf-8").strip().splitlines()
        if not lines: return []
        h = [i.strip() for i in lines[0].split(";")]
        return [{"date_heure": r.get("date_heure",""), "point_id": r.get("point_id",""), val_key: r.get(val_key, r.get("pression_bar") or r.get("debit_m3_h") or ""), "source": r.get("source",""), "qualite": r.get("qualite","")} for r in [dict(zip(h, l.split(";"))) for l in lines[1:] if len(l.split(";")) >= 3]]
    except: return []

def _write_daily_csv(path: Path, rows: List[Dict[str, Any]], val_key: str, def_point: str):
    """Enregistre les chroniques dans un fichier CSV avec formatage normalisé."""
    path.parent.mkdir(parents=True, exist_ok=True)
    hdr = f"date_heure;point_id;{val_key};source;qualite"
    lines = [hdr]
    for r in rows:
        dt = _normalize_datetime_text(r.get("date_heure", ""))
        v = _as_float(r.get(val_key))
        if dt and v is not None:
             lines.append(f"{dt};{str(r.get('point_id') or def_point)};{v:.2f};{str(r.get('source','manual'))};{str(r.get('qualite','ok'))}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

def _l_s_to_m3_h(value: Any) -> Optional[float]:
    """Conversion l/s -> m3/h."""
    v = _as_float(value)
    return v * 3.6 if v is not None else None

def _m3_h_to_l_s(value: Any) -> Optional[float]:
    """Conversion m3/h -> l/s."""
    v = _as_float(value)
    return v / 3.6 if v is not None else None

def _load_business_bounds(project_path: Path) -> Dict[str, Any]:
    """Charge les limites de débit métiers pour les injections du projet."""
    def_b = {"inlet_flow_bounds": {"global": {"min_m3_h": 0.0, "max_m3_h": 1e6}, "by_point_id": {}}}
    try:
        p = project_path / "inputs" / "config" / "business_bounds.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else def_b
    except: return def_b

def _save_business_bounds(project_path: Path, bounds: Dict[str, Any]) -> bool:
    """Sauvegarde les limites de débit métiers pour les injections du projet."""
    try:
        p = project_path / "inputs" / "config"
        p.mkdir(parents=True, exist_ok=True)
        (p / "business_bounds.json").write_text(json.dumps(bounds, indent=2, ensure_ascii=False), encoding="utf-8")
        return True
    except: return False

def _load_latest_document_insights(project_path: Path) -> Dict[str, Any]:
    """Charge les derniers insights extraits des documents techniques du projet."""
    default = {"insights": {"keyword_flags": {}, "summary": ""}}
    try:
        latest = project_path / "inputs" / "extracted" / "document_insights_latest.json"
        return json.loads(latest.read_text(encoding="utf-8")) if latest.exists() else default
    except: return default
