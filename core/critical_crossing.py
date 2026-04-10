"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 27/03/2026
Date de modification : 10/04/2026
Descriptif        : Moteur de croisement temporel-spatial pour l'analyse des anomalies hydrauliques.
"""

from __future__ import annotations
from pathlib import Path
from typing import Dict, List, Optional, Any
from collections import defaultdict
import numpy as np

from core.crossing_utils import (
    load_pressure_velocity_index,
    _build_node_velocity_ts,
    load_pressure_time_series,
    load_pressure_drop_profiles,
    _identify_critical_spatial_segments,
    _interpret_hydraulic_pattern,
    _build_crossing_summary,
    _group_hours_into_ranges,
    _build_pressure_instruction,
    _build_energy_instruction,
    _build_maintenance_instruction,
    _build_summary,
    identify_critical_hours_from_index
)

DEFAULT_PRESSURE_MIN, DEFAULT_PRESSURE_MAX = 20.0, 70.0
DEFAULT_VELOCITY_MIN, DEFAULT_VELOCITY_MAX = 0.3, 2.0

def extract_time_series_from_simulation(inp_path: str, junction_ids: Optional[List[str]] = None) -> Dict[str, Any]:
    """Exécute une simulation EPANET pour extraire les séries temporelles de pression et vitesse."""
    from core.epanet_interface import charger_reseau, lancer_simulation
    from core.network_inventory import demand_junction_ids
    wn = charger_reseau(inp_path)
    try:
        if junction_ids is None:
            junction_ids = demand_junction_ids(wn) or list(wn.getNodeJunctionNameID())
        p_ids = list(wn.getLinkPumpNameID())
        res = lancer_simulation(wn)
        p_ts, v_ts = res.get("node", {}).get("pressure_ts", {}), res.get("link", {}).get("velocity_ts", {})
        return {"time_hours": res.get("time", {}).get("hours", []), "pressures": {n: p_ts.get(n, []) for n in junction_ids if n in p_ts}, "heads": {n: res.get("node", {}).get("head_ts", {}).get(n, []) for n in junction_ids if n in res.get("node", {}).get("head_ts", {})}, "velocities": _build_node_velocity_ts(wn, junction_ids, v_ts), "junction_ids": junction_ids, "has_pump": len(p_ids) > 0, "pump_ids": p_ids}
    finally: wn.unload()

def identify_critical_hours(pressure_data: Dict[str, Any], velocity_data: Optional[Dict[str, Any]] = None, pressure_min: float = DEFAULT_PRESSURE_MIN, pressure_max: float = DEFAULT_PRESSURE_MAX, velocity_min: float = DEFAULT_VELOCITY_MIN, velocity_max: float = DEFAULT_VELOCITY_MAX) -> List[Dict[str, Any]]:
    """Identifie les pas de temps où les contraintes de pression ou vitesse sont violées."""
    t_hours, press = pressure_data.get("time_hours", []), pressure_data.get("pressures", {})
    vels = velocity_data.get("velocities", {}) if velocity_data else {}
    if not t_hours or not press: return []
    crit = []
    for i, h in enumerate(t_hours):
        up, op, lv, hv = [], [], [], []
        for n, s in press.items():
            if i < len(s) and not np.isnan(s[i]):
                if s[i] < pressure_min: up.append((n, s[i], pressure_min - s[i]))
                elif s[i] > pressure_max: op.append((n, s[i], s[i] - pressure_max))
        for n, s in vels.items():
            if i < len(s) and not np.isnan(s[i]):
                if s[i] < velocity_min: lv.append((n, s[i], velocity_min - s[i]))
                elif s[i] > velocity_max: hv.append((n, s[i], s[i] - velocity_max))
        score = (len(up) + len(op)) * 2 + (len(lv) + len(hv))
        if score > 0: crit.append({"hour": h, "time_index": i, "under_pressure_nodes": up, "over_pressure_nodes": op, "low_velocity_nodes": lv, "high_velocity_nodes": hv, "pressure_severity": len(up)+len(op), "velocity_severity": len(lv)+len(hv), "total_score": score, "has_both_issues": (len(up)+len(op))>0 and (len(lv)+len(hv))>0})
    return sorted(crit, key=lambda x: x["total_score"], reverse=True)

def cross_temporal_spatial_analysis(pressure_data, velocity_data, profiles, pressure_min=DEFAULT_PRESSURE_MIN, pressure_max=DEFAULT_PRESSURE_MAX, velocity_min=DEFAULT_VELOCITY_MIN, velocity_max=DEFAULT_VELOCITY_MAX, delta_p_threshold=5.0) -> Dict[str, Any]:
    """Analyse croisée des profils spatiaux et des séries temporelles pour localiser les gôulots d'étranglement."""
    crit_h = identify_critical_hours(pressure_data, velocity_data, pressure_min, pressure_max, velocity_min, velocity_max)
    crit_s = _identify_critical_spatial_segments(profiles, delta_p_threshold)
    results = []
    for s in crit_s:
        best_h = next((h for h in crit_h if abs(s["hour"] - h["hour"]) <= 1.0), None)
        s_nodes = set(n["node"] for n in s["nodes"])
        if best_h:
            h_hour = best_h["hour"]
            u_nodes, o_nodes = set(n[0] for n in best_h["under_pressure_nodes"]), set(n[0] for n in best_h["over_pressure_nodes"])
            aff = s_nodes & (u_nodes | o_nodes); u_aff, o_aff = aff & u_nodes, aff & o_nodes
            n_type = "under_pressure" if u_aff else ("over_pressure" if o_aff else "pressure_anomaly")
        else:
            h_hour, aff, u_aff, o_aff, n_type = s["hour"], s_nodes, set(), set(), "pressure_anomaly"
        diag = _interpret_hydraulic_pattern(n_type, s["max_drop"], delta_p_threshold)
        results.append({"hour": h_hour, "segment_id": s["segment_id"], "segment_delta_p": s["max_drop"], "affected_nodes_count": len(aff) if aff else len(s_nodes), "representative_node": s["source"], "node_type": n_type, "under_pressure_nodes": list(u_aff), "over_pressure_nodes": list(o_aff), "diagnosis": diag, "action_priority": diag["priority"], "recommended_action": diag["action"], "pressure_at_node": s["nodes"][-1]["pressure"] if s["nodes"] else 0.0})
    
    for ch in crit_h:
        if not any(r["hour"] == ch["hour"] for r in results):
            diag = _interpret_hydraulic_pattern("under_pressure" if ch["under_pressure_nodes"] else "over_pressure", 0.0, delta_p_threshold)
            results.append({"hour": ch["hour"], "segment_id": "GLOBAL", "segment_delta_p": 0.0, "affected_nodes_count": len(ch["under_pressure_nodes"])+len(ch["over_pressure_nodes"]), "representative_node": (ch["under_pressure_nodes"] or ch["over_pressure_nodes"] or [("N/A",)])[0][0], "node_type": "under_pressure" if ch["under_pressure_nodes"] else "over_pressure", "under_pressure_nodes": [n[0] for n in ch["under_pressure_nodes"][:10]], "over_pressure_nodes": [n[0] for n in ch["over_pressure_nodes"][:10]], "diagnosis": diag, "action_priority": "MEDIUM", "recommended_action": "Arbitrage consigne pompe", "pressure_at_node": 0.0})
    
    results.sort(key=lambda x: (x["action_priority"] == "HIGH", x["action_priority"] == "MEDIUM", abs(x["segment_delta_p"])), reverse=True)
    return {"critical_hours": len(crit_h), "critical_segments": len(crit_s), "crossing_results": results, "summary": _build_crossing_summary(results)}

def cross_pressure_profiles_with_critical_hours(profiles, critical_hours, max_drop_threshold=5.0) -> Dict[str, Any]:
    """Identifie les branches critiques par croisement direct avec les heures à problèmes."""
    p_by_s = defaultdict(lambda: defaultdict(list))
    for p in profiles: p_by_s[p["source"]][p["hour"]].append(p)
    crit_b = []
    for s, h_d in p_by_s.items():
        for h, nds in h_d.items():
            m_d = max((n["pressure_drop_m"] for n in nds), default=0.0)
            if m_d >= max_drop_threshold: crit_b.append({"source": s, "target": nds[-1]["target"] if nds else "", "hour": h, "max_drop": m_d, "nodes": nds})
    res = []
    for ch in critical_hours:
        for b in [b for b in crit_b if abs(b["hour"] - ch["hour"]) < 0.1]:
            overlap = set(n[0] for n in ch["under_pressure_nodes"]) & set(n["node"] for n in b["nodes"])
            res.append({"hour": ch["hour"], "branch_source": b["source"], "branch_target": b["target"], "pressure_drop": b["max_drop"], "under_pressure_at_hour": len(ch["under_pressure_nodes"]), "over_pressure_at_hour": len(ch["over_pressure_nodes"]), "velocity_issues_at_hour": ch["velocity_severity"], "overlapping_nodes": list(overlap), "is_critical_crossing": len(overlap) > 0})
    res.sort(key=lambda x: (x["is_critical_crossing"], x["pressure_drop"]), reverse=True)
    return {"critical_branches": crit_b, "crossing_results": res, "total_critical_hours": len(critical_hours), "total_critical_branches": len(crit_b)}

def generate_operating_instructions(crossing_data, critical_hours, has_pump=True, pump_mode="speed") -> Dict[str, Any]:
    """Synthèse des consignes opérationnelles pour les agents techniques."""
    insts = []
    for r in _group_hours_into_ranges(critical_hours):
        start, end = r["range"]; h_list = r["hours"]
        u, o, lv, hv = [], [], [], []
        for h in h_list: u.extend(h["under_pressure_nodes"]); o.extend(h["over_pressure_nodes"]); lv.extend(h["low_velocity_nodes"]); hv.extend(h["high_velocity_nodes"])
        u_s, o_s = sorted(set((n[0], n[1]) for n in u), key=lambda x: x[1]), sorted(set((n[0], n[1]) for n in o), key=lambda x: x[1], reverse=True)
        insts.append({"time_range": f"H{start:.0f}-H{end:.0f}", "start_hour": start, "end_hour": end, "severity": r["max_severity"], "pressure_instruction": _build_pressure_instruction(u_s, o_s, has_pump, pump_mode), "energy_instruction": _build_energy_instruction(lv, hv, has_pump, pump_mode), "maintenance_instruction": _build_maintenance_instruction(u_s, o_s, lv, hv), "priority_nodes": {"under_pressure": [n[0] for n in u_s[:3]], "over_pressure": [n[0] for n in o_s[:3]]}})
    insts.sort(key=lambda x: x["severity"], reverse=True)
    return {"instructions": insts, "summary": _build_summary(insts, crossing_data)}

def run_critical_crossing_analysis(project_dir: str, pressure_csv: str = None, velocity_csv: str = None, profiles_csv: str = None, pressure_min=DEFAULT_PRESSURE_MIN, pressure_max=DEFAULT_PRESSURE_MAX, velocity_min=DEFAULT_VELOCITY_MIN, velocity_max=DEFAULT_VELOCITY_MAX, has_pump=True, pump_mode="speed", run_simulation=True, delta_p_threshold=3.0) -> Dict[str, Any]:
    """Lance l'orchestration complète de l'analyse de croisement pour le projet donné."""
    p_path = Path(project_dir); c_dir = p_path / "outputs" / "courbes" / "pression_vitesse"
    p_csv = pressure_csv or str(c_dir/"pressure_time_series.csv") if (c_dir/"pressure_time_series.csv").exists() else (str(c_dir/"comparatif_pressions_jonctions.csv") if (c_dir/"comparatif_pressions_jonctions.csv").exists() else None)
    v_csv = velocity_csv or str(c_dir/"velocity_time_series.csv") if (c_dir/"velocity_time_series.csv").exists() else (str(c_dir/"comparatif_vitesses_troncons.csv") if (c_dir/"comparatif_vitesses_troncons.csv").exists() else None)
    prof_csv = profiles_csv or (str(c_dir/"profils_chute_pression_ensemble.csv") if (c_dir/"profils_chute_pression_ensemble.csv").exists() else None)
    
    press_d, vel_d, profs, sim_run = {}, None, [], False
    if p_csv and Path(p_csv).exists(): press_d = load_pressure_time_series(p_csv)
    if v_csv and Path(v_csv).exists(): vel_d = {"velocities": load_pressure_time_series(v_csv).get("pressures", {})}
    if prof_csv and Path(prof_csv).exists(): profs = load_pressure_drop_profiles(prof_csv, vel_d)
    
    if not press_d and run_simulation:
        inp = list((p_path/"data").glob("*.inp"))
        if inp:
            ts = extract_time_series_from_simulation(str(inp[0]))
            press_d, vel_d, sim_run, has_pump = {"time_hours": ts["time_hours"], "pressures": ts["pressures"]}, {"time_hours": ts["time_hours"], "velocities": ts["velocities"]}, True, ts.get("has_pump", has_pump)
    
    idx_p = c_dir / "index_pression_vitesse.csv"
    idx_d = load_pressure_velocity_index(str(idx_p)) if idx_p.exists() else None
    crit_h = identify_critical_hours(press_d, vel_d, pressure_min, pressure_max, velocity_min, velocity_max)
    if idx_d and not crit_h: crit_h = identify_critical_hours_from_index(idx_d, pressure_min, pressure_max, velocity_min, velocity_max)
    
    ts_cross = cross_temporal_spatial_analysis(press_d, vel_d, profs, pressure_min, pressure_max, velocity_min, velocity_max, delta_p_threshold)
    cross_d = cross_pressure_profiles_with_critical_hours(profs, crit_h)
    return {"project": project_dir, "pressure_data": press_d, "velocity_data": vel_d, "pressure_data_loaded": bool(press_d), "velocity_data_loaded": vel_d is not None, "profiles_loaded": len(profs), "simulation_run": sim_run, "critical_hours": crit_h, "crossing_data": cross_d, "temporal_spatial_crossing": ts_cross, "operating_instructions": generate_operating_instructions(cross_d, crit_h, has_pump, pump_mode)}
