"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 27/03/2026
Date de modification : 10/04/2026
Descriptif        : Analyse avancée des chemins hydrauliques pour identifier les goulots d'étranglement.
"""

from __future__ import annotations
import math
from pathlib import Path
from typing import Dict, List, Any, Optional

from core.epanet_interface import charger_reseau, lancer_simulation
from core.performance_curves import _build_topology_with_lengths, _shortest_path
from core.hydraulic_utils import (
    _extract_pipe_properties,
    _calculate_bottleneck_score,
    _identify_bottleneck_reason,
    _generate_recommendations
)

def analyze_critical_hydraulic_paths(
    inp_path: str, pressure_results: Dict[str, List[float]], critical_nodes: List[str],
    sources: List[str], time_hours: List[float], head_results: Optional[Dict[str, List[float]]] = None,
    velocity_results: Optional[Dict[str, List[float]]] = None, flow_results: Optional[Dict[str, List[float]]] = None,
    quick_mode: bool = False
) -> Dict[str, Any]:
    """Analyse les chemins critiques (source -> nœud critique) et localise les segments hydrauliques limitants."""
    wn = charger_reseau(inp_path)
    try:
        topo_adj, link_meta = _build_topology_with_lengths(wn)
        pipe_properties = _extract_pipe_properties(wn, link_meta=link_meta)
        all_nodes = [str(x) for x in wn.getNodeNameID()]
        elevations = [float(x) for x in wn.getNodeElevations()]
        elev_by_node = {all_nodes[i]: elevations[i] for i in range(min(len(all_nodes), len(elevations)))}
    finally: wn.unload()
    
    if not pressure_results or not time_hours:
        try:
            wn_sim = charger_reseau(inp_path)
            try:
                sim = lancer_simulation(wn_sim)
                pressure_results, head_results = sim.get('node', {}).get('pressure_ts', {}), sim.get('node', {}).get('head_ts', {}) or {}
                velocity_results, flow_results = sim.get('link', {}).get('velocity_ts', {}), sim.get('link', {}).get('flowrate_ts', {})
                time_hours = sim.get('time', {}).get('hours', [])
            finally: wn_sim.unload()
        except: return {}
    
    critical_paths = {}
    for node in critical_nodes:
        best_s, shortest_p = None, None
        for s in sources:
            p = _shortest_path(topo_adj, s, node)
            if p and (shortest_p is None or len(p) < len(shortest_p)): best_s, shortest_p = s, p
        if not best_s or not shortest_p or best_s == node: continue

        analysis = _analyze_path_segments(shortest_p, link_meta, pipe_properties, pressure_results, head_results, elev_by_node, time_hours, velocity_results, flow_results, quick_mode)
        critical_paths[node] = {
            'source': best_s, 'target': node, 'path_length_m': analysis['total_length_m'], 'total_head_loss_m': analysis['total_head_loss_m'],
            'segments': analysis['segments'], 'bottleneck_pipe': analysis['bottleneck_pipe'], 'bottleneck_reason': analysis['bottleneck_reason'],
            'recommended_actions': analysis['recommended_actions']
        }
    return critical_paths

def _analyze_path_segments(path, link_meta, pipe_properties, pressure_results, head_results, elev_by_node, time_hours, velocity_results, flow_results, quick_mode) -> Dict[str, Any]:
    """Parcourt les segments d'un chemin pour calculer les pertes de charge et identifier le goulot principal."""
    segments, total_l, total_hl, b_pipe, b_reason, m_score, m_hl = [], 0.0, 0.0, None, None, -1.0, -1.0
    t_node = path[-1]['node'] if path else None
    series = (head_results.get(t_node) or []) if (head_results and t_node in head_results) else (pressure_results.get(t_node) or [])
    w_idx = (len(series)-1) if quick_mode else (min(range(len(series)), key=lambda i: series[i]) if series else 0)
    
    for idx in range(1, len(path)):
        n_from, n_to, l_id = path[idx-1]['node'], path[idx]['node'], path[idx].get('link_in')
        if not l_id: continue
        props = pipe_properties.get(l_id, {})
        d_mm, length = props.get('diameter_mm', 0), props.get('length_m', 0) or float(link_meta.get(l_id, {}).get('length', 0.0) or 0.0)
        total_l += length
        h_from = (head_results[n_from][w_idx] if head_results and n_from in head_results and w_idx < len(head_results[n_from]) else (float(pressure_results.get(n_from, [0])[w_idx]) + elev_by_node.get(n_from, 0)))
        h_to = (head_results[n_to][w_idx] if head_results and n_to in head_results and w_idx < len(head_results[n_to]) else (float(pressure_results.get(n_to, [0])[w_idx]) + elev_by_node.get(n_to, 0)))
        hl = max(0, h_from - h_to); total_hl += hl
        vel, v_stat = 0.0, "normal"
        if velocity_results and l_id in velocity_results and w_idx < len(velocity_results[l_id]):
            vel = velocity_results[l_id][w_idx]
            v_stat = "excessive" if vel > 2.0 else ("stagnation" if vel < 0.3 else ("haute" if vel > 1.5 else "normal"))
        
        score = _calculate_bottleneck_score(d_mm, length, hl, props.get('roughness', 0), vel, v_stat)
        if score > m_score or (score == m_score and hl > m_hl):
            m_score, m_hl, b_pipe, b_reason = score, hl, l_id, _identify_bottleneck_reason(d_mm, length, hl, props.get('roughness', 0), vel, v_stat)
        
        segments.append({'pipe_id': l_id, 'node_from': n_from, 'node_to': n_to, 'diameter_mm': d_mm, 'length_m': length, 'roughness': props.get('roughness', 0), 'head_loss_m': hl, 'head_loss_per_km': (hl/(length/1000) if length>0 else 0), 'velocity_m_s': vel, 'velocity_status': v_stat, 'bottleneck_score': score})
    return {'total_length_m': total_l, 'total_head_loss_m': total_hl, 'segments': segments, 'bottleneck_pipe': b_pipe, 'bottleneck_reason': b_reason, 'recommended_actions': _generate_recommendations(b_pipe, b_reason, segments, pipe_properties)}
