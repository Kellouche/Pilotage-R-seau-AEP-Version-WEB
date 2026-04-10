"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 07/04/2026
Date de modification : 10/04/2026
Descriptif        : Orchestrateur d'exportation des données de simulation vers le format CSV.
"""

from __future__ import annotations
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from collections import deque

from core.csv_utils import (
    _safe_float,
    _ensure_data_csv_dir,
    export_pressure_time_series,
    export_velocity_time_series,
    export_pressure_drop_profile,
    export_pressure_velocity_scatter,
    export_pressure_by_node,
    export_velocity_by_link,
    export_crossing_results
)

def export_all_curves_from_simulation(
    project_path: str | Path,
    sim_snapshot: Dict[str, Any],
    scenario: str = "",
    pressure_min: float = 20.0,
    pressure_max: float = 70.0,
    velocity_min: float = 0.3,
    velocity_max: float = 2.0,
    crossing_results: Optional[List[Dict[str, Any]]] = None,
    extra_profiles: Optional[List[Dict[str, Any]]] = None
) -> Dict[str, str]:
    """Exporte l'ensemble des données brutes des courbes générées lors d'une simulation."""
    gen: Dict[str, str] = {}
    p_ts, v_ts = dict(sim_snapshot.get("node_pressure_ts", {}) or {}), dict(sim_snapshot.get("link_velocity_ts", {}) or {})
    t_h = [float(v) for v in list(sim_snapshot.get("time_hours", []) or [])]
    
    if p_ts and t_h:
        try: gen["pression_temporelle"] = export_pressure_time_series(project_path, p_ts, t_h, scenario, pressure_min, pressure_max)
        except Exception as e: gen["pression_temporelle_error"] = str(e)
    if v_ts and t_h:
        try: gen["vitesse_temporelle"] = export_velocity_time_series(project_path, v_ts, t_h, scenario, velocity_min, velocity_max)
        except Exception as e: gen["vitesse_temporelle_error"] = str(e)
    
    p_stats, v_stats = dict(sim_snapshot.get("node_pressure_stats", {}) or {}), dict(sim_snapshot.get("node_velocity_stats", {}) or {})
    if p_stats and v_stats:
        common = sorted(set(p_stats.keys()) & set(v_stats.keys()))
        if common:
            press, vels, dists = [_safe_float(p_stats[n].get("avg", 0.0)) for n in common], [_safe_float(v_stats[n].get("avg", 0.0)) for n in common], None
            if crossing_results: dists = _calculate_distances_from_reservoirs(project_path, common)
            try: gen["desequilibre_pression_vitesse"] = export_pressure_velocity_scatter(project_path, common, press, vels, dists, scenario, pressure_min, pressure_max, velocity_min, velocity_max)
            except Exception as e: gen["desequilibre_pression_vitesse_error"] = str(e)

    if p_stats:
        res_ids = _get_reservoir_ids(project_path)
        filtered = sorted([n for n in p_stats.keys() if n not in res_ids])
        press, dists = [_safe_float(p_stats[n].get("avg", 0.0)) for n in filtered], _calculate_distances_from_reservoirs(project_path, filtered)
        try: gen["comparatif_pression_jonctions"] = export_pressure_by_node(project_path, filtered, press, dists, scenario, pressure_min, pressure_max)
        except Exception as e: gen["comparatif_pression_jonctions_error"] = str(e)

    lv_stats = dict(sim_snapshot.get("link_velocity_stats", {}) or {})
    if lv_stats:
        l_ids, vels = sorted(lv_stats.keys()), [_safe_float(lv_stats[lid].get("avg", 0.0)) for lid in sorted(lv_stats.keys())]
        try: gen["comparatif_vitesse_troncons"] = export_velocity_by_link(project_path, l_ids, vels, None, scenario, velocity_min, velocity_max)
        except Exception as e: gen["comparatif_vitesse_troncons_error"] = str(e)

    if extra_profiles:
        for idx, prof in enumerate(extra_profiles):
            src, tgt, rows = str(prof.get("source", f"src{idx}")), str(prof.get("target", "")), list(prof.get("rows", []) or [])
            if rows:
                try: gen[f"profil_chute_pression_{src}"] = export_pressure_drop_profile(project_path, src, rows, scenario, tgt, pressure_min, pressure_max)
                except Exception as e: gen[f"profil_chute_pression_{src}_error"] = str(e)
    
    if crossing_results:
        try: gen["croisement_temporel_spatial"] = export_crossing_results(project_path, crossing_results, scenario)
        except Exception as e: gen["croisement_temporel_spatial_error"] = str(e)
    
    _update_index_json(project_path, scenario, gen)
    return gen

def _get_reservoir_ids(project_path) -> set:
    try:
        from core.epanet_interface import charger_reseau
        inp = list(Path(project_path).glob("data/*.inp"))
        if inp:
            wn = charger_reseau(str(inp[0]))
            try: return set(str(r) for r in wn.getNodeReservoirNameID())
            finally: wn.unload()
    except: pass
    return set()

def _calculate_distances_from_reservoirs(project_path, target_nodes) -> Optional[List[float]]:
    try:
        from core.epanet_interface import charger_reseau
        inp = list(Path(project_path).glob("data/*.inp"))
        if not inp: return None
        wn = charger_reseau(str(inp[0]))
        try:
            all_n, l_nodes = list(wn.getNodeNameID()), wn.getLinkNodesIndex()
            res_idx = [all_n.index(n) for n in list(wn.getNodeReservoirNameID()) if n in all_n]
            adj = {n: set() for n in all_n}
            for n1_i, n2_i in l_nodes:
                n1, n2 = all_n[int(n1_i)-1], all_n[int(n2_i)-1]
                adj[n1].add(n2); adj[n2].add(n1)
            dists = {}
            for node in target_nodes:
                m_d = float('inf')
                for r_i in res_idx:
                    q, vists = deque([(r_i, 0)]), set()
                    while q:
                        c_i, d = q.popleft()
                        if c_i in vists: continue
                        vists.add(c_i)
                        if all_n[c_i] == node: m_d = min(m_d, d); break
                        for nbr in adj[all_n[c_i]]: q.append((all_n.index(nbr), d+1))
                dists[node] = m_d if m_d != float('inf') else 0.0
            return [dists.get(n, 0.0) for n in target_nodes]
        finally: wn.unload()
    except: return None

def _update_index_json(project_path, scenario, generated):
    try:
        d_dir = _ensure_data_csv_dir(project_path); idx_p = d_dir / "index_data_csv.json"
        idx = json.loads(idx_p.read_text(encoding="utf-8")) if idx_p.exists() else {}
        idx[scenario or 'sim'] = {"scenario": scenario, "generated_at": datetime.now().isoformat(), "files": generated}
        idx_p.write_text(json.dumps(idx, ensure_ascii=False, indent=2), encoding="utf-8")
    except: pass
