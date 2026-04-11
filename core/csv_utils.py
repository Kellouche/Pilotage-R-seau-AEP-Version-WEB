"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 07/04/2026
Date de modification : 10/04/2026
Descriptif        : Utilitaires d'export CSV pour les courbes de simulation (pression, vitesse, profils).
"""

from __future__ import annotations
import csv
import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

def _safe_float(value, default: float = 0.0) -> float:
    """Convertit une valeur en float de manière sécurisée."""
    try:
        v = float(value)
        return v if math.isfinite(v) else default
    except Exception: return default

def _ensure_data_csv_dir(project_path: str | Path) -> Path:
    """Garantit l'existence du répertoire de stockage des données CSV."""
    d = Path(project_path) / "data_csv"
    d.mkdir(parents=True, exist_ok=True)
    return d

def _write_csv_with_meta(filepath: Path, curve_type: str, scenario: str, headers: List[str], rows: List[List[Any]], meta: Optional[Dict[str, Any]] = None) -> str:
    """Écrit un fichier CSV enrichi de métadonnées en en-tête (standard Hydropilot)."""
    filepath.parent.mkdir(parents=True, exist_ok=True)
    with filepath.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["# HYDROPILOT - Export données courbe"])
        writer.writerow([f"# Type de courbe : {curve_type}"])
        writer.writerow([f"# Scénario : {scenario or 'N/A'}"])
        writer.writerow([f"# Généré le : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
        if meta:
            for k, v in meta.items(): writer.writerow([f"# {k} : {v}"])
        writer.writerow([]); writer.writerow(headers)
        for row in rows: writer.writerow(row)
    return str(filepath)

def export_pressure_time_series(project_path, node_pressure_ts, time_hours, scenario="", pressure_min=20.0, pressure_max=70.0, max_nodes=50) -> str:
    """Exporte les séries temporelles de pression par nœud."""
    path = _ensure_data_csv_dir(project_path) / f"pression_temporelle_{scenario or 'sim'}.csv"
    node_ids = sorted(node_pressure_ts.keys())[:max_nodes]
    headers = ["Temps_h"] + [f"Pression_{nid}_m" for nid in node_ids]
    rows = []
    for i, t in enumerate(time_hours):
        row = [f"{_safe_float(t):.3f}"]
        for nid in node_ids:
            s = node_pressure_ts.get(nid, [])
            v = _safe_float(s[i]) if i < len(s) else ""
            row.append(f"{v:.3f}" if isinstance(v, float) else v)
        rows.append(row)
    return _write_csv_with_meta(path, "Pression temporelle (séries par nœud)", scenario, headers, rows, {"Seuil_min_m": pressure_min, "Seuil_max_m": pressure_max, "Nb_noeuds": len(node_ids), "Nb_pas_de_temps": len(time_hours)})

def export_velocity_time_series(project_path, link_velocity_ts, time_hours, scenario="", velocity_min=0.3, velocity_max=2.0, max_links=50) -> str:
    """Exporte les séries temporelles de vitesse par tronçon."""
    path = _ensure_data_csv_dir(project_path) / f"vitesse_temporelle_{scenario or 'sim'}.csv"
    link_ids = sorted(link_velocity_ts.keys())[:max_links]
    headers = ["Temps_h"] + [f"Vitesse_{lid}_m_s" for lid in link_ids]
    rows = []
    for i, t in enumerate(time_hours):
        row = [f"{_safe_float(t):.3f}"]
        for lid in link_ids:
            s = link_velocity_ts.get(lid, [])
            raw = s[i] if i < len(s) else None
            v = abs(_safe_float(raw)) if raw is not None else ""
            row.append(f"{v:.4f}" if isinstance(v, float) else v)
        rows.append(row)
    return _write_csv_with_meta(path, "Vitesse temporelle (séries par tronçon)", scenario, headers, rows, {"Seuil_min_m_s": velocity_min, "Seuil_max_m_s": velocity_max, "Nb_troncons": len(link_ids), "Nb_pas_de_temps": len(time_hours)})

def export_pressure_drop_profile(project_path, source_node, profile_rows, scenario="", target_node="", pressure_min=20.0, pressure_max=70.0) -> str:
    """Exporte un profil spatial de chute de pression cumulée."""
    data_dir = _ensure_data_csv_dir(project_path)
    safe_src, safe_tgt = "".join(c if c.isalnum() or c in "_-" else "_" for c in str(source_node)), "".join(c if c.isalnum() or c in "_-" else "_" for c in str(target_node)) if target_node else "all"
    path = data_dir / f"profil_chute_pression_{safe_src}_vers_{safe_tgt}.csv"
    headers = ["Noeud", "Segment", "Distance_km", "Pression_m", "Chute_pression_cumulee_m", "Chute_pression_segment_m"]
    rows, prev_c = [], 0.0
    for r in profile_rows:
        c = _safe_float(r.get("chute_pression_m", 0.0))
        rows.append([r.get("noeud", ""), r.get("segment", ""), f"{_safe_float(r.get('distance_km', 0.0)):.3f}", f"{_safe_float(r.get('pression_m', 0.0)):.3f}", f"{c:.3f}", f"{c-prev_c:.3f}"]); prev_c = c
    return _write_csv_with_meta(path, "Profil de chute de pression (spatial)", scenario, headers, rows, {"Source": source_node, "Terminal": target_node or "multi", "Seuil_min_m": pressure_min, "Seuil_max_m": pressure_max, "Nb_points": len(rows)})

def export_pressure_velocity_scatter(project_path, node_ids, pressures, velocities, distances_km=None, scenario="", pressure_min=20.0, pressure_max=70.0, velocity_min=0.3, velocity_max=2.0) -> str:
    """Exporte les données pour l'analyse du déséquilibre pression/vitesse (nuage de points)."""
    path = _ensure_data_csv_dir(project_path) / f"desequilibre_pression_vitesse_{scenario or 'sim'}.csv"
    headers = ["Noeud", "Distance_km", "Pression_m", "Vitesse_m_s", "V_BAS", "V_HAUTE", "P_BASSE", "P_HAUTE"]
    rows = []
    for i, nid in enumerate(node_ids):
        d, p, v = _safe_float(distances_km[i]) if distances_km and i < len(distances_km) else 0.0, _safe_float(pressures[i]) if i < len(pressures) else 0.0, _safe_float(velocities[i]) if i < len(velocities) else 0.0
        rows.append([nid, f"{d:.3f}", f"{p:.3f}", f"{v:.4f}", ("OUI" if v < velocity_min else ""), ("OUI" if v > velocity_max else ""), ("OUI" if p < pressure_min else ""), ("OUI" if p > pressure_max else "")])
    return _write_csv_with_meta(path, "Déséquilibre pression/vitesse (nuage de points)", scenario, headers, rows, {"Nb_noeuds": len(node_ids)})

def export_pressure_by_node(project_path, node_ids, pressures, distances_km=None, scenario="", pressure_min=20.0, pressure_max=70.0) -> str:
    """Exporte le comparatif des pressions moyennes par jonction."""
    path = _ensure_data_csv_dir(project_path) / f"comparatif_pression_jonctions_{scenario or 'sim'}.csv"
    headers = ["Noeud", "Distance_km", "Pression_m", "Statut_conformite"]
    rows = []
    for i, nid in enumerate(node_ids):
        d, p = _safe_float(distances_km[i]) if distances_km and i < len(distances_km) else "", _safe_float(pressures[i]) if i < len(pressures) else 0.0
        stat = ("SOUS_PRESSION" if p < pressure_min else ("SUR_PRESSION" if p > pressure_max else "CONFORME")) if isinstance(p, float) else ""
        rows.append([nid, f"{d:.3f}" if isinstance(d, float) else d, f"{p:.3f}" if isinstance(p, float) else p, stat])
    return _write_csv_with_meta(path, "Comparatif pressions par jonction", scenario, headers, rows, {"Seuil_min_m": pressure_min, "Seuil_max_m": pressure_max, "Nb_jonctions": len(node_ids)})

def export_velocity_by_link(project_path, link_ids, velocities, distances_km=None, scenario="", velocity_min=0.3, velocity_max=2.0) -> str:
    """Exporte le comparatif des vitesses moyennes par tronçon."""
    path = _ensure_data_csv_dir(project_path) / f"comparatif_vitesse_troncons_{scenario or 'sim'}.csv"
    headers = ["Troncon", "Distance_km", "Vitesse_m_s", "Statut_conformite"]
    rows = []
    for i, lid in enumerate(link_ids):
        d, v = _safe_float(distances_km[i]) if distances_km and i < len(distances_km) else "", abs(_safe_float(velocities[i])) if i < len(velocities) else 0.0
        stat = ("VITESSE_FAIBLE" if v < velocity_min else ("VITESSE_ELEVEE" if v > velocity_max else "CONFORME")) if isinstance(v, float) else ""
        rows.append([lid, f"{d:.3f}" if isinstance(d, float) else d, f"{v:.4f}" if isinstance(v, float) else v, stat])
    return _write_csv_with_meta(path, "Comparatif vitesses par tronçon", scenario, headers, rows, {"Seuil_min_m_s": velocity_min, "Seuil_max_m_s": velocity_max, "Nb_troncons": len(link_ids)})

def export_pressure_heatmap(project_path, node_ids, time_hours, pressure_matrix, scenario="", pressure_min=20.0, pressure_max=70.0) -> str:
    """Exporte les données pour la heatmap de pression temporelle-spatiale."""
    path = _ensure_data_csv_dir(project_path) / f"heatmap_pression_{scenario or 'sim'}.csv"
    headers = ["Temps_h"] + [f"{nid}" for nid in node_ids]
    rows = []
    for i, t in enumerate(time_hours):
        r = [f"{_safe_float(t):.3f}"]
        if i < len(pressure_matrix): r.extend([f"{_safe_float(val):.3f}" for val in pressure_matrix[i]])
        else: r.extend([""] * len(node_ids))
        rows.append(r)
    return _write_csv_with_meta(path, "Heatmap pression temporelle-spatiale", scenario, headers, rows, {"Seuil_min_m": pressure_min, "Seuil_max_m": pressure_max, "Nb_noeuds": len(node_ids), "Nb_pas_de_temps": len(time_hours)})

def export_crossing_results(project_path, crossing_results, scenario="") -> str:
    """Exporte les résultats de l'analyse croisée temporelle-spatiale."""
    path = _ensure_data_csv_dir(project_path) / f"croisement_temporel_spatial_{scenario or 'sim'}.csv"
    headers = ["Segment", "Heure_critique_h", "Pression_m", "Vitesse_m_s", "Type_croisement", "Gravite"]
    rows = []
    for r in crossing_results:
        hour = _safe_float(r.get("hour", 0.0))
        segment_id = r.get("segment_id", "")
        
        pressure_val = _safe_float(r.get("segment_delta_p", r.get("pressure_at_node", 0.0)))
        
        velocity_val = _safe_float(r.get("avg_velocity", r.get("velocity", 0.0)))
        if velocity_val == 0.0:
            v_nodes = r.get("velocity_nodes", [])
            if v_nodes and isinstance(v_nodes, list):
                v_data = v_nodes[0]
                if isinstance(v_data, tuple): 
                    velocity_val = float(v_data[1]) if len(v_data) > 1 else 0.0
                elif isinstance(v_data, dict): 
                    velocity_val = float(v_data.get("velocity", 0.0))
        
        node_type = r.get("node_type", "")
        priority = r.get("action_priority", r.get("priority", ""))
        
        if not node_type:
            node_type = "SOUS_PRESSION" if pressure_val > 20 else "CONFORME"
        
        if not priority:
            if pressure_val > 25:
                priority = "CRITIQUE"
            elif pressure_val > 15:
                priority = "MOYENNE"
            else:
                priority = "FAIBLE"
        
        rows.append([
            segment_id, 
            f"{hour:.2f}", 
            f"{pressure_val:.3f}" if pressure_val > 0 else "0.000", 
            f"{velocity_val:.4f}" if velocity_val > 0 else "0.0000", 
            node_type, 
            priority
        ])
    return _write_csv_with_meta(path, "Croisement temporel-spatial pression/vitesse", scenario, headers, rows, {"Nb_croisements": len(rows)})
