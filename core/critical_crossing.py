"""
Module de croisement des données temporelles et des profils de chute.

Ce module identifie les heures critiques où les problèmes de pression et vitesse
coincident, croise avec les profils de chute de pression, et génère des consignes
d'exploitation pour les agents Pression et Énergie.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
from collections import defaultdict
import csv

import numpy as np

from core.branding import PROGRAM_NAME, AUTHOR_NAME

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False


# Seuils par défaut
DEFAULT_PRESSURE_MIN = 20.0
DEFAULT_PRESSURE_MAX = 70.0
DEFAULT_VELOCITY_MIN = 0.3
DEFAULT_VELOCITY_MAX = 2.0


def load_pressure_velocity_index(csv_path: str) -> Dict[str, Any]:
    """
    Charge l'index pression/vitesse avec les statistiques par nœud.
    
    Args:
        csv_path: Chemin vers le fichier CSV index_pression_vitesse.csv
    
    Returns:
        Dictionnaire avec les données par nœud
    """
    data = {"nodes": [], "metadata": {}}
    
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Ignorer les lignes de commentaires
            if row.get("noeud", "").startswith("#"):
                continue
            
            node_data = {
                "node": row.get("noeud", ""),
                "pipe_ref": row.get("conduite_ref", ""),
                "total_steps": int(row.get("pas_total", 0) or 0),
                "valid_steps": int(row.get("pas_valides", 0) or 0),
                "pressure_min": float(row.get("pression_min_m", 0) or 0),
                "pressure_mean": float(row.get("pression_moy_m", 0) or 0),
                "pressure_max": float(row.get("pression_max_m", 0) or 0),
                "velocity_min": float(row.get("vitesse_min_m_s", 0) or 0),
                "velocity_mean": float(row.get("vitesse_moy_m_s", 0) or 0),
                "velocity_max": float(row.get("vitesse_max_m_s", 0) or 0),
                "velocity_non_conform_pct": float(row.get("vitesse_non_conforme_pct", 0) or 0),
                "pressure_under_pct": float(row.get("pression_sous_pct", 0) or 0),
                "pressure_over_pct": float(row.get("pression_sur_pct", 0) or 0),
                "pressure_non_conform_pct": float(row.get("pression_non_conforme_pct", 0) or 0),
            }
            data["nodes"].append(node_data)
    
    return data


def extract_time_series_from_simulation(
    inp_path: str,
    junction_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Extrait les séries temporelles de pression et vitesse depuis une simulation EPANET.
    
    Args:
        inp_path: Chemin vers le fichier .inp
        junction_ids: Liste des jonctions à analyser (optionnel, toutes si None)
    
    Returns:
        Dictionnaire avec time_hours, pressures et velocities par nœud
    """
    from core.epanet_interface import charger_reseau, lancer_simulation
    from core.network_inventory import demand_junction_ids
    
    wn = charger_reseau(inp_path)
    
    try:
        # Identifier les jonctions
        if junction_ids is None:
            junction_ids = demand_junction_ids(wn)
            if not junction_ids:
                junction_ids = list(wn.getNodeJunctionNameID())
        
        # Détecter les pompes
        pump_ids = list(wn.getLinkPumpNameID())
        has_pump = len(pump_ids) > 0
        
        # Lancer la simulation
        results = lancer_simulation(wn)
        
        time_hours = results.get("time", {}).get("hours", [])
        pressure_ts = results.get("node", {}).get("pressure_ts", {})
        head_ts = results.get("node", {}).get("head_ts", {})
        velocity_ts = results.get("link", {}).get("velocity_ts", {})
        
        # Construire les données de vitesse par nœud
        # (associer chaque nœud à la conduite connectée)
        node_velocity_ts = _build_node_velocity_ts(wn, junction_ids, velocity_ts)
        
        return {
            "time_hours": time_hours,
            "pressures": {n: pressure_ts.get(n, []) for n in junction_ids if n in pressure_ts},
            "heads": {n: head_ts.get(n, []) for n in junction_ids if n in head_ts},
            "velocities": node_velocity_ts,
            "junction_ids": junction_ids,
            "has_pump": has_pump,
            "pump_ids": pump_ids,
        }
    
    finally:
        wn.unload()


def _build_node_velocity_ts(wn, junction_ids, velocity_ts) -> Dict[str, List[float]]:
    """Associe les vitesses des conduites aux nœuds connectés."""
    import math
    
    node_ids = list(wn.getNodeNameID())
    link_ids = list(wn.getLinkNameID())
    link_nodes_idx = wn.getLinkNodesIndex()
    pipe_ids = set(wn.getLinkPipeNameID())
    
    # Construire l'adjacence nœud -> conduites
    adjacency = {node: [] for node in junction_ids}
    for i, link_id in enumerate(link_ids):
        from_idx = int(link_nodes_idx[i][0]) - 1
        to_idx = int(link_nodes_idx[i][1]) - 1
        if from_idx < 0 or to_idx < 0 or from_idx >= len(node_ids) or to_idx >= len(node_ids):
            continue
        n1 = node_ids[from_idx]
        n2 = node_ids[to_idx]
        if n1 in adjacency:
            adjacency[n1].append(link_id)
        if n2 in adjacency:
            adjacency[n2].append(link_id)
    
    # Pour chaque nœud, prendre la vitesse de la conduite la plus représentative
    out = {}
    for node in junction_ids:
        links = adjacency.get(node, [])
        pipe_links = [lid for lid in links if lid in pipe_ids]
        candidates = pipe_links if pipe_links else links
        
        best_link = None
        best_mean = -1.0
        for lid in candidates:
            series = velocity_ts.get(lid, [])
            vals = [abs(float(v)) for v in series if float(v) == float(v) and math.isfinite(float(v))]
            if not vals:
                continue
            mean_v = sum(vals) / len(vals)
            if mean_v > best_mean:
                best_mean = mean_v
                best_link = lid
        
        if best_link is None:
            out[node] = []
        else:
            out[node] = [
                abs(float(v)) if float(v) == float(v) and math.isfinite(float(v)) else float("nan")
                for v in velocity_ts.get(best_link, [])
            ]
    
    return out


def load_pressure_time_series(csv_path: str) -> Dict[str, Any]:
    """
    Charge les données de série temporelle de pression depuis un CSV.
    
    Args:
        csv_path: Chemin vers le fichier CSV (format: Time_h, J1, J2, ...)
    
    Returns:
        Dictionnaire avec time_hours et pressures par jonction
    """
    data = {"time_hours": [], "pressures": {}}
    
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        junctions = [col for col in reader.fieldnames if col != "Time_h"]
        
        for junction in junctions:
            data["pressures"][junction] = []
        
        for row in reader:
            data["time_hours"].append(float(row["Time_h"]))
            for junction in junctions:
                val = row.get(junction, "")
                data["pressures"][junction].append(float(val) if val else float("nan"))
    
    return data


def load_pressure_drop_profiles(
    csv_path: str,
    velocity_data: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Charge les profils de chute de pression depuis un CSV.
    
    Args:
        csv_path: Chemin vers le fichier CSV (format: scenario,source,cible,heure_h,...)
        velocity_data: Données de vitesse optionnelles pour enrichir les profils
    
    Returns:
        Liste des profils avec métadonnées
    """
    profiles = []
    velocities = velocity_data.get("velocities", {}) if velocity_data else {}
    
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            node_id = row.get("noeud", "")
            segment_id = row.get("segment", "")
            
            profile = {
                "scenario": row.get("scenario", ""),
                "source": row.get("source", ""),
                "target": row.get("cible", ""),
                "hour": float(row.get("heure_h", 0)),
                "node": node_id,
                "segment": segment_id,
                "distance_km": float(row.get("distance_km", 0)),
                "pressure_m": float(row.get("pression_m", 0)),
                "pressure_drop_m": float(row.get("chute_pression_m", 0)),
                "velocity_m_s": 0.0,
            }
            
            if velocities:
                found_velocity = False
                
                if node_id in velocities:
                    node_vel = velocities[node_id]
                    if isinstance(node_vel, list) and node_vel:
                        profile["velocity_m_s"] = sum(abs(v) for v in node_vel) / len(node_vel)
                        found_velocity = True
                
                if not found_velocity and node_id.startswith('BD'):
                    for vel_key in velocities.keys():
                        if str(vel_key) == node_id:
                            node_vel = velocities[vel_key]
                            if isinstance(node_vel, list) and node_vel:
                                profile["velocity_m_s"] = sum(abs(v) for v in node_vel) / len(node_vel)
                            break
            
            profiles.append(profile)
    
    return profiles


def identify_critical_hours(
    pressure_data: Dict[str, Any],
    velocity_data: Optional[Dict[str, Any]] = None,
    pressure_min: float = DEFAULT_PRESSURE_MIN,
    pressure_max: float = DEFAULT_PRESSURE_MAX,
    velocity_min: float = DEFAULT_VELOCITY_MIN,
    velocity_max: float = DEFAULT_VELOCITY_MAX,
    severity_threshold: float = 0.1,
) -> List[Dict[str, Any]]:
    """
    Identifie les heures critiques où les problèmes sont les plus sévères.
    
    Args:
        pressure_data: Données de pression temporelle
        velocity_data: Données de vitesse temporelle (optionnel)
        pressure_min/max: Seuils de pression
        velocity_min/max: Seuils de vitesse
        severity_threshold: Seuil minimal pour considérer une heure comme critique
    
    Returns:
        Liste des heures critiques triées par sévérité décroissante
    """
    time_hours = pressure_data.get("time_hours", [])
    pressures = pressure_data.get("pressures", {})
    velocities = velocity_data.get("velocities", {}) if velocity_data else {}
    
    if not time_hours or not pressures:
        return []
    
    critical_hours = []
    
    for i, hour in enumerate(time_hours):
        # Analyser les pressions à cet instant
        under_pressure = []
        over_pressure = []
        
        for node, series in pressures.items():
            if i < len(series):
                p = series[i]
                if not np.isnan(p):
                    if p < pressure_min:
                        under_pressure.append((node, p, pressure_min - p))
                    elif p > pressure_max:
                        over_pressure.append((node, p, p - pressure_max))
        
        # Analyser les vitesses à cet instant
        low_velocity = []
        high_velocity = []
        
        for node, series in velocities.items():
            if i < len(series):
                v = series[i]
                if not np.isnan(v):
                    if v < velocity_min:
                        low_velocity.append((node, v, velocity_min - v))
                    elif v > velocity_max:
                        high_velocity.append((node, v, v - velocity_max))
        
        # Calculer la sévérité globale
        pressure_severity = len(under_pressure) + len(over_pressure)
        velocity_severity = len(low_velocity) + len(high_velocity)
        
        # Score pondéré (pression plus critique que vitesse)
        total_score = pressure_severity * 2 + velocity_severity
        
        if total_score > 0:
            critical_hours.append({
                "hour": hour,
                "time_index": i,
                "under_pressure_nodes": under_pressure,
                "over_pressure_nodes": over_pressure,
                "low_velocity_nodes": low_velocity,
                "high_velocity_nodes": high_velocity,
                "pressure_severity": pressure_severity,
                "velocity_severity": velocity_severity,
                "total_score": total_score,
                "has_both_issues": pressure_severity > 0 and velocity_severity > 0,
            })
    
    # Trier par score décroissant
    critical_hours.sort(key=lambda x: x["total_score"], reverse=True)
    
    return critical_hours


def cross_temporal_spatial_analysis(
    pressure_data: Dict[str, Any],
    velocity_data: Optional[Dict[str, Any]],
    profiles: List[Dict[str, Any]],
    pressure_min: float = DEFAULT_PRESSURE_MIN,
    pressure_max: float = DEFAULT_PRESSURE_MAX,
    velocity_min: float = DEFAULT_VELOCITY_MIN,
    velocity_max: float = DEFAULT_VELOCITY_MAX,
    delta_p_threshold: float = 5.0,
) -> Dict[str, Any]:
    """
    Effectue le croisement temporel-spatial selon la méthodologie.
    
    Args:
        pressure_data: Séries temporelles de pression
        velocity_data: Séries temporelles de vitesse (optionnel)
        profiles: Profils de chute de pression spatiaux
        pressure_min/max: Seuils de pression
        velocity_min/max: Seuils de vitesse
        delta_p_threshold: Seuil de perte de charge critique
    
    Returns:
        Dictionnaire avec résultats du croisement temporel-spatial
    """
    # 1. Identifier les heures critiques
    critical_hours = identify_critical_hours(
        pressure_data,
        velocity_data,
        pressure_min,
        pressure_max,
        velocity_min,
        velocity_max,
    )
    
    # 2. Identifier les segments critiques spatiaux
    critical_segments = _identify_critical_spatial_segments(profiles, delta_p_threshold)
    
    # 3. Effectuer le croisement (logique, non produit cartésien)
    crossing_results = []
    
    # D'abord, ajouter tous les segments critiques indépendamment des heures
    for segment in critical_segments:
        # Trouver l'heure critique la plus proche
        segment_hour = segment.get("hour", 0)
        best_hour = None
        best_score = 0
        
        for hour_info in critical_hours:
            hour = hour_info["hour"]
            if abs(segment_hour - hour) <= 1.0:  # Tolérance 1h
                if hour_info["total_score"] > best_score:
                    best_hour = hour_info
                    best_score = hour_info["total_score"]
        
        # Calculer les nœuds affectés
        segment_nodes = set(node_info["node"] for node_info in segment["nodes"])
        
        if best_hour:
            hour = best_hour["hour"]
            under_nodes = set(node_id for node_id, _, _ in best_hour.get("under_pressure_nodes", []))
            over_nodes = set(node_id for node_id, _, _ in best_hour.get("over_pressure_nodes", []))
            all_problematic_nodes = under_nodes | over_nodes
            affected_nodes = segment_nodes & all_problematic_nodes
            
            under_affected = affected_nodes & under_nodes
            over_affected = affected_nodes & over_nodes
            node_type = "under_pressure" if under_affected else ("over_pressure" if over_affected else "pressure_anomaly")
        else:
            hour = segment_hour
            affected_nodes = segment_nodes
            under_affected = set()
            over_affected = set()
            node_type = "pressure_anomaly"
        
        delta_p = segment["max_drop"]
        
        # Interprétation hydraulique
        diagnosis = _interpret_hydraulic_pattern(
            node_type,
            delta_p,
            delta_p_threshold,
        )
        
        velocity_nodes = []
        segment_avg_velocity = segment.get("avg_velocity", 0.0)
        if segment_avg_velocity > 0:
            velocity_nodes = [(segment.get("target", "UNKNOWN"), segment_avg_velocity)]
        elif velocity_data:
            velocities = velocity_data.get("velocities", {})
            if velocities:
                all_velocities = []
                for node_name in velocities.keys():
                    if isinstance(node_name, str) and node_name not in ('wNode_1', 'wNode_7', 'RESERVOIR'):
                        node_vel = velocities[node_name]
                        if isinstance(node_vel, list) and len(node_vel) > 0:
                            all_velocities.extend(node_vel)
                
                if all_velocities:
                    avg_v = sum(abs(v) for v in all_velocities) / len(all_velocities)
                    velocity_nodes = [("AVG_NETWORK", avg_v)]
        
        crossing_results.append({
            "hour": hour,
            "segment_id": segment["segment_id"],
            "segment_delta_p": delta_p,
            "affected_nodes_count": len(affected_nodes) if affected_nodes else len(segment_nodes),
            "representative_node": segment["source"],
            "node_type": node_type,
            "under_pressure_nodes": list(under_affected) if under_affected else [],
            "over_pressure_nodes": list(over_affected) if over_affected else [],
            "velocity_nodes": velocity_nodes,
            "diagnosis": diagnosis,
            "action_priority": diagnosis["priority"],
            "recommended_action": diagnosis["action"],
            "pressure_at_node": segment.get("nodes", [{}])[-1].get("pressure", 0.0) if segment.get("nodes") else 0.0,
        })
    
    # Ajouter aussi les heures critiques sans segments (problèmes globaux)
    for hour_info in critical_hours:
        hour = hour_info["hour"]
        under_nodes = hour_info.get("under_pressure_nodes", [])
        over_nodes = hour_info.get("over_pressure_nodes", [])
        
        # Vérifier si cette heure a déjà été traitée
        hour_covered = any(cr["hour"] == hour for cr in crossing_results)
        
        if not hour_covered and (under_nodes or over_nodes):
            # Problème global à cette heure
            diagnosis = _interpret_hydraulic_pattern(
                "under_pressure" if under_nodes else "over_pressure",
                0.0,
                delta_p_threshold,
            )
            
            velocity_nodes = []
            if velocity_data and critical_hours:
                velocities = velocity_data.get("velocities", {})
                velocities_ts = velocity_data.get("time_hours", [])
                
                hour_idx = None
                for i, h in enumerate(velocities_ts):
                    if abs(h - hour) < 0.5:
                        hour_idx = i
                        break
                
                if hour_idx is not None and velocities:
                    hourly_velocities = []
                    for node_name, node_vels in velocities.items():
                        if isinstance(node_name, str) and node_name not in ('wNode_1', 'wNode_7', 'RESERVOIR'):
                            if isinstance(node_vels, list) and len(node_vels) > hour_idx:
                                v = abs(node_vels[hour_idx])
                                if v == v and v < 10:  # Valid finite value
                                    hourly_velocities.append(v)
                    if hourly_velocities:
                        avg_v = sum(hourly_velocities) / len(hourly_velocities)
                        velocity_nodes = [("AVG_NETWORK", avg_v)]
            
            if not velocity_nodes and velocity_data:
                velocities = velocity_data.get("velocities", {})
                if velocities:
                    all_velocities = []
                    for node_name in velocities.keys():
                        if isinstance(node_name, str) and node_name not in ('wNode_1', 'wNode_7', 'RESERVOIR'):
                            node_vel = velocities[node_name]
                            if isinstance(node_vel, list) and len(node_vel) > 0:
                                all_velocities.extend(node_vel)
                    if all_velocities:
                        avg_v = sum(abs(v) for v in all_velocities) / len(all_velocities)
                        velocity_nodes = [("AVG_NETWORK", avg_v)]
            
            pressure_at_node = 0.0
            if pressure_data and under_nodes:
                pressures = pressure_data.get("pressures", {})
                time_hours = pressure_data.get("time_hours", [])
                hour_idx = None
                for i, h in enumerate(time_hours):
                    if abs(h - hour) < 0.5:
                        hour_idx = i
                        break
                if hour_idx is not None:
                    node_pressures = []
                    for n, p_list in pressures.items():
                        if isinstance(p_list, list) and len(p_list) > hour_idx:
                            p = p_list[hour_idx]
                            if p == p and 0 < p < 100:
                                node_pressures.append(p)
                    if node_pressures:
                        pressure_at_node = sum(node_pressures) / len(node_pressures)
            
            crossing_results.append({
                "hour": hour,
                "segment_id": "GLOBAL",
                "segment_delta_p": 0.0,
                "affected_nodes_count": len(under_nodes) + len(over_nodes),
                "representative_node": under_nodes[0][0] if under_nodes else (over_nodes[0][0] if over_nodes else "N/A"),
                "node_type": "under_pressure" if under_nodes else "over_pressure",
                "under_pressure_nodes": [n[0] for n in under_nodes[:10]],
                "over_pressure_nodes": [n[0] for n in over_nodes[:10]],
                "velocity_nodes": velocity_nodes,
                "diagnosis": diagnosis,
                "action_priority": "MEDIUM",
                "recommended_action": "Analyser la consigne de pompage à cette heure",
                "pressure_at_node": pressure_at_node,
            })
    
    # Trier par priorité
    crossing_results.sort(key=lambda x: (
        x["action_priority"] == "HIGH",
        x["action_priority"] == "MEDIUM",
        abs(x["segment_delta_p"])
    ), reverse=True)
    
    return {
        "critical_hours": len(critical_hours),
        "critical_segments": len(critical_segments),
        "crossing_results": crossing_results,
        "critical_hours_data": critical_hours,
        "summary": _build_crossing_summary(crossing_results),
    }


def _identify_critical_spatial_segments(
    profiles: List[Dict[str, Any]], 
    delta_p_threshold: float = 5.0
) -> List[Dict[str, Any]]:
    """Identifie les segments spatiaux critiques depuis les profils."""
    segments = {}
    
    for profile in profiles:
        segment_id = f"{profile['source']}→{profile['target']}"
        hour = profile.get("hour", 0)
        segment_hour_key = f"{segment_id}@H{hour}"
        
        if segment_hour_key not in segments:
            segments[segment_hour_key] = {
                "segment_id": segment_id,
                "source": profile["source"],
                "target": profile["target"],
                "hour": hour,
                "nodes": [],
                "max_drop": 0.0,
                "total_drop": 0.0,
                "avg_velocity": 0.0,
                "velocities": [],
            }
        
        
        segment = segments[segment_hour_key]
        node_velocity = profile.get("velocity_m_s", 0.0)
        segment["nodes"].append({
            "node": profile["node"],
            "segment": profile.get("segment", ""),
            "distance": profile["distance_km"],
            "pressure": profile["pressure_m"],
            "drop": profile["pressure_drop_m"],
            "velocity": node_velocity,
        })
        
        segment["max_drop"] = max(segment["max_drop"], profile["pressure_drop_m"])
        segment["total_drop"] += profile["pressure_drop_m"]
        
        if node_velocity > 0:
            segment["velocities"].append(node_velocity)
    
    for seg in segments.values():
        if seg["velocities"]:
            seg["avg_velocity"] = sum(seg["velocities"]) / len(seg["velocities"])
    
    # Filtrer les segments critiques (seuil réduit si beaucoup de sous-pressions)
    critical_segments = [
        seg for seg in segments.values()
        if seg["max_drop"] >= delta_p_threshold
    ]
    
    # Trier par perte de charge décroissante
    critical_segments.sort(key=lambda x: x["max_drop"], reverse=True)
    
    return critical_segments


def _find_connected_segments(
    node: str, 
    critical_segments: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """Trouve les segments critiques connectés à un nœud."""
    connected = []
    
    for segment in critical_segments:
        # Vérifier si le nœud est la source ou la cible
        if node == segment["source"] or node == segment["target"]:
            connected.append(segment)
        else:
            # Vérifier si le nœud est dans la liste des nœuds du segment
            for node_info in segment["nodes"]:
                if node == node_info["node"]:
                    connected.append(segment)
                    break
    
    return connected


def _interpret_hydraulic_pattern(
    node_type: str,
    delta_p: float,
    delta_p_threshold: float = 5.0,
) -> Dict[str, Any]:
    """
    Interprète le pattern hydraulique selon la méthodologie.
    
    Returns:
        Dictionnaire avec diagnostic, priorité et action recommandée
    """
    # Cas 1: Surpression + ΔP faible → problème global
    if node_type == "over_pressure" and delta_p < 2.0:
        return {
            "pattern": "surpression_low_deltap",
            "diagnosis": "Problème global de consigne pompe (trop d'énergie injectée)",
            "priority": "HIGH",
            "action": "Réduire vitesse pompe de 5-10% ou arrêt temporaire",
        }
    
    # Cas 2: Sous-pression + ΔP élevé → problème local
    elif node_type == "under_pressure" and delta_p >= delta_p_threshold:
        return {
            "pattern": "underpressure_high_deltap",
            "diagnosis": f"Problème local (diamètre trop petit, rugosité, vanne) - ΔP = {delta_p:.1f}m",
            "priority": "HIGH",
            "action": "Installer PRV sur branche critique ou renforcer segment",
        }
    
    # Cas 3: Surpression + ΔP élevé → complexe
    elif node_type == "over_pressure" and delta_p >= delta_p_threshold:
        return {
            "pattern": "surpressure_high_deltap",
            "diagnosis": f"Surpression amplifiée par perte de charge localisée - ΔP = {delta_p:.1f}m",
            "priority": "HIGH",
            "action": "Installer PRV ou recalibrer la conduite critique",
        }
    
    # Cas 4: Sous-pression + ΔP faible → global modéré
    elif node_type == "under_pressure" and delta_p < 2.0:
        return {
            "pattern": "underpressure_low_deltap",
            "diagnosis": "Déficit hydraulique global - faible résistance locale",
            "priority": "MEDIUM",
            "action": "Augmenter vitesse pompe ou vérifier alimentation source",
        }
    
    # Cas 5: Situation intermédiaire
    else:
        return {
            "pattern": "intermediate",
            "diagnosis": f"Situation mixte - ΔP = {delta_p:.1f}m",
            "priority": "MEDIUM",
            "action": "Analyse complémentaire requise - régulation dynamique PRV",
        }


def _build_crossing_summary(crossing_results: List[Dict[str, Any]]) -> str:
    """Construit le résumé du croisement temporel-spatial."""
    if not crossing_results:
        return "Aucun croisement temporel-spatial identifié."
    
    total = len(crossing_results)
    high_priority = sum(1 for r in crossing_results if r["action_priority"] == "HIGH")
    medium_priority = sum(1 for r in crossing_results if r["action_priority"] == "MEDIUM")
    
    # Compter les patterns
    patterns = {}
    for result in crossing_results:
        pattern = result["diagnosis"]["pattern"]
        patterns[pattern] = patterns.get(pattern, 0) + 1
    
    lines = [
        f"Analyse de croisement temporel-spatial:",
        f"  - {total} croisement(s) identifié(s)",
        f"  - {high_priority} action(s) prioritaire(s)",
        f"  - {medium_priority} action(s) moyenne(s)",
    ]
    
    if patterns:
        lines.append("  - Patterns dominants:")
        for pattern, count in sorted(patterns.items(), key=lambda x: x[1], reverse=True)[:3]:
            lines.append(f"    * {pattern}: {count} occurrence(s)")
    
    # Top 3 actions prioritaires
    top_actions = [r for r in crossing_results if r["action_priority"] == "HIGH"][:3]
    if top_actions:
        lines.append("  - Actions prioritaires:")
        for i, action in enumerate(top_actions, 1):
            lines.append(f"    {i}. {action['segment_id']} ({action['affected_nodes_count']} nœuds) à H{action['hour']:.1f}")
    
    return "\n".join(lines)


def export_temporal_spatial_report(analysis: Dict[str, Any], output_path: str) -> str:
    """
    Exporte le rapport de croisement temporel-spatial.
    
    Args:
        analysis: Résultat de cross_temporal_spatial_analysis
        output_path: Chemin du fichier de sortie
    
    Returns:
        Chemin du fichier généré
    """
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    
    lines = [
        "=" * 80,
        "RAPPORT DE CROISEMENT TEMPOREL-SPATIAL",
        f"Programme: {PROGRAM_NAME} | Auteur: {AUTHOR_NAME}",
        "=" * 80,
        "",
        analysis.get("summary", "Résumé non disponible."),
        "",
        "=" * 80,
        "DÉTAILS DES CROISEMENTS",
        "=" * 80,
    ]
    
    for result in analysis.get("crossing_results", [])[:20]:  # Top 20
        lines.append("")
        lines.append(f"Heure H{result['hour']:.1f} - Segment {result['segment_id']}")
        lines.append(f"  ΔP: {result['segment_delta_p']:.1f}m | {result['affected_nodes_count']} nœud(s) affecté(s)")
        lines.append(f"  Nœud représentatif: {result['representative_node']} ({result['node_type']})")
        lines.append(f"  Diagnostic: {result['diagnosis']['diagnosis']}")
        lines.append(f"  Action: {result['diagnosis']['action']} ({result['action_priority']})")
    
    lines.append("")
    lines.append("=" * 80)
    lines.append(f"Total: {len(analysis.get('crossing_results', []))} croisement(s) analysé(s)")
    lines.append(f"Rapport généré par {PROGRAM_NAME}")
    lines.append("=" * 80)
    
    with open(out, 'w', encoding='utf-8') as f:
        f.write("\n".join(lines))
    
    return str(out)


def cross_pressure_profiles_with_critical_hours(
    profiles: List[Dict[str, Any]],
    critical_hours: List[Dict[str, Any]],
    max_drop_threshold: float = 5.0,
) -> Dict[str, Any]:
    """
    Croise les profils de chute avec les heures critiques.
    
    Args:
        profiles: Liste des profils de chute de pression
        critical_hours: Liste des heures critiques
        max_drop_threshold: Seuil de chute de pression à considérer comme critique
    
    Returns:
        Dictionnaire avec le croisement et les recommandations
    """
    # Grouper les profils par source et heure
    profiles_by_source = defaultdict(lambda: defaultdict(list))
    for p in profiles:
        profiles_by_source[p["source"]][p["hour"]].append(p)
    
    # Identifier les branches critiques (chute élevée)
    critical_branches = []
    for source, hours_data in profiles_by_source.items():
        for hour, nodes in hours_data.items():
            if not nodes:
                continue
            # Trouver la chute maximale sur cette branche
            max_drop = max((n["pressure_drop_m"] for n in nodes), default=0.0)
            target_node = nodes[-1]["target"] if nodes else ""
            
            if max_drop >= max_drop_threshold:
                critical_branches.append({
                    "source": source,
                    "target": target_node,
                    "hour": hour,
                    "max_drop": max_drop,
                    "nodes": nodes,
                })
    
    # Croiser avec les heures critiques
    crossing_results = []
    
    for ch in critical_hours:
        hour = ch["hour"]
        
        # Trouver les branches critiques à cette heure
        matching_branches = [b for b in critical_branches if abs(b["hour"] - hour) < 0.1]
        
        if matching_branches:
            for branch in matching_branches:
                # Vérifier si les nœuds en sous-pression correspondent
                under_nodes = [n[0] for n in ch["under_pressure_nodes"]]
                branch_nodes = [n["node"] for n in branch["nodes"]]
                
                overlap = set(under_nodes) & set(branch_nodes)
                
                crossing_results.append({
                    "hour": hour,
                    "branch_source": branch["source"],
                    "branch_target": branch["target"],
                    "pressure_drop": branch["max_drop"],
                    "under_pressure_at_hour": len(ch["under_pressure_nodes"]),
                    "over_pressure_at_hour": len(ch["over_pressure_nodes"]),
                    "velocity_issues_at_hour": ch["velocity_severity"],
                    "overlapping_nodes": list(overlap),
                    "is_critical_crossing": len(overlap) > 0,
                })
    
    # Trier par importance
    crossing_results.sort(key=lambda x: (x["is_critical_crossing"], x["pressure_drop"]), reverse=True)
    
    return {
        "critical_branches": critical_branches,
        "crossing_results": crossing_results,
        "total_critical_hours": len(critical_hours),
        "total_critical_branches": len(critical_branches),
    }


def generate_operating_instructions(
    crossing_data: Dict[str, Any],
    critical_hours: List[Dict[str, Any]],
    has_pump: bool = True,
    pump_mode: str = "speed",
) -> Dict[str, Any]:
    """
    Génère les consignes d'exploitation basées sur le croisement.
    
    Args:
        crossing_data: Résultats du croisement
        critical_hours: Liste des heures critiques
        has_pump: Si le réseau a une pompe pilotable
        pump_mode: Mode de pompe ("onoff" ou "speed")
    
    Returns:
        Dictionnaire avec les consignes par plage horaire
    """
    instructions = []
    
    # Grouper les heures critiques par plage
    hour_ranges = _group_hours_into_ranges(critical_hours)
    
    for hour_range in hour_ranges:
        start_h, end_h = hour_range["range"]
        hours_in_range = hour_range["hours"]
        
        if not hours_in_range:
            continue
        
        # Calculer les actions prioritaires
        all_under = []
        all_over = []
        all_low_v = []
        all_high_v = []
        
        for h in hours_in_range:
            all_under.extend(h["under_pressure_nodes"])
            all_over.extend(h["over_pressure_nodes"])
            all_low_v.extend(h["low_velocity_nodes"])
            all_high_v.extend(h["high_velocity_nodes"])
        
        # Dédoublonner et trier
        under_sorted = sorted(set((n[0], n[1]) for n in all_under), key=lambda x: x[1])
        over_sorted = sorted(set((n[0], n[1]) for n in all_over), key=lambda x: x[1], reverse=True)
        
        # Générer les consignes
        pressure_instruction = _build_pressure_instruction(under_sorted, over_sorted, has_pump, pump_mode)
        energy_instruction = _build_energy_instruction(all_low_v, all_high_v, has_pump, pump_mode)
        maintenance_instruction = _build_maintenance_instruction(under_sorted, over_sorted, all_low_v, all_high_v)
        
        instructions.append({
            "time_range": f"H{start_h:.0f}-H{end_h:.0f}",
            "start_hour": start_h,
            "end_hour": end_h,
            "severity": hour_range["max_severity"],
            "pressure_instruction": pressure_instruction,
            "energy_instruction": energy_instruction,
            "maintenance_instruction": maintenance_instruction,
            "priority_nodes": {
                "under_pressure": [n[0] for n in under_sorted[:3]],
                "over_pressure": [n[0] for n in over_sorted[:3]],
            },
        })
    
    # Trier par sévérité
    instructions.sort(key=lambda x: x["severity"], reverse=True)
    
    return {
        "instructions": instructions,
        "summary": _build_summary(instructions, crossing_data),
    }


def _group_hours_into_ranges(critical_hours: List[Dict[str, Any]], gap: float = 2.0) -> List[Dict[str, Any]]:
    """Groupe les heures critiques en plages continues."""
    if not critical_hours:
        return []
    
    ranges = []
    sorted_hours = sorted(critical_hours, key=lambda x: x["hour"])
    
    current_range = {
        "range": (sorted_hours[0]["hour"], sorted_hours[0]["hour"]),
        "hours": [sorted_hours[0]],
        "max_severity": sorted_hours[0]["total_score"],
    }
    
    for h in sorted_hours[1:]:
        if h["hour"] - current_range["range"][1] <= gap:
            # Étendre la plage
            current_range["range"] = (current_range["range"][0], h["hour"])
            current_range["hours"].append(h)
            current_range["max_severity"] = max(current_range["max_severity"], h["total_score"])
        else:
            ranges.append(current_range)
            current_range = {
                "range": (h["hour"], h["hour"]),
                "hours": [h],
                "max_severity": h["total_score"],
            }
    
    ranges.append(current_range)
    return ranges


def _build_pressure_instruction(under, over, has_pump, pump_mode) -> str:
    """Construit l'instruction de l'agent Pression."""
    parts = []
    
    if under:
        worst = under[0]
        parts.append(f"Sous-pression critique sur {worst[0]} ({worst[1]:.1f}m)")
        if has_pump:
            if pump_mode == "speed":
                parts.append("→ Augmenter la vitesse pompe de 5-10% sur cette plage")
            else:
                parts.append("→ Déclencher la mise en marche pompe")
        else:
            parts.append("→ Réseau sans pompe pilotable: traiter par organes de régulation (PRV/PSV)")
    
    if over:
        worst = over[0]
        parts.append(f"Surpression sur {worst[0]} ({worst[1]:.1f}m)")
        if has_pump:
            if pump_mode == "speed":
                parts.append("→ Réduire la vitesse pompe de 5-10%")
            else:
                parts.append("→ Arrêt pompe temporaire avec seuil de reprise")
        else:
            parts.append("→ Installer/ajuster PRV pour limiter la surpression")
    
    if not parts:
        return "Pression dans les limites sur cette plage."
    
    return " | ".join(parts)


def _build_energy_instruction(low_v, high_v, has_pump, pump_mode) -> str:
    """Construit l'instruction de l'agent Énergie."""
    parts = []
    
    if high_v:
        nodes = set(n[0] for n in high_v)
        parts.append(f"Vitesse élevée sur {len(nodes)} tronçon(s)")
        parts.append("→ Risque d'usure/coup de bélier - lisser les transitions")
        if not has_pump:
            parts.append("→ Réseau gravitaire: optimiser sectorisation et vannes de régulation")
    
    if low_v:
        nodes = set(n[0] for n in low_v)
        parts.append(f"Vitesse faible sur {len(nodes)} tronçon(s)")
        parts.append("→ Risque de stagnation - planifier rinçage")
        if not has_pump:
            parts.append("→ Réseau gravitaire: vérifier pente et purge automatique")
    
    if not parts:
        return "Vitesses dans les limites sur cette plage."
    
    return " | ".join(parts)


def _build_maintenance_instruction(under, over, low_v, high_v) -> str:
    """Construit les actions de maintenance."""
    actions = []
    
    under_nodes = set(n[0] for n in under)
    over_nodes = set(n[0] for n in over)
    
    if under_nodes:
        actions.append(f"Vérifier vannes/clapets sur secteur {', '.join(list(under_nodes)[:2])}")
        actions.append("Recherche de futes sur zone en sous-pression")
    
    if over_nodes:
        actions.append(f"Contrôler réglage PRV sur {', '.join(list(over_nodes)[:2])}")
    
    if low_v:
        actions.append("Planifier rinçage sectoriel sur tronçons à faible vitesse")
    
    if high_v:
        actions.append("Vérifier état canalisations sur tronçons à vitesse élevée")
    
    return " ; ".join(actions) if actions else "Pas d'action maintenance prioritaire sur cette plage."


def _build_summary(instructions: List[Dict[str, Any]], crossing_data: Dict[str, Any]) -> str:
    """Construit le résumé global."""
    total_ranges = len(instructions)
    critical_ranges = sum(1 for i in instructions if i["severity"] >= 5)
    
    lines = [
        f"Analyse de croisement pression/vitesse:",
        f"  - {total_ranges} plage(s) horaire(s) avec anomalies",
        f"  - {critical_ranges} plage(s) critique(s) prioritaire(s)",
        f"  - {crossing_data.get('total_critical_branches', 0)} branche(s) avec chute de pression > 5m",
    ]
    
    if instructions:
        top = instructions[0]
        lines.append(f"  - Plage la plus critique: {top['time_range']} (sévérité: {top['severity']})")
    
    return "\n".join(lines)


def run_critical_crossing_analysis(
    project_dir: str,
    pressure_csv: Optional[str] = None,
    velocity_csv: Optional[str] = None,
    profiles_csv: Optional[str] = None,
    pressure_min: float = DEFAULT_PRESSURE_MIN,
    pressure_max: float = DEFAULT_PRESSURE_MAX,
    velocity_min: float = DEFAULT_VELOCITY_MIN,
    velocity_max: float = DEFAULT_VELOCITY_MAX,
    has_pump: bool = True,
    pump_mode: str = "speed",
    run_simulation: bool = True,
    delta_p_threshold: float = 3.0,
) -> Dict[str, Any]:
    """
    Lance l'analyse complète de croisement pour un projet.
    
    Args:
        project_dir: Répertoire du projet
        pressure_csv: Chemin vers le CSV de pression (optionnel, auto-détecté si None)
        velocity_csv: Chemin vers le CSV de vitesse (optionnel)
        profiles_csv: Chemin vers le CSV des profils de chute (optionnel)
        pressure_min/max: Seuils de pression
        velocity_min/max: Seuils de vitesse
        has_pump: Si le réseau a une pompe pilotable
        pump_mode: Mode de pompe
        run_simulation: Si True, lance une simulation si les données ne sont pas disponibles
    
    Returns:
        Dictionnaire complet avec analyse, croisement et consignes
    """
    project_path = Path(project_dir)
    curves_dir = project_path / "outputs" / "courbes" / "pression_vitesse"
    
    # Auto-détection des fichiers
    if not pressure_csv:
        pressure_csv_path = curves_dir / "pressure_time_series.csv"
        if not pressure_csv_path.exists():
            pressure_csv_path = curves_dir / "comparatif_pressions_jonctions.csv"
        pressure_csv = str(pressure_csv_path) if pressure_csv_path.exists() else None
    
    if not velocity_csv:
        velocity_csv_path = curves_dir / "velocity_time_series.csv"
        if not velocity_csv_path.exists():
            velocity_csv_path = curves_dir / "comparatif_vitesses_troncons.csv"
        velocity_csv = str(velocity_csv_path) if velocity_csv_path.exists() else None
    
    if not profiles_csv:
        profiles_csv_path = curves_dir / "profils_chute_pression_ensemble.csv"
        profiles_csv = str(profiles_csv_path) if profiles_csv_path.exists() else None
    
    # Charger les données
    pressure_data = {}
    velocity_data = None
    profiles = []
    simulation_run = False
    
    # Charger depuis CSV si disponible
    if pressure_csv and Path(pressure_csv).exists():
        pressure_data = load_pressure_time_series(pressure_csv)
    
    if velocity_csv and Path(velocity_csv).exists():
        velocity_data = load_pressure_time_series(velocity_csv)
        velocity_data = {"velocities": velocity_data.get("pressures", {})}
    
    if profiles_csv and Path(profiles_csv).exists():
        profiles = load_pressure_drop_profiles(profiles_csv, velocity_data)
    
    # Si pas de données de pression ET (run_simulation=True OU index disponible), extraire depuis EPANET
    if not pressure_data and run_simulation:
        # Trouver le fichier INP
        inp_files = list((project_path / "data").glob("*.inp"))
        if inp_files:
            print(f"Extraction des séries temporelles depuis: {inp_files[0]}")
            try:
                ts_data = extract_time_series_from_simulation(str(inp_files[0]))
                pressure_data = {
                    "time_hours": ts_data["time_hours"],
                    "pressures": ts_data["pressures"],
                }
                velocity_data = {
                    "time_hours": ts_data["time_hours"],
                    "velocities": ts_data["velocities"]
                }
                simulation_run = True
                
                # Utiliser la détection automatique de pompe
                detected_has_pump = ts_data.get("has_pump", False)
                if detected_has_pump != has_pump:
                    print(f"  Détection pompe: {detected_has_pump} (paramètre: {has_pump})")
                    has_pump = detected_has_pump
                
                print(f"  - {len(ts_data['pressures'])} jonctions analysées")
                print(f"  - {len(ts_data['time_hours'])} pas de temps")
                if detected_has_pump:
                    print(f"  - Pompes détectées: {ts_data.get('pump_ids', [])}")
                else:
                    print(f"  - Réseau gravitaire (sans pompe)")
            except Exception as e:
                print(f"Erreur lors de l'extraction: {e}")
    
    # Charger l'index pression/vitesse si disponible
    index_path = curves_dir / "index_pression_vitesse.csv"
    index_data = None
    if index_path.exists():
        index_data = load_pressure_velocity_index(str(index_path))
    
    # Analyse
    critical_hours = identify_critical_hours(
        pressure_data,
        velocity_data,
        pressure_min,
        pressure_max,
        velocity_min,
        velocity_max,
    )
    
    # Enrichir avec les données de l'index si disponible
    if index_data and not critical_hours:
        critical_hours = identify_critical_hours_from_index(
            index_data,
            pressure_min,
            pressure_max,
            velocity_min,
            velocity_max,
        )
    
    # Analyse de croisement temporel-spatial (nouvelle méthodologie)
    # Seuil delta_p réduit pour détecter plus de segments critiques
    temporal_spatial_crossing = cross_temporal_spatial_analysis(
        pressure_data,
        velocity_data,
        profiles,
        pressure_min,
        pressure_max,
        velocity_min,
        velocity_max,
        delta_p_threshold=delta_p_threshold,
    )
    
    # Enrichir les profils avec les données de vitesse si pas encore fait
    if profiles and not any(p.get('velocity_m_s', 0) > 0 for p in profiles):
        if profiles_csv and Path(profiles_csv).exists():
            profiles = load_pressure_drop_profiles(profiles_csv, velocity_data)
            temporal_spatial_crossing = cross_temporal_spatial_analysis(
                pressure_data,
                velocity_data,
                profiles,
                pressure_min,
                pressure_max,
                velocity_min,
                velocity_max,
                delta_p_threshold=delta_p_threshold,
            )
    
    # Analyse legacy (conservée pour compatibilité)
    crossing_data = cross_pressure_profiles_with_critical_hours(profiles, critical_hours)
    
    operating_instructions = generate_operating_instructions(
        crossing_data,
        critical_hours,
        has_pump,
        pump_mode,
    )
    
    return {
        "project": project_dir,
        "pressure_data": pressure_data,
        "velocity_data": velocity_data,
        "pressure_data_loaded": bool(pressure_data),
        "velocity_data_loaded": velocity_data is not None,
        "profiles_loaded": len(profiles),
        "simulation_run": simulation_run,
        "index_data_loaded": index_data is not None,
        "critical_hours": critical_hours,
        "crossing_data": crossing_data,
        "temporal_spatial_crossing": temporal_spatial_crossing,
        "operating_instructions": operating_instructions,
    }


def identify_critical_hours_from_index(
    index_data: Dict[str, Any],
    pressure_min: float = DEFAULT_PRESSURE_MIN,
    pressure_max: float = DEFAULT_PRESSURE_MAX,
    velocity_min: float = DEFAULT_VELOCITY_MIN,
    velocity_max: float = DEFAULT_VELOCITY_MAX,
) -> List[Dict[str, Any]]:
    """
    Identifie les nœuds critiques depuis l'index pression/vitesse agrégé.
    
    Utilisé quand les séries temporelles ne sont pas disponibles.
    
    Args:
        index_data: Données de l'index pression/vitesse
        pressure_min/max: Seuils de pression
        velocity_min/max: Seuils de vitesse
    
    Returns:
        Liste des nœuds critiques avec leurs statistiques
    """
    critical_nodes = []
    
    for node in index_data.get("nodes", []):
        issues = []
        
        # Vérifier les problèmes de pression
        if node["pressure_under_pct"] > 0:
            issues.append({
                "type": "under_pressure",
                "node": node["node"],
                "pct": node["pressure_under_pct"],
                "min_pressure": node["pressure_min"],
                "mean_pressure": node["pressure_mean"],
            })
        
        if node["pressure_over_pct"] > 0:
            issues.append({
                "type": "over_pressure",
                "node": node["node"],
                "pct": node["pressure_over_pct"],
                "max_pressure": node["pressure_max"],
                "mean_pressure": node["pressure_mean"],
            })
        
        # Vérifier les problèmes de vitesse
        if node["velocity_non_conform_pct"] > 50:
            if node["velocity_mean"] < velocity_min:
                issues.append({
                    "type": "low_velocity",
                    "node": node["node"],
                    "pct": node["velocity_non_conform_pct"],
                    "mean_velocity": node["velocity_mean"],
                })
            elif node["velocity_mean"] > velocity_max:
                issues.append({
                    "type": "high_velocity",
                    "node": node["node"],
                    "pct": node["velocity_non_conform_pct"],
                    "mean_velocity": node["velocity_mean"],
                })
        
        if issues:
            critical_nodes.append({
                "node": node["node"],
                "issues": issues,
                "total_issues": len(issues),
                "pressure_non_conform_pct": node["pressure_non_conform_pct"],
                "velocity_non_conform_pct": node["velocity_non_conform_pct"],
            })
    
    # Trier par nombre d'issues et pourcentage de non-conformité
    critical_nodes.sort(
        key=lambda x: (x["total_issues"], x["pressure_non_conform_pct"]),
        reverse=True
    )
    
    return critical_nodes


def export_crossing_report(analysis: Dict[str, Any], output_path: str) -> str:
    """
    Exporte le rapport de croisement en format texte.
    
    Args:
        analysis: Résultat de run_critical_crossing_analysis
        output_path: Chemin du fichier de sortie
    
    Returns:
        Chemin du fichier généré
    """
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    
    lines = [
        "=" * 80,
        f"RAPPORT DE CROISEMENT PRESSION/VITESSE",
        f"Programme: {PROGRAM_NAME} | Auteur: {AUTHOR_NAME}",
        "=" * 80,
        "",
        f"Projet: {analysis.get('project', 'N/A')}",
        "",
        "DONNÉES CHARGÉES:",
        f"  - Séries temporelles pression: {'Oui' if analysis.get('pressure_data_loaded') else 'Non'}",
        f"  - Séries temporelles vitesse: {'Oui' if analysis.get('velocity_data_loaded') else 'Non'}",
        f"  - Profils de chute: {analysis.get('profiles_loaded', 0)} entrées",
        f"  - Simulation exécutée: {'Oui' if analysis.get('simulation_run') else 'Non'}",
        "",
        "=" * 80,
        "HEURES CRITIQUES IDENTIFIÉES",
        "=" * 80,
    ]
    
    critical_hours = analysis.get("critical_hours", [])
    
    # Si ce sont des nœuds critiques (depuis index)
    if critical_hours and "issues" in critical_hours[0]:
        lines.append("")
        lines.append("NŒUDS CRITIQUES (depuis index agrégé):")
        for cn in critical_hours[:10]:
            lines.append(f"")
            lines.append(f"Nœud {cn['node']} ({cn['total_issues']} problème(s))")
            for issue in cn["issues"]:
                if issue["type"] == "under_pressure":
                    lines.append(f"  - Sous-pression: {issue['pct']:.1f}% des pas (min={issue['min_pressure']:.1f}m)")
                elif issue["type"] == "over_pressure":
                    lines.append(f"  - Surpression: {issue['pct']:.1f}% des pas (max={issue['max_pressure']:.1f}m)")
                elif issue["type"] == "low_velocity":
                    lines.append(f"  - Vitesse basse: {issue['pct']:.1f}% des pas (moy={issue['mean_velocity']:.2f}m/s)")
                elif issue["type"] == "high_velocity":
                    lines.append(f"  - Vitesse élevée: {issue['pct']:.1f}% des pas (moy={issue['mean_velocity']:.2f}m/s)")
    else:
        # Heures critiques (séries temporelles)
        for ch in critical_hours[:10]:
            lines.append(f"")
            lines.append(f"Heure H{ch['hour']:.1f} (score: {ch['total_score']})")
            if ch.get("under_pressure_nodes"):
                lines.append(f"  Sous-pression: {', '.join([f'{n[0]}({n[1]:.1f}m)' for n in ch['under_pressure_nodes'][:3]])}")
            if ch.get("over_pressure_nodes"):
                lines.append(f"  Surpression: {', '.join([f'{n[0]}({n[1]:.1f}m)' for n in ch['over_pressure_nodes'][:3]])}")
            if ch.get("low_velocity_nodes"):
                lines.append(f"  Vitesse basse: {len(ch['low_velocity_nodes'])} tronçon(s)")
            if ch.get("high_velocity_nodes"):
                lines.append(f"  Vitesse élevée: {len(ch['high_velocity_nodes'])} tronçon(s)")
    
    lines.append("")
    lines.append("=" * 80)
    lines.append("CONSIGNES D'EXPLOITATION")
    lines.append("=" * 80)
    
    instructions = analysis.get("operating_instructions", {}).get("instructions", [])
    for inst in instructions:
        lines.append("")
        lines.append(f"PLAGE {inst['time_range']} (sévérité: {inst['severity']})")
        lines.append(f"  Agent Pression: {inst['pressure_instruction']}")
        lines.append(f"  Agent Énergie: {inst['energy_instruction']}")
        lines.append(f"  Maintenance: {inst['maintenance_instruction']}")
    
    lines.append("")
    lines.append("=" * 80)
    lines.append("RÉSUMÉ")
    lines.append("=" * 80)
    lines.append(analysis.get("operating_instructions", {}).get("summary", "Aucun résumé disponible."))
    lines.append("")
    lines.append(f"Rapport généré par {PROGRAM_NAME}")
    
    with open(out, 'w', encoding='utf-8') as f:
        f.write("\n".join(lines))
    
    return str(out)
