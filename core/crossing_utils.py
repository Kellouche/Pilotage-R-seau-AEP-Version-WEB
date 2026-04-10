"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 27/03/2026
Date de modification : 10/04/2026
Descriptif        : Utilitaires pour le croisement des données temporelles et spatiales (chargement, diagnostic, rapport).
"""

import csv
import math
from pathlib import Path
from typing import Dict, List, Any, Optional
import numpy as np
from core.branding import PROGRAM_NAME, AUTHOR_NAME

def load_pressure_velocity_index(csv_path: str) -> Dict[str, Any]:
    """Charge l'index de performance pression/vitesse par nœud."""
    data = {"nodes": [], "metadata": {}}
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("noeud", "").startswith("#"): continue
            data["nodes"].append({
                "node": row.get("noeud", ""), "pipe_ref": row.get("conduite_ref", ""),
                "total_steps": int(row.get("pas_total", 0) or 0), "valid_steps": int(row.get("pas_valides", 0) or 0),
                "pressure_min": float(row.get("pression_min_m", 0) or 0), "pressure_mean": float(row.get("pression_moy_m", 0) or 0),
                "pressure_max": float(row.get("pression_max_m", 0) or 0), "velocity_min": float(row.get("vitesse_min_m_s", 0) or 0),
                "velocity_mean": float(row.get("vitesse_moy_m_s", 0) or 0), "velocity_max": float(row.get("vitesse_max_m_s", 0) or 0),
                "velocity_non_conform_pct": float(row.get("vitesse_non_conforme_pct", 0) or 0),
                "pressure_under_pct": float(row.get("pression_sous_pct", 0) or 0), "pressure_over_pct": float(row.get("pression_sur_pct", 0) or 0),
                "pressure_non_conform_pct": float(row.get("pression_non_conforme_pct", 0) or 0),
            })
    return data

def _build_node_velocity_ts(wn, junction_ids, velocity_ts) -> Dict[str, List[float]]:
    """Associe les séries temporelles de vitesse des conduites aux nœuds du réseau."""
    node_ids, link_ids, link_nodes_idx, pipe_ids = list(wn.getNodeNameID()), list(wn.getLinkNameID()), wn.getLinkNodesIndex(), set(wn.getLinkPipeNameID())
    adj = {node: [] for node in junction_ids}
    for i, lid in enumerate(link_ids):
        fi, ti = int(link_nodes_idx[i][0])-1, int(link_nodes_idx[i][1])-1
        if 0 <= fi < len(node_ids) and 0 <= ti < len(node_ids):
            if node_ids[fi] in adj: adj[node_ids[fi]].append(lid)
            if node_ids[ti] in adj: adj[node_ids[ti]].append(lid)
    out = {}
    for node in junction_ids:
        links = adj.get(node, []); cand = [l for l in links if l in pipe_ids] or links
        best_l, best_m = None, -1.0
        for lid in cand:
            v_list = [abs(float(v)) for v in velocity_ts.get(lid, []) if math.isfinite(float(v))]
            if v_list and (sum(v_list)/len(v_list)) > best_m: best_m, best_l = sum(v_list)/len(v_list), lid
        out[node] = [abs(float(v)) if math.isfinite(float(v)) else float("nan") for v in velocity_ts.get(best_l, [])] if best_l else []
    return out

def load_pressure_time_series(csv_path: str) -> Dict[str, Any]:
    """Charge les séries temporelles de pression depuis un fichier CSV."""
    data = {"time_hours": [], "pressures": {}}
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f); junctions = [c for c in reader.fieldnames if c != "Time_h"]
        for j in junctions: data["pressures"][j] = []
        for row in reader:
            data["time_hours"].append(float(row["Time_h"]))
            for j in junctions: data["pressures"][j].append(float(row.get(j, "")) if row.get(j) else float("nan"))
    return data

def load_pressure_drop_profiles(csv_path: str, velocity_data: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Charge les profils spatiaux de chute de pression cumulée."""
    profiles, vels = [], (velocity_data.get("velocities", {}) if velocity_data else {})
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            nid = row.get("noeud", "")
            p = {"scenario": row.get("scenario", ""), "source": row.get("source", ""), "target": row.get("cible", ""), "hour": float(row.get("heure_h", 0)), "node": nid, "segment": row.get("segment", ""), "distance_km": float(row.get("distance_km", 0)), "pressure_m": float(row.get("pression_m", 0)), "pressure_drop_m": float(row.get("chute_pression_m", 0)), "velocity_m_s": 0.0}
            if nid in vels and vels[nid]: p["velocity_m_s"] = sum(abs(v) for v in vels[nid])/len(vels[nid])
            profiles.append(p)
    return profiles

def _identify_critical_spatial_segments(profiles: List[Dict[str, Any]], delta_p_threshold: float = 5.0) -> List[Dict[str, Any]]:
    """Identifie les segments spatiaux où la perte de charge excède le seuil critique."""
    segs = {}
    for p in profiles:
        k = f"{p['source']}→{p['target']}@H{p.get('hour', 0)}"
        if k not in segs: segs[k] = {"segment_id": f"{p['source']}→{p['target']}", "source": p["source"], "target": p["target"], "hour": p.get("hour", 0), "nodes": [], "max_drop": 0.0, "total_drop": 0.0, "avg_velocity": 0.0, "velocities": []}
        s = segs[k]; v = p.get("velocity_m_s", 0.0)
        s["nodes"].append({"node": p["node"], "segment": p.get("segment", ""), "distance": p["distance_km"], "pressure": p["pressure_m"], "drop": p["pressure_drop_m"], "velocity": v})
        s["max_drop"], s["total_drop"] = max(s["max_drop"], p["pressure_drop_m"]), s["total_drop"] + p["pressure_drop_m"]
        if v > 0: s["velocities"].append(v)
    for s in segs.values():
        if s["velocities"]: s["avg_velocity"] = sum(s["velocities"])/len(s["velocities"])
    crit = sorted([s for s in segs.values() if s["max_drop"] >= delta_p_threshold], key=lambda x: x["max_drop"], reverse=True)
    return crit

def _interpret_hydraulic_pattern(node_type: str, delta_p: float, delta_p_threshold: float = 5.0) -> Dict[str, Any]:
    """Interprète la nature hydraulique de l'anomalie croisée (locale vs globale)."""
    if node_type == "over_pressure" and delta_p < 2.0: return {"pattern": "surpression_low_deltap", "diagnosis": "Problème global de consigne pompe", "priority": "HIGH", "action": "Réduire vitesse pompe de 5-10%"}
    if node_type == "under_pressure" and delta_p >= delta_p_threshold: return {"pattern": "underpressure_high_deltap", "diagnosis": f"Problème local (DN/Rugosité/Vanne) - ΔP={delta_p:.1f}m", "priority": "HIGH", "action": "Régulation PRV ou renforcement segment"}
    if node_type == "over_pressure" and delta_p >= delta_p_threshold: return {"pattern": "surpressure_high_deltap", "diagnosis": f"Surpression amplifiée localement - ΔP={delta_p:.1f}m", "priority": "HIGH", "action": "Installer/ajuster PRV"}
    if node_type == "under_pressure" and delta_p < 2.0: return {"pattern": "underpressure_low_deltap", "diagnosis": "Déficit hydraulique global", "priority": "MEDIUM", "action": "Augmenter vitesse pompe"}
    return {"pattern": "intermediate", "diagnosis": f"Situation mixte - ΔP={delta_p:.1f}m", "priority": "MEDIUM", "action": "Régulation PRV dynamique"}

def _build_crossing_summary(crossing_results: List[Dict[str, Any]]) -> str:
    """Génère un résumé textuel des résultats du croisement temporel-spatial."""
    if not crossing_results: return "Aucun croisement temporel-spatial identifié."
    pats = {}
    for r in crossing_results: p = r["diagnosis"]["pattern"]; pats[p] = pats.get(p, 0) + 1
    lines = [f"Analyse de croisement temporel-spatial:", f"  - {len(crossing_results)} croisements; {sum(1 for r in crossing_results if r['action_priority']=='HIGH')} prioritaires.", "  - Patterns dominants:"]
    for p, c in sorted(pats.items(), key=lambda x: x[1], reverse=True)[:3]: lines.append(f"    * {p}: {c} occurrences")
    for i, r in enumerate([r for r in crossing_results if r["action_priority"] == "HIGH"][:3], 1): lines.append(f"    {i}. {r['segment_id']} ({r['affected_nodes_count']} nœuds) à H{r['hour']:.1f}")
    return "\n".join(lines)

def export_temporal_spatial_report(analysis: Dict[str, Any], output_path: str) -> str:
    """Exporte le rapport détaillé du croisement temporel-spatial en format texte."""
    out = Path(output_path); out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["="*80, "RAPPORT DE CROISEMENT TEMPOREL-SPATIAL", f"Programme: {PROGRAM_NAME} | Auteur: {AUTHOR_NAME}", "="*80, "", analysis.get("summary", ""), "", "="*80, "DÉTAILS DES CROISEMENTS", "="*80]
    for r in analysis.get("crossing_results", [])[:20]:
        lines.extend(["", f"Heure H{r['hour']:.1f} - Segment {r['segment_id']}", f"  ΔP: {r['segment_delta_p']:.1f}m | {r['affected_nodes_count']} nœuds", f"  Type: {r['node_type']} | Diagnostic: {r['diagnosis']['diagnosis']}", f"  Action: {r['diagnosis']['action']} ({r['action_priority']})"])
    lines.extend(["", "="*80, f"Total: {len(analysis.get('crossing_results', []))} croisements", "="*80])
    with open(out, 'w', encoding='utf-8') as f: f.write("\n".join(lines))
    return str(out)

def _group_hours_into_ranges(critical_hours: List[Dict[str, Any]], gap: float = 2.0) -> List[Dict[str, Any]]:
    """Groupe les instants critiques filtrés en plages temporelles continues."""
    if not critical_hours: return []
    ranges, sorted_h = [], sorted(critical_hours, key=lambda x: x["hour"])
    curr = {"range": (sorted_h[0]["hour"], sorted_h[0]["hour"]), "hours": [sorted_h[0]], "max_severity": sorted_h[0]["total_score"]}
    for h in sorted_h[1:]:
        if h["hour"] - curr["range"][1] <= gap:
            curr["range"], curr["max_severity"] = (curr["range"][0], h["hour"]), max(curr["max_severity"], h["total_score"]); curr["hours"].append(h)
        else: ranges.append(curr); curr = {"range": (h["hour"], h["hour"]), "hours": [h], "max_severity": h["total_score"]}
    ranges.append(curr); return ranges

def _build_pressure_instruction(under, over, has_pump, pump_mode) -> str:
    """Génère la consigne spécifique pour l'agent Pression."""
    parts = []
    if under:
        w = under[0]; parts.append(f"Sous-pression sur {w[0]} ({w[1]:.1f}m)")
        parts.append("→ " + (("Augmenter vitesse pompe 5-10%" if pump_mode == "speed" else "MARCHE pompe") if has_pump else "Réguler via PRV/PSV"))
    if over:
        w = over[0]; parts.append(f"Surpression sur {w[0]} ({w[1]:.1f}m)")
        parts.append("→ " + (("Réduire vitesse pompe 5-10%" if pump_mode == "speed" else "ARRÊT pompe tempo") if has_pump else "Installer/ajuster PRV"))
    return " | ".join(parts) if parts else "Pression stable."

def _build_energy_instruction(low_v, high_v, has_pump, pump_mode) -> str:
    """Génère la consigne spécifique pour l'agent Énergie."""
    parts = []
    if high_v: parts.extend([f"Vitesse élevée sur {len(set(n[0] for n in high_v))} tronçon(s)", "→ Lisser les transitions/réduire débit" if has_pump else "→ Optimiser vannes régulation"])
    if low_v: parts.extend([f"Vitesse faible sur {len(set(n[0] for n in low_v))} tronçon(s)", "→ Risque de stagnation - rinçage requis"])
    return " | ".join(parts) if parts else "Vitesse nominale."

def _build_maintenance_instruction(under, over, low_v, high_v) -> str:
    """Génère les recommandations de maintenance terrain."""
    acts = []
    if under: acts.append(f"Vérifier vannes/clapets {', '.join(list(set(n[0] for n in under))[:2])}"); acts.append("Recherche fuites zone basse")
    if over: acts.append(f"Contrôler PRV sur {', '.join(list(set(n[0] for n in over))[:2])}")
    if low_v: acts.append("Prévoir rinçage sectoriel")
    return " ; ".join(acts) if acts else "Pas d'action prioritaire."

def _build_summary(instructions, crossing_data) -> str:
    """Produit un résumé synthétique des consignes d'exploitation."""
    lines = [f"Analyse croisement pression/vitesse:", f"  - {len(instructions)} plages d'anomalies; {sum(1 for i in instructions if i['severity']>=5)} critiques.", f"  - {crossing_data.get('total_critical_branches', 0)} branches à forte chute (>5m)."]
    if instructions: lines.append(f"  - Plage max: {instructions[0]['time_range']} (sévérité {instructions[0]['severity']})")
    return "\n".join(lines)

def identify_critical_hours_from_index(index_data, pressure_min=20.0, pressure_max=70.0, velocity_min=0.3, velocity_max=2.0) -> List[Dict[str, Any]]:
    """Identifie les nœuds critiques à partir de l'index agrégé de performance."""
    crit = []
    for n in index_data.get("nodes", []):
        iss = []
        if n["pressure_under_pct"] > 0: iss.append({"type": "under_pressure", "node": n["node"], "pct": n["pressure_under_pct"], "min_pressure": n["pressure_min"]})
        if n["pressure_over_pct"] > 0: iss.append({"type": "over_pressure", "node": n["node"], "pct": n["pressure_over_pct"], "max_pressure": n["pressure_max"]})
        if n["velocity_non_conform_pct"] > 50:
            t = "low_velocity" if n["velocity_mean"] < velocity_min else ("high_velocity" if n["velocity_mean"] > velocity_max else None)
            if t: iss.append({"type": t, "node": n["node"], "pct": n["velocity_non_conform_pct"], "mean_velocity": n["velocity_mean"]})
        if iss: crit.append({"node": n["node"], "issues": iss, "total_issues": len(iss), "pressure_non_conform_pct": n["pressure_non_conform_pct"], "velocity_non_conform_pct": n["velocity_non_conform_pct"]})
    return sorted(crit, key=lambda x: (x["total_issues"], x["pressure_non_conform_pct"]), reverse=True)

def export_crossing_report(analysis, output_path: str) -> str:
    """Exporte le rapport complet de croisement multi-critères."""
    out = Path(output_path); out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["="*80, f"RAPPORT DE CROISEMENT PRESSION/VITESSE", f"Programme: {PROGRAM_NAME} | Auteur: {AUTHOR_NAME}", "="*80, "", f"Projet: {analysis.get('project', 'N/A')}", "", "HEURES CRITIQUES IDENTIFIÉES", "="*80]
    ch = analysis.get("critical_hours", [])
    if ch and "issues" in ch[0]:
        for n in ch[:10]:
            lines.extend(["", f"Nœud {n['node']} ({n['total_issues']} issues)"])
            for i in n["issues"]: lines.append(f"  - {i['type']}: {i['pct']:.1f}%")
    else:
        for i in ch[:10]: lines.extend(["", f"Heure H{i['hour']:.1f} (score {i['total_score']})", f"  Sous-P: {len(i.get('under_pressure_nodes',[]))} | Sur-P: {len(i.get('over_pressure_nodes',[]))}"])
    lines.extend(["", "="*80, "CONSIGNES D'EXPLOITATION", "="*80])
    for inst in analysis.get("operating_instructions", {}).get("instructions", []):
        lines.extend(["", f"PLAGE {inst['time_range']} (sévérité {inst['severity']})", f"  Pression: {inst['pressure_instruction']}", f"  Maintenance: {inst['maintenance_instruction']}"])
    lines.extend(["", "="*80, "RÉSUMÉ", "="*80, analysis.get("operating_instructions", {}).get("summary", ""), "", f"Généré par {PROGRAM_NAME}"])
    with open(out, 'w', encoding='utf-8') as f: f.write("\n".join(lines))
    return str(out)
