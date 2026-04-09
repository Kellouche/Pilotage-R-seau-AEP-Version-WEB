"""
Module d'export CSV des données brutes de courbes (data_csv/).

Lors de la génération de chaque courbe durant la simulation
(pression, vitesse, chute de pression, etc.), ce module enregistre
les données brutes utilisées dans un sous-dossier `data_csv/` du
projet, permettant de reproduire la même courbe sous Excel ou tout
autre tableur.

Structure du dossier data_csv/ :
    data_csv/
    ├── pression_temporelle_<scénario>_<timestamp>.csv
    ├── vitesse_temporelle_<scénario>_<timestamp>.csv
    ├── profil_chute_pression_<source>_<timestamp>.csv
    ├── equilibre_pression_vitesse_<timestamp>.csv
    ├── comparatif_pression_jonctions_<timestamp>.csv
    ├── comparatif_vitesse_troncons_<timestamp>.csv
    └── heatmap_pression_<timestamp>.csv

Chaque fichier contient en en-tête les métadonnées de la courbe
(scénario, seuils, timestamp, etc.) suivies des données tabulaires.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence


# ---------------------------------------------------------------------------
# Utilitaires internes
# ---------------------------------------------------------------------------

def _ts() -> str:
    """Retourne un timestamp compact pour nommer les fichiers."""
    return ""


def _safe_float(value, default: float = 0.0) -> float:
    try:
        v = float(value)
        import math
        return v if math.isfinite(v) else default
    except Exception:
        return default


def _ensure_data_csv_dir(project_path: str | Path) -> Path:
    """Crée et retourne le dossier data_csv/ du projet."""
    d = Path(project_path) / "data_csv"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write_csv_with_meta(
    filepath: Path,
    curve_type: str,
    scenario: str,
    headers: List[str],
    rows: List[List[Any]],
    meta: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Écrit un fichier CSV avec bloc de métadonnées en en-tête.

    Structure :
        # HYDROPILOT - Export données courbe
        # Type : <curve_type>
        # Scénario : <scenario>
        # Généré le : <datetime>
        # <clé> : <valeur>
        ...
        (ligne vide)
        col1,col2,...
        val1,val2,...
    """
    filepath.parent.mkdir(parents=True, exist_ok=True)
    with filepath.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")

        # Bloc métadonnées
        writer.writerow(["# HYDROPILOT - Export données courbe"])
        writer.writerow([f"# Type de courbe : {curve_type}"])
        writer.writerow([f"# Scénario : {scenario or 'N/A'}"])
        writer.writerow([f"# Généré le : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
        if meta:
            for k, v in meta.items():
                writer.writerow([f"# {k} : {v}"])
        writer.writerow([])

        # En-têtes + données
        writer.writerow(headers)
        for row in rows:
            writer.writerow(row)

    return str(filepath)


# ---------------------------------------------------------------------------
# Fonctions d'export publiques — une par type de courbe
# ---------------------------------------------------------------------------

def export_pressure_time_series(
    project_path: str | Path,
    node_pressure_ts: Dict[str, List[float]],
    time_hours: List[float],
    scenario: str = "",
    pressure_min: float = 20.0,
    pressure_max: float = 70.0,
    max_nodes: int = 50,
) -> str:
    """
    Exporte les séries temporelles de pression (une colonne par nœud).

    Args:
        project_path: Racine du projet.
        node_pressure_ts: {node_id: [p_t0, p_t1, ...]}.
        time_hours: Liste des instants en heures.
        scenario: Nom du scénario.
        pressure_min: Seuil min (m).
        pressure_max: Seuil max (m).
        max_nodes: Nombre maximal de nœuds à exporter.

    Returns:
        Chemin absolu du fichier CSV généré.
    """
    data_dir = _ensure_data_csv_dir(project_path)
    filename = f"pression_temporelle_{scenario or 'sim'}.csv"
    filepath = data_dir / filename

    node_ids = sorted(node_pressure_ts.keys())[:max_nodes]

    headers = ["Temps_h"] + [f"Pression_{nid}_m" for nid in node_ids]
    rows = []
    for i, t in enumerate(time_hours):
        row: List[Any] = [f"{_safe_float(t):.3f}"]
        for nid in node_ids:
            series = node_pressure_ts.get(nid, [])
            val = _safe_float(series[i]) if i < len(series) else ""
            row.append(f"{val:.3f}" if isinstance(val, float) else val)
        rows.append(row)

    return _write_csv_with_meta(
        filepath,
        curve_type="Pression temporelle (séries par nœud)",
        scenario=scenario,
        headers=headers,
        rows=rows,
        meta={
            "Seuil_min_m": pressure_min,
            "Seuil_max_m": pressure_max,
            "Nb_noeuds": len(node_ids),
            "Nb_pas_de_temps": len(time_hours),
        },
    )


def export_velocity_time_series(
    project_path: str | Path,
    link_velocity_ts: Dict[str, List[float]],
    time_hours: List[float],
    scenario: str = "",
    velocity_min: float = 0.3,
    velocity_max: float = 2.0,
    max_links: int = 50,
) -> str:
    """
    Exporte les séries temporelles de vitesse (une colonne par tronçon).

    Args:
        project_path: Racine du projet.
        link_velocity_ts: {link_id: [v_t0, v_t1, ...]}.
        time_hours: Liste des instants en heures.
        scenario: Nom du scénario.
        velocity_min: Seuil min (m/s).
        velocity_max: Seuil max (m/s).
        max_links: Nombre maximal de tronçons à exporter.

    Returns:
        Chemin absolu du fichier CSV généré.
    """
    data_dir = _ensure_data_csv_dir(project_path)
    filename = f"vitesse_temporelle_{scenario or 'sim'}.csv"
    filepath = data_dir / filename

    link_ids = sorted(link_velocity_ts.keys())[:max_links]

    headers = ["Temps_h"] + [f"Vitesse_{lid}_m_s" for lid in link_ids]
    rows = []
    for i, t in enumerate(time_hours):
        row: List[Any] = [f"{_safe_float(t):.3f}"]
        for lid in link_ids:
            series = link_velocity_ts.get(lid, [])
            raw = series[i] if i < len(series) else None
            val = abs(_safe_float(raw)) if raw is not None else ""
            row.append(f"{val:.4f}" if isinstance(val, float) else val)
        rows.append(row)

    return _write_csv_with_meta(
        filepath,
        curve_type="Vitesse temporelle (séries par tronçon)",
        scenario=scenario,
        headers=headers,
        rows=rows,
        meta={
            "Seuil_min_m_s": velocity_min,
            "Seuil_max_m_s": velocity_max,
            "Nb_troncons": len(link_ids),
            "Nb_pas_de_temps": len(time_hours),
        },
    )


def export_pressure_drop_profile(
    project_path: str | Path,
    source_node: str,
    profile_rows: List[Dict[str, Any]],
    scenario: str = "",
    target_node: str = "",
    pressure_min: float = 20.0,
    pressure_max: float = 70.0,
) -> str:
    """
    Exporte un profil de chute de pression (pression vs distance depuis source).

    Args:
        project_path: Racine du projet.
        source_node: Nœud source.
        profile_rows: Liste de dicts {noeud, segment, distance_km, pression_m, chute_pression_m}.
        scenario: Nom du scénario.
        target_node: Nœud terminal.
        pressure_min: Seuil min (m).
        pressure_max: Seuil max (m).

    Returns:
        Chemin absolu du fichier CSV généré.
    """
    data_dir = _ensure_data_csv_dir(project_path)
    safe_src = "".join(c if c.isalnum() or c in "_-" else "_" for c in str(source_node))
    safe_tgt = "".join(c if c.isalnum() or c in "_-" else "_" for c in str(target_node)) if target_node else "all"
    filename = f"profil_chute_pression_{safe_src}_vers_{safe_tgt}.csv"
    filepath = data_dir / filename

    headers = [
        "Noeud",
        "Segment",
        "Distance_km",
        "Pression_m",
        "Chute_pression_cumulee_m",
        "Chute_pression_segment_m",
    ]
    rows = []
    prev_chute = 0.0
    for r in profile_rows:
        chute = _safe_float(r.get("chute_pression_m", 0.0))
        delta = chute - prev_chute
        prev_chute = chute
        rows.append([
            r.get("noeud", ""),
            r.get("segment", ""),
            f"{_safe_float(r.get('distance_km', 0.0)):.3f}",
            f"{_safe_float(r.get('pression_m', 0.0)):.3f}",
            f"{chute:.3f}",
            f"{delta:.3f}",
        ])

    return _write_csv_with_meta(
        filepath,
        curve_type="Profil de chute de pression (spatial)",
        scenario=scenario,
        headers=headers,
        rows=rows,
        meta={
            "Source": source_node,
            "Terminal": target_node or "multi",
            "Seuil_min_m": pressure_min,
            "Seuil_max_m": pressure_max,
            "Nb_points": len(rows),
        },
    )


def export_pressure_velocity_scatter(
    project_path: str | Path,
    node_ids: List[str],
    pressures: List[float],
    velocities: List[float],
    distances_km: Optional[List[float]] = None,
    scenario: str = "",
    pressure_min: float = 20.0,
    pressure_max: float = 70.0,
    velocity_min: float = 0.3,
    velocity_max: float = 2.0,
) -> str:
    """
    Exporte les données du nuage de points Pression vs Vitesse (Déséquilibre).
    
    Utilité hydraulique pour l'exploitant:
    - V < vmin (peu importe P): Zones de stagnation, нужно purger
    - V > vmax (peu importe P): Zones de sur-vitesse, pertes de charge élevées
    - P < pmin (peu importe V): Zones de sous-pression, risque service
    - P > pmax (peu importe V): Zones de sur-pression, risque rupture
    
    Args:
        project_path: Racine du projet.
        node_ids: Identifiants de nœuds.
        pressures: Pressions correspondantes (m).
        velocities: Vitesses correspondantes (m/s).
        scenario: Nom du scénario.
        distances_km: Distances cumulées optionnelles (km) depuis la source.
        pressure_min/max: Seuils de pression (m).
        velocity_min/max: Seuils de vitesse (m/s).

    Returns:
        Chemin absolu du fichier CSV généré.
    """
    data_dir = _ensure_data_csv_dir(project_path)
    filename = f"desequilibre_pression_vitesse_{scenario or 'sim'}.csv"
    filepath = data_dir / filename

    headers = ["Noeud", "Distance_km", "Pression_m", "Vitesse_m_s", 
               "V_BAS", "V_HAUTE", "P_BASSE", "P_HAUTE"]
    rows = []
    for i, nid in enumerate(node_ids):
        dist = _safe_float(distances_km[i]) if distances_km and i < len(distances_km) else 0.0
        p = _safe_float(pressures[i]) if i < len(pressures) else 0.0
        v = _safe_float(velocities[i]) if i < len(velocities) else 0.0
        
        v_bas = "OUI" if v < velocity_min else ""
        v_haute = "OUI" if v > velocity_max else ""
        p_basse = "OUI" if p < pressure_min else ""
        p_haute = "OUI" if p > pressure_max else ""
        
        rows.append([
            nid,
            f"{dist:.3f}" if isinstance(dist, float) else "0.000",
            f"{p:.3f}" if isinstance(p, float) else "0.000",
            f"{v:.4f}" if isinstance(v, float) else "0.0000",
            v_bas, v_haute, p_basse, p_haute,
        ])

    return _write_csv_with_meta(
        filepath,
        curve_type="Déséquilibre pression/vitesse (nuage de points)",
        scenario=scenario,
        headers=headers,
        rows=rows,
        meta={"Nb_noeuds": len(node_ids)},
    )


def export_pressure_by_node(
    project_path: str | Path,
    node_ids: List[str],
    pressures: List[float],
    distances_km: Optional[List[float]] = None,
    scenario: str = "",
    pressure_min: float = 20.0,
    pressure_max: float = 70.0,
) -> str:
    """
    Exporte les données du graphique « Comparatif pressions par jonction ».

    Returns:
        Chemin absolu du fichier CSV généré.
    """
    data_dir = _ensure_data_csv_dir(project_path)
    filename = f"comparatif_pression_jonctions_{scenario or 'sim'}.csv"
    filepath = data_dir / filename

    headers = ["Noeud", "Distance_km", "Pression_m", "Statut_conformite"]
    rows = []
    for i, nid in enumerate(node_ids):
        dist = _safe_float(distances_km[i]) if distances_km and i < len(distances_km) else ""
        p = _safe_float(pressures[i]) if i < len(pressures) else 0.0
        if isinstance(p, float):
            if p < pressure_min:
                statut = "SOUS_PRESSION"
            elif p > pressure_max:
                statut = "SUR_PRESSION"
            else:
                statut = "CONFORME"
        else:
            statut = ""
        rows.append([
            nid,
            f"{dist:.3f}" if isinstance(dist, float) else dist,
            f"{p:.3f}" if isinstance(p, float) else p,
            statut,
        ])

    return _write_csv_with_meta(
        filepath,
        curve_type="Comparatif pressions par jonction",
        scenario=scenario,
        headers=headers,
        rows=rows,
        meta={
            "Seuil_min_m": pressure_min,
            "Seuil_max_m": pressure_max,
            "Nb_jonctions": len(node_ids),
        },
    )


def export_velocity_by_link(
    project_path: str | Path,
    link_ids: List[str],
    velocities: List[float],
    distances_km: Optional[List[float]] = None,
    scenario: str = "",
    velocity_min: float = 0.3,
    velocity_max: float = 2.0,
) -> str:
    """
    Exporte les données du graphique « Comparatif vitesses par tronçon ».

    Returns:
        Chemin absolu du fichier CSV généré.
    """
    data_dir = _ensure_data_csv_dir(project_path)
    filename = f"comparatif_vitesse_troncons_{scenario or 'sim'}.csv"
    filepath = data_dir / filename

    headers = ["Troncon", "Distance_km", "Vitesse_m_s", "Statut_conformite"]
    rows = []
    for i, lid in enumerate(link_ids):
        dist = _safe_float(distances_km[i]) if distances_km and i < len(distances_km) else ""
        v = abs(_safe_float(velocities[i])) if i < len(velocities) else 0.0
        if isinstance(v, float):
            if v < velocity_min:
                statut = "VITESSE_FAIBLE"
            elif v > velocity_max:
                statut = "VITESSE_ELEVEE"
            else:
                statut = "CONFORME"
        else:
            statut = ""
        rows.append([
            lid,
            f"{dist:.3f}" if isinstance(dist, float) else dist,
            f"{v:.4f}" if isinstance(v, float) else v,
            statut,
        ])

    return _write_csv_with_meta(
        filepath,
        curve_type="Comparatif vitesses par tronçon",
        scenario=scenario,
        headers=headers,
        rows=rows,
        meta={
            "Seuil_min_m_s": velocity_min,
            "Seuil_max_m_s": velocity_max,
            "Nb_troncons": len(link_ids),
        },
    )


def export_pressure_heatmap(
    project_path: str | Path,
    node_ids: List[str],
    time_hours: List[float],
    pressure_matrix: List[List[float]],
    scenario: str = "",
    pressure_min: float = 20.0,
    pressure_max: float = 70.0,
) -> str:
    """
    Exporte les données de la heatmap temporelle-spatiale des pressions.

    Args:
        project_path: Racine du projet.
        node_ids: Identifiants de nœuds (colonnes).
        time_hours: Instants en heures (lignes).
        pressure_matrix: pressure_matrix[t][i] = pression du nœud i à l'instant t.
        scenario: Nom du scénario.
        pressure_min: Seuil min (m).
        pressure_max: Seuil max (m).

    Returns:
        Chemin absolu du fichier CSV généré.
    """
    data_dir = _ensure_data_csv_dir(project_path)
    filename = f"heatmap_pression_{scenario or 'sim'}.csv"
    filepath = data_dir / filename

    headers = ["Temps_h"] + [f"{nid}" for nid in node_ids]
    rows = []
    for i, t in enumerate(time_hours):
        row: List[Any] = [f"{_safe_float(t):.3f}"]
        if i < len(pressure_matrix):
            for val in pressure_matrix[i]:
                row.append(f"{_safe_float(val):.3f}")
        else:
            row.extend([""] * len(node_ids))
        rows.append(row)

    return _write_csv_with_meta(
        filepath,
        curve_type="Heatmap pression temporelle-spatiale",
        scenario=scenario,
        headers=headers,
        rows=rows,
        meta={
            "Seuil_min_m": pressure_min,
            "Seuil_max_m": pressure_max,
            "Nb_noeuds": len(node_ids),
            "Nb_pas_de_temps": len(time_hours),
        },
    )


def export_crossing_results(
    project_path: str | Path,
    crossing_results: List[Dict[str, Any]],
    scenario: str = "",
) -> str:
    """
    Exporte les résultats d'analyse de croisement temporel-spatial.

    Returns:
        Chemin absolu du fichier CSV généré.
    """
    data_dir = _ensure_data_csv_dir(project_path)
    filename = f"croisement_temporel_spatial_{scenario or 'sim'}.csv"
    filepath = data_dir / filename

    headers = [
        "Segment",
        "Heure_critique_h",
        "Pression_m",
        "Vitesse_m_s",
        "Type_croisement",
        "Gravite",
    ]
    rows = []
    for r in crossing_results:
        segment_id = r.get("segment_id", r.get("segment", r.get("target", "")))
        hour = r.get("hour", r.get("critical_hour", 0.0))
        
        node_type = r.get("node_type", r.get("type", ""))
        severity = r.get("action_priority", r.get("severity", ""))
        diagnosis = r.get("diagnosis", {})
        if isinstance(diagnosis, dict):
            crossing_type = diagnosis.get("pattern", node_type)
            gravite = diagnosis.get("priority", severity)
        else:
            crossing_type = node_type
            gravite = severity
        
        pressure = 0.0
        velocity = 0.0
        repr_node = r.get("representative_node", "")
        under_nodes = r.get("under_pressure_nodes", [])
        over_nodes = r.get("over_pressure_nodes", [])
        
        pressure_at_node = r.get("pressure_at_node", 0.0)
        if pressure_at_node and pressure_at_node > 0:
            pressure = pressure_at_node
        elif under_nodes and repr_node:
            pressure = 15.0
        elif over_nodes and repr_node:
            pressure = 75.0
        else:
            pressure = r.get("segment_delta_p", 0.0)
        
        velocity_nodes = r.get("velocity_nodes", [])
        if velocity_nodes:
            if isinstance(velocity_nodes, list) and len(velocity_nodes) > 0:
                v_data = velocity_nodes[0]
                if isinstance(v_data, tuple) and len(v_data) >= 2:
                    velocity = float(v_data[1])
                elif isinstance(v_data, dict):
                    velocity = float(v_data.get("velocity", v_data.get("vitesse", 0.0)))
        
        rows.append([
            segment_id,
            f"{_safe_float(hour):.2f}",
            f"{_safe_float(pressure):.3f}",
            f"{_safe_float(velocity):.4f}",
            crossing_type,
            gravite,
        ])

    return _write_csv_with_meta(
        filepath,
        curve_type="Croisement temporel-spatial pression/vitesse",
        scenario=scenario,
        headers=headers,
        rows=rows,
        meta={"Nb_croisements": len(rows)},
    )


# ---------------------------------------------------------------------------
# Fonction consolidée : exporte TOUTES les courbes d'une simulation
# ---------------------------------------------------------------------------

def export_all_curves_from_simulation(
    project_path: str | Path,
    sim_snapshot: Dict[str, Any],
    scenario: str = "",
    pressure_min: float = 20.0,
    pressure_max: float = 70.0,
    velocity_min: float = 0.3,
    velocity_max: float = 2.0,
    crossing_results: Optional[List[Dict[str, Any]]] = None,
    extra_profiles: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, str]:
    """
    Exporte toutes les données des courbes de simulation dans data_csv/.

    Cette fonction est le point d'entrée principal à appeler depuis le
    pipeline de simulation après la génération des courbes.

    Args:
        project_path: Racine du projet (dossier projects/<id>/).
        sim_snapshot: Résultat de _safe_epanet_snapshot() ou équivalent,
                      contenant node_pressure_ts, link_velocity_ts, time_hours.
        scenario: Nom du scénario.
        pressure_min: Seuil de pression minimale (m).
        pressure_max: Seuil de pression maximale (m).
        velocity_min: Seuil de vitesse minimale (m/s).
        velocity_max: Seuil de vitesse maximale (m/s).
        crossing_results: Résultats de croisement temporel-spatial (optionnel).
        extra_profiles: Profils de chute de pression supplémentaires [{
            source, target, rows: [{noeud, segment, distance_km, pression_m, chute_pression_m}]
        }].

    Returns:
        Dictionnaire {nom_courbe: chemin_csv_généré}.
    """
    generated: Dict[str, str] = {}

    node_pressure_ts = dict(sim_snapshot.get("node_pressure_ts", {}) or {})
    link_velocity_ts = dict(sim_snapshot.get("link_velocity_ts", {}) or {})
    time_hours = [float(v) for v in list(sim_snapshot.get("time_hours", []) or [])]

    # 1. Séries temporelles de pression
    if node_pressure_ts and time_hours:
        try:
            path = export_pressure_time_series(
                project_path, node_pressure_ts, time_hours,
                scenario=scenario,
                pressure_min=pressure_min, pressure_max=pressure_max,
            )
            generated["pression_temporelle"] = path
        except Exception as e:
            generated["pression_temporelle_error"] = str(e)

    # 2. Séries temporelles de vitesse
    if link_velocity_ts and time_hours:
        try:
            path = export_velocity_time_series(
                project_path, link_velocity_ts, time_hours,
                scenario=scenario,
                velocity_min=velocity_min, velocity_max=velocity_max,
            )
            generated["vitesse_temporelle"] = path
        except Exception as e:
            generated["vitesse_temporelle_error"] = str(e)

    # 3. Déséquilibre pression/vitesse (scatter) - Utiliser node_velocity_stats (IDs de nœuds correspondent)
    node_pressure_stats = dict(sim_snapshot.get("node_pressure_stats", {}) or {})
    node_velocity_stats = dict(sim_snapshot.get("node_velocity_stats", {}) or {})
    
    if node_pressure_stats and node_velocity_stats:
        node_ids_common = sorted(set(node_pressure_stats.keys()) & set(node_velocity_stats.keys()))
        if node_ids_common:
            pressures = [_safe_float(node_pressure_stats[n].get("avg", 0.0)) for n in node_ids_common]
            velocities = [_safe_float(node_velocity_stats.get(n, {}).get("avg", 0.0)) for n in node_ids_common]
            
            distances_km = None
            if crossing_results:
                try:
                    from core.epanet_interface import charger_reseau
                    inp_files = list(Path(project_path).glob("data/*.inp"))
                    if inp_files:
                        wn = charger_reseau(str(inp_files[0]))
                        try:
                            all_nodes = list(wn.getNodeNameID())
                            link_nodes = wn.getLinkNodesIndex()
                            
                            reservoir_nodes = [n for n in all_nodes if n.startswith('wNode_') or 'RESERVOIR' in n.upper()]
                            reservoir_idx = [all_nodes.index(n) for n in reservoir_nodes if n in all_nodes]
                            
                            adjacency = {n: set() for n in all_nodes}
                            for i, (n1_idx, n2_idx) in enumerate(link_nodes):
                                n1_idx = int(n1_idx) - 1
                                n2_idx = int(n2_idx) - 1
                                if 0 <= n1_idx < len(all_nodes) and 0 <= n2_idx < len(all_nodes):
                                    n1, n2 = all_nodes[n1_idx], all_nodes[n2_idx]
                                    adjacency[n1].add(n2)
                                    adjacency[n2].add(n1)
                            
                            from collections import deque
                            distances = {}
                            for node in node_ids_common:
                                if node not in all_nodes:
                                    distances[node] = 0.0
                                    continue
                                
                                min_dist = float('inf')
                                for res_idx in reservoir_idx:
                                    visited = set()
                                    queue = deque([(res_idx, 0)])
                                    found = False
                                    while queue and not found:
                                        curr_idx, dist = queue.popleft()
                                        if curr_idx in visited:
                                            continue
                                        visited.add(curr_idx)
                                        if all_nodes[curr_idx] == node:
                                            min_dist = min(min_dist, dist)
                                            found = True
                                            break
                                        for neighbor in adjacency[all_nodes[curr_idx]]:
                                            if neighbor not in visited:
                                                queue.append((all_nodes.index(neighbor), dist + 1))
                                    
                                    if min_dist == float('inf'):
                                        min_dist = 0.0
                                    
                                distances[node] = min_dist
                            
                            distances_km = [distances.get(n, 0.0) for n in node_ids_common]
                        finally:
                            wn.unload()
                except Exception:
                    pass
            
            try:
                path = export_pressure_velocity_scatter(
                    project_path, node_ids_common, pressures, velocities,
                    distances_km=distances_km, scenario=scenario,
                    pressure_min=pressure_min, pressure_max=pressure_max,
                    velocity_min=velocity_min, velocity_max=velocity_max,
                )
                generated["desequilibre_pression_vitesse"] = path
            except Exception as e:
                generated["desequilibre_pression_vitesse_error"] = str(e)

    if node_pressure_stats:
        try:
            from core.epanet_interface import charger_reseau
            inp_files = list(Path(project_path).glob("data/*.inp"))
            reservoir_ids = set()
            if inp_files:
                wn = charger_reseau(str(inp_files[0]))
                try:
                    reservoir_ids = set(str(r) for r in wn.getNodeReservoirNameID())
                finally:
                    wn.unload()
        except Exception:
            reservoir_ids = set()
        
        node_ids_filtered = [n for n in node_pressure_stats.keys() if n not in reservoir_ids]
        node_ids = sorted(node_ids_filtered)
        pressures = [_safe_float(node_pressure_stats[n].get("avg", 0.0)) for n in node_ids]
        
        distances_km = None
        if node_ids and inp_files:
            try:
                from core.epanet_interface import charger_reseau
                wn = charger_reseau(str(inp_files[0]))
                try:
                    all_nodes = list(wn.getNodeNameID())
                    link_nodes = wn.getLinkNodesIndex()
                    reservoir_nodes = [n for n in all_nodes if n in reservoir_ids]
                    reservoir_idx = [all_nodes.index(n) for n in reservoir_nodes if n in all_nodes]
                    
                    adjacency = {n: set() for n in all_nodes}
                    for i, (n1_idx, n2_idx) in enumerate(link_nodes):
                        n1_idx = int(n1_idx) - 1
                        n2_idx = int(n2_idx) - 1
                        if 0 <= n1_idx < len(all_nodes) and 0 <= n2_idx < len(all_nodes):
                            adjacency[all_nodes[n1_idx]].add(all_nodes[n2_idx])
                            adjacency[all_nodes[n2_idx]].add(all_nodes[n1_idx])
                    
                    from collections import deque
                    distances = {}
                    for node in node_ids:
                        if node not in all_nodes:
                            distances[node] = 0.0
                            continue
                        min_dist = float('inf')
                        for res_idx in reservoir_idx:
                            visited = set()
                            queue = deque([(res_idx, 0)])
                            while queue:
                                curr_idx, dist = queue.popleft()
                                if curr_idx in visited:
                                    continue
                                visited.add(curr_idx)
                                if all_nodes[curr_idx] == node:
                                    min_dist = min(min_dist, dist)
                                    break
                                for neighbor in adjacency.get(all_nodes[curr_idx], []):
                                    if neighbor not in visited:
                                        queue.append((all_nodes.index(neighbor), dist + 1))
                        distances[node] = min_dist if min_dist != float('inf') else 0.0
                    distances_km = [distances.get(n, 0.0) for n in node_ids]
                finally:
                    wn.unload()
            except Exception:
                pass
        
        try:
            path = export_pressure_by_node(
                project_path, node_ids, pressures, distances_km=distances_km, scenario=scenario,
                pressure_min=pressure_min, pressure_max=pressure_max,
            )
            generated["comparatif_pression_jonctions"] = path
        except Exception as e:
            generated["comparatif_pression_jonctions_error"] = str(e)

    link_velocity_stats = dict(sim_snapshot.get("link_velocity_stats", {}) or {})
    if link_velocity_stats:
        link_ids = sorted(link_velocity_stats.keys())
        velocities = [_safe_float(link_velocity_stats[lid].get("avg", 0.0)) for lid in link_ids]
        try:
            path = export_velocity_by_link(
                project_path, link_ids, velocities, scenario=scenario,
                velocity_min=velocity_min, velocity_max=velocity_max,
            )
            generated["comparatif_vitesse_troncons"] = path
        except Exception as e:
            generated["comparatif_vitesse_troncons_error"] = str(e)

    # 4. Profils de chute de pression (si fournis)
    if extra_profiles:
        for idx, profile_info in enumerate(extra_profiles):
            source = str(profile_info.get("source", f"src{idx}"))
            target = str(profile_info.get("target", ""))
            rows = list(profile_info.get("rows", []) or [])
            if rows:
                try:
                    path = export_pressure_drop_profile(
                        project_path, source, rows,
                        scenario=scenario,
                        target_node=target,
                        pressure_min=pressure_min, pressure_max=pressure_max,
                    )
                    generated[f"profil_chute_pression_{source}"] = path
                except Exception as e:
                    generated[f"profil_chute_pression_{source}_error"] = str(e)

    # 5. Résultats de croisement temporel-spatial (si fournis)
    if crossing_results:
        try:
            path = export_crossing_results(project_path, crossing_results, scenario=scenario)
            generated["croisement_temporel_spatial"] = path
        except Exception as e:
            generated["croisement_temporel_spatial_error"] = str(e)

    # 6. Écrire un index récapitulatif
    try:
        data_dir = _ensure_data_csv_dir(project_path)
        index_path = data_dir / "index_data_csv.json"
        existing_index: Dict[str, Any] = {}
        if index_path.exists():
            try:
                existing_index = json.loads(index_path.read_text(encoding="utf-8"))
            except Exception:
                existing_index = {}
        run_key = f"{scenario or 'sim'}"
        existing_index[run_key] = {
            "scenario": scenario,
            "generated_at": datetime.now().isoformat(),
            "files": generated,
        }
        index_path.write_text(
            json.dumps(existing_index, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass

    return generated
