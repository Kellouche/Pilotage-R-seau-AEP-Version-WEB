"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 07/04/2026
Date de modification : 10/04/2026
Descriptif        : Utilitaires de support pour le pipeline de simulation (KPIs, dossiers, DB).
"""

from __future__ import annotations
import json
import csv
import shutil
import pandas as pd
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, List, Optional

def _progress(progress_cb, pct, msg):
    """Appelle le callback de progression si configuré."""
    if progress_cb:
        try:
            progress_cb(int(pct), str(msg))
        except Exception:
            pass

def _safe_float(value, default=None):
    """Convertit une chaîne en float de manière robuste."""
    try: return float(str(value).strip().replace(",", "."))
    except Exception: return default

def _non_conformity_kpis(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Calcule les indicateurs statistiques de non-conformité (min, max, moyenne)."""
    rows = [x for x in (items or []) if int(x.get("steps", 0) or 0) > 0]
    if not rows: return {"max_node": "N/A", "max_rate": 0.0, "min_node": "N/A", "min_rate": 0.0, "mean_rate": 0.0}
    ranked = sorted(rows, key=lambda x: float(x.get("rate_pct", 0.0)), reverse=True)
    min_ranked = sorted(rows, key=lambda x: float(x.get("rate_pct", 0.0)))
    mean_rate = sum(float(x.get("rate_pct", 0.0)) for x in rows) / len(rows)
    return {"max_node": str(ranked[0].get("node", "N/A")), "max_rate": float(ranked[0].get("rate_pct", 0.0)), "min_node": str(min_ranked[0].get("node", "N/A")), "min_rate": float(min_ranked[0].get("rate_pct", 0.0)), "mean_rate": float(mean_rate)}

def _future_variant_path(base_path: str, variant_key: str, ext: Optional[str] = None) -> str:
    """Génère le chemin du fichier INP pour une variante future donnée."""
    p = Path(base_path)
    if variant_key is None:
        variant_key = "variant"
    elif isinstance(variant_key, dict):
        variant_key = variant_key.get("key") or variant_key.get("label") or "variant"
    elif isinstance(variant_key, (int, float)):
        variant_key = str(int(variant_key))
    else:
        variant_key = str(variant_key)
    
    ext_str = ext if ext is not None else p.suffix
    return str(p.with_name(f"{p.stem}_{variant_key}{ext_str}"))

def _load_document_keyword_flags(project_dir: str | Path) -> Dict[str, Any]:
    """Charge les indicateurs extraits des documents techniques du projet."""
    try:
        latest = Path(project_dir) / "inputs" / "extracted" / "document_insights_latest.json"
        if not latest.exists(): return {}
        payload = json.loads(latest.read_text(encoding="utf-8"))
        return dict(payload.get("insights", {}).get("keyword_flags", {}) or {})
    except Exception: return {}

def _load_inlet_flow_bounds(project_dir: str | Path) -> Dict[str, Any]:
    """Charge les limites métiers pour les débits d'entrée depuis la configuration."""
    default = {"global": {"min_m3_h": 0.0, "max_m3_h": 1e6}, "by_point_id": {}, "source": "default"}
    try:
        cfg = Path(project_dir) / "inputs" / "config" / "business_bounds.json"
        if not cfg.exists(): return default
        root = json.loads(cfg.read_text(encoding="utf-8")).get("inlet_flow_bounds", {})
        gb, bp = root.get("global", {}), root.get("by_point_id", {})
        mn, mx = _safe_float(gb.get("min_m3_h"), 0.0), _safe_float(gb.get("max_m3_h"), 1e6)
        if mx <= mn: mx = mn + 1.0
        return {"global": {"min_m3_h": float(mn), "max_m3_h": float(mx)}, "by_point_id": bp, "source": str(cfg)}
    except Exception: return default

def _bounds_for_point(bounds_cfg: Dict[str, Any], point_id: str) -> Dict[str, float]:
    """Détermine les bornes de débit spécifiques à un point d'injection."""
    out = dict(bounds_cfg.get("global", {}))
    local = bounds_cfg.get("by_point_id", {}).get(str(point_id), {})
    if local:
        mn, mx = _safe_float(local.get("min_m3_h")), _safe_float(local.get("max_m3_h"))
        if mn is not None: out["min_m3_h"] = float(mn)
        if mx is not None: out["max_m3_h"] = float(mx)
    return out

def _compute_inlet_flow_context(project_dir: str | Path, include_docs: bool = False) -> Dict[str, Any]:
    """Calcule le débit moyen d'entrée à partir des séries temporelles journalières."""
    default = {"avg_m3_h": None, "used_count": 0, "valid_count": 0, "rejected_out_of_bounds": 0, "bounds": _load_inlet_flow_bounds(project_dir)}
    try:
        if not project_dir: return default
        p = Path(project_dir) / "inputs" / "daily" / "inlet_flow_timeseries.csv"
        if not p.exists(): return default
        b_cfg, values, valid, rejected = _load_inlet_flow_bounds(project_dir), [], 0, 0
        with p.open("r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f, delimiter=";"):
                if str(row.get("qualite", "")).strip().lower() not in {"ok", "valide", "validé", "admis", "approved"}: continue
                if (not include_docs) and str(row.get("source", "")).strip().lower() == "document_extraction_auto": continue
                valid += 1
                val = _safe_float(row.get("debit_m3_h"))
                if val is None: continue
                b = _bounds_for_point(b_cfg, row.get("point_id", ""))
                if b["min_m3_h"] <= val <= b["max_m3_h"]: values.append(val)
                else: rejected += 1
        return {"avg_m3_h": (sum(values)/len(values)) if values else None, "used_count": len(values), "valid_count": valid, "rejected_out_of_bounds": rejected, "bounds": b_cfg}
    except Exception: return default

def _estimate_base_demand_m3_h(wn_probe) -> Optional[float]:
    """Estime la demande de base totale du réseau à partir du modèle EPANET."""
    try:
        bd = wn_probe.getNodeBaseDemands()
        vec = list(bd.values())[0] if isinstance(bd, dict) and bd else list(bd or [])
        vals = [abs(v) for v in vec if _safe_float(v) is not None and abs(_safe_float(v)) > 1e-12]
        if not vals: return None
        s = sum(vals)
        return s * 3.6 if s <= 100 else s
    except Exception: return None

def _compute_hydraulic_demand_multiplier(wn_probe, project_dir, context=None, include_docs=False) -> float:
    """Calcule le multiplicateur de demande pour aligner le modèle sur les mesures réelles."""
    meas = (context or {}).get("avg_m3_h") or _compute_inlet_flow_context(project_dir, include_docs).get("avg_m3_h")
    base = _estimate_base_demand_m3_h(wn_probe)
    if meas is None or base is None or base <= 1e-6: return 1.0
    return max(0.10, min(3.00, float(meas / base)))

def _inp_has_curves(inp_path: str | Path) -> bool:
    """Vérifie si le fichier INP contient des courbes de pompage définies."""
    try:
        p = Path(inp_path)
        if not p.exists(): return False
        in_c, count = False, 0
        for l in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = l.strip()
            if not s: continue
            if s.startswith("["): in_c = s.upper().startswith("[CURVES]"); continue
            if in_c and not s.startswith(";"): count += 1
        return count > 0
    except Exception: return False

def _build_pumping_context(args, assets, readiness) -> Dict[str, Any]:
    """Synthétise le contexte de pompage (mode, disponibilité des données, manques)."""
    checks = dict(readiness.get("checks", {}) or {})
    in_ok = bool(checks.get("inlet_flow_timeseries", {}).get("ok"))
    hp_mod, hp_ext = bool(assets.get("has_pump", False)), bool(assets.get("has_external_pumping", False))
    any_p = hp_mod or hp_ext
    c_ok = _inp_has_curves(getattr(args, "inp", None)) if hp_mod else False
    if not any_p: m = "gravitaire"
    elif hp_mod: m = "pompage_modele_inp"
    else: m = "pompage_documente_hors_modele"
    miss = []
    if any_p and not in_ok: miss.append("inlet_flow_timeseries")
    if hp_mod and not c_ok: miss.append("pump_curve_or_characteristic")
    return {"mode": m, "has_pump_in_model": hp_mod, "has_external_pumping": hp_ext, "inlet_flow_available": in_ok, "pump_curve_available": c_ok, "missing_inputs": miss, "inlet_flow_context": assets.get("inlet_flow_context", {})}

def _write_kpis_to_database(res, args, run_dt):
    """Enregistre les indicateurs de performance dans la base de données PostgreSQL (Schéma en étoile)."""
    from core.database import get_db_engine
    from core.database_star_helpers import test_database_connection, insert_detail_pression, insert_detail_vitesse, insert_variantes
    from core.database_utils import get_or_create_calendrier, get_or_create_projet, get_or_create_scenario, get_verdict_id
    from sqlalchemy import text
    
    print("\n📊 ENREGISTREMENT DES KPIs EN BASE DE DONNÉES...")
    try:
        e = get_db_engine()
        if e is None: return
        ok, msg = test_database_connection(e)
        if not ok: return
        
        p_name = Path(getattr(args, "project")).name if getattr(args, "project", None) else "unknown"
        id_dt, id_pj = get_or_create_calendrier(e, run_dt), get_or_create_projet(e, p_name, res)
        id_sc = get_or_create_scenario(e, res.get("scenario_name", "default"), args)
        id_vd = get_verdict_id(e, res.get("verdict", "OK"))
        
        k, s, h, v, c = res.get("kpis", {}), res.get("kpis", {}).get("service", {}), res.get("kpis", {}).get("hydraulique", {}), res.get("kpis", {}).get("vitesse_risque", {}), res.get("kpis", {}).get("comparatif_futur", {})
        f_data = {
            'id_projet': id_pj, 'id_date': id_dt, 'id_scenario': id_sc, 'id_verdict': id_vd, 'simulation_timestamp': run_dt,
            'service_steps_total': s.get('steps_total'), 'service_steps_valid': s.get('steps_valid'), 'service_steps_non_ok': s.get('steps_non_ok'), 'service_pressure_conformity_pct': s.get('pressure_conformity_pct'), 'service_verdict_global': s.get('verdict_global'), 'service_critical_hour_h': s.get('critical_hour_h'),
            'hydraulique_node_under_count_critical_step': h.get('node_under_count_critical_step'), 'hydraulique_node_over_count_critical_step': h.get('node_over_count_critical_step'), 'hydraulique_worst_pressure_node': h.get('worst_pressure_node'), 'hydraulique_worst_pressure_m': h.get('worst_pressure_m'), 'hydraulique_pressure_recurrence_ratio_pct': h.get('pressure_recurrence_ratio_pct'), 'hydraulique_persistent_under_nodes_count': h.get('persistent_under_nodes_count'), 'hydraulique_persistent_over_nodes_count': h.get('persistent_over_nodes_count'),
            'vitesse_risque_velocity_non_ok_nodes_count': v.get('velocity_non_ok_nodes_count'), 'vitesse_risque_velocity_steps_non_ok': v.get('velocity_steps_non_ok'), 'vitesse_risque_persistent_low_velocity_nodes_count': v.get('persistent_low_velocity_nodes_count'), 'vitesse_risque_persistent_high_velocity_nodes_count': v.get('persistent_high_velocity_nodes_count'), 'vitesse_risque_procedure_declenchee': v.get('procedure_declenchee'),
            'comparatif_futur_pressure_gain_max_pct': c.get('pressure', {}).get('gain_max_pct') if c else None, 'comparatif_futur_pressure_gain_min_pct': c.get('pressure', {}).get('gain_min_pct') if c else None, 'comparatif_futur_pressure_gain_mean_pct': c.get('pressure', {}).get('gain_mean_pct') if c else None,
            'comparatif_futur_velocity_gain_max_pct': c.get('velocity', {}).get('gain_max_pct') if c else None, 'comparatif_futur_velocity_gain_min_pct': c.get('velocity', {}).get('gain_min_pct') if c else None, 'comparatif_futur_velocity_gain_mean_pct': c.get('velocity', {}).get('gain_mean_pct') if c else None,
            'comparatif_futur_has_gain': c.get('has_gain') if c else None
        }
        pd.DataFrame([f_data]).to_sql('fait_simulation_kpi', e, if_exists='append', index=False)
        with e.connect() as conn: id_sim = int(conn.execute(text("SELECT lastval()")).scalar() or 0)
        insert_detail_pression(e, id_sim, res); insert_detail_vitesse(e, id_sim, res); insert_variantes(e, id_sim, res)
        print(f"✅ Simulation {id_sim} enregistrée en base.")
    except Exception as err: print(f"❌ DB Write Error: {err}")

def _reset_project_outputs(project_dir: str | None):
    """Nettoie les anciens rapports et graphiques avant une nouvelle simulation."""
    if not project_dir: return
    p = Path(project_dir)
    for sub in ["outputs", "data_csv"]:
        d = p / sub
        if d.exists():
            for c in d.iterdir():
                try: (shutil.rmtree(c) if c.is_dir() else c.unlink())
                except: pass
        d.mkdir(parents=True, exist_ok=True)
    for s in ["cartes", "courbes", "logs", "rapports", "reports", "graphiques_300_dpi", "courbes/pression_vitesse"]:
        (p / "outputs" / s).mkdir(parents=True, exist_ok=True)

def _merge_actions(base, extra):
    """Fusionne deux listes d'actions en supprimant les doublons."""
    out, seen = [], set()
    for i in (base or []) + (extra or []):
        t = str(i).strip()
        if t and t not in seen: seen.add(t); out.append(t)
    return out
