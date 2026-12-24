"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-24
Objet : Analyse avancée des chemins hydrauliques critiques.

Ce module identifie non seulement les chemins critiques (source → nœud critique),
mais aussi les conduites limitantes spécifiques sur chaque chemin qui causent
les pertes de charge les plus importantes.

Fonctionnalités:
- Détection des conduites goulots d'étranglement (diamètre insuffisant)
- Calcul des pertes de charge par segment
- Identification des conduites à forte rugosité
- Recommandations de remplacement/renforcement
"""

from __future__ import annotations

from typing import Dict, List, Any, Optional
import math

from core.epanet_interface import charger_reseau, lancer_simulation
from core.inp_parser import parse_inp_file
from core.performance_curves import _build_topology_with_lengths
from core.trajet_eau import Trajets


def analyze_critical_hydraulic_paths(
    inp_path: str,
    pressure_results: Dict[str, List[float]],
    critical_nodes: List[str],
    sources: List[str],
    time_hours: List[float],
    velocity_results: Optional[Dict[str, List[float]]] = None,
) -> Dict[str, Any]:
    """
    Analyse les chemins hydrauliques critiques et identifie les conduites limitantes.
    
    Args:
        inp_path: Chemin vers le fichier .inp
        pressure_results: Résultats de pression par nœud {node_id: [pressures]} (peut être vide)
        critical_nodes: Liste des nœuds critiques à analyser
        sources: Liste des sources (réservoirs)
        time_hours: Liste des heures de simulation (peut être vide)
        velocity_results: Résultats de vitesse par lien {link_id: [vitesses]} ; absents, le calcul est relancé
    
    Returns:
        Dictionnaire avec analyse détaillée des chemins et conduites limitantes
    """
    import time
    t_total = time.time()
    print(f"[DEBUG] [hydraulic_path_analysis] Début analyse chemins critiques")
    print(f"[DEBUG]   inp: {inp_path}")
    print(f"[DEBUG]   critical_nodes: {len(critical_nodes)}, sources: {len(sources)}")
    print(f"[DEBUG]   pressure_results fourni: {bool(pressure_results)}, time_hours fourni: {bool(time_hours)}")
    
    t0 = time.time()
    wn = charger_reseau(inp_path)
    
    try:
        # Construction de la topologie avec métadonnées des conduites
        print(f"[DEBUG]   Construction topologie...")
        topo_adj, link_meta = _build_topology_with_lengths(wn)
        print(f"[DEBUG]   Topologie: {len(topo_adj)} nœuds, {len(link_meta)} liens")
        print(f"[DEBUG]   Sources présentes dans la topologie: {sum(1 for s in sources if str(s) in topo_adj)}/{len(sources)}")
        print(f"[DEBUG]   Nœuds critiques présents dans la topologie: {sum(1 for c in critical_nodes if str(c) in topo_adj)}/{len(critical_nodes)}")
        
        # Récupération des propriétés des conduites
        print(f"[DEBUG]   Extraction propriétés conduites...")
        pipe_properties = _extract_pipe_properties(wn, link_meta=link_meta)
        
        # Récupération des élévations
        print(f"[DEBUG]   Extraction élévations...")
        all_nodes = [str(x) for x in wn.getNodeNameID()]
        elevations = [float(x) for x in wn.getNodeElevations()]
        elev_by_node = {all_nodes[i]: elevations[i] for i in range(min(len(all_nodes), len(elevations)))}
        
    finally:
        wn.unload()
    print(f"[DEBUG]   Préparation réseau: {time.time()-t0:.1f}s")
    
    # Si pressure_results est vide, lancer une simulation rapide pour obtenir les données
    if not pressure_results or not time_hours or not velocity_results:
        print("[DEBUG] pressure_results vide, lancement simulation EPANET pour analyse chemins critiques...")
        print(f"[DEBUG]   pressure_results: {bool(pressure_results)}, time_hours: {bool(time_hours)}")
        try:
            wn_sim = charger_reseau(inp_path)
            try:
                import time
                t0 = time.time()
                sim_results = lancer_simulation(wn_sim)
                print(f"[DEBUG] Simulation EPANET terminée en {time.time()-t0:.1f}s")
                pressure_results = sim_results.get('node', {}).get('pressure_ts', {})
                velocity_results = sim_results.get('link', {}).get('velocity_ts', {})
                time_hours = sim_results.get('time', {}).get('hours', [])
                print(f"[DEBUG] Simulation OK: {len(pressure_results)} nœuds, {len(time_hours)} pas de temps")
            finally:
                wn_sim.unload()
        except Exception as e:
            print(f"[ERROR] Échec simulation pour analyse chemins: {e}")
            import traceback
            print(traceback.format_exc())
            return {}
    else:
        print(f"[DEBUG] Utilisation données cached: {len(pressure_results)} nœuds, {len(time_hours)} pas de temps")
    
    # Trajet réel de l'eau vers chaque nœud, à l'heure de sa pression la plus basse (ADR 0018, 0021)
    noeuds, liens, _ = parse_inp_file(str(inp_path))
    reseau = Trajets(noeuds, liens, {'time_hours': time_hours, 'node_pressure_ts': pressure_results, 'link_velocity_ts': velocity_results})
    critical_paths = {}
    print(f"[DEBUG] Début analyse de {len(critical_nodes)} nœuds critiques...")
    
    for i, critical_node in enumerate(critical_nodes):
        print(f"[DEBUG]   Analyse nœud {i+1}/{len(critical_nodes)}: {critical_node}")
        serie = pressure_results.get(critical_node)
        if not serie or critical_node not in reseau.noeuds or critical_node in sources:
            continue
        instant = min(range(len(serie)), key=lambda k: serie[k])
        trajet = reseau.trajet(critical_node, instant)
        if trajet is None:
            continue
 
        # Analyser le chemin
        try:
            path_analysis = _analyze_path_segments(
                path=[{'node': p['noeud'], 'link_in': p['lien']} for p in trajet['points']],
                instant=instant,
                link_meta=link_meta,
                pipe_properties=pipe_properties,
                pressure_results=pressure_results,
                elev_by_node=elev_by_node,
                velocity_results=velocity_results,
            )
        except Exception as exc:
            print(f"[WARN] Chemin critique ignoré (nœud {i+1}/{len(critical_nodes)}) : {exc}")
            continue
        
        critical_paths[critical_node] = {
            'source': trajet['source'],
            'hour': trajet['heure'],
            'target': critical_node,
            'path_length_m': path_analysis['total_length_m'],
            'total_head_loss_m': path_analysis['total_head_loss_m'],
            'segments': path_analysis['segments'],
            'other_critical_segments': path_analysis.get('other_critical_segments', []),
            'bottleneck_pipe': path_analysis['bottleneck_pipe'],
            'bottleneck_reason': path_analysis['bottleneck_reason'],
            'recommended_actions': path_analysis['recommended_actions'],
        }
    
    return critical_paths


def _extract_pipe_properties(wn, link_meta: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Dict[str, Any]]:
    """
    Extrait les propriétés des conduites (diamètre, rugosité, longueur).
    """
    pipe_props = {}
    
    try:
        link_ids = [str(x) for x in (wn.getLinkNameID() or [])]
        pipe_ids = {str(x) for x in (wn.getLinkPipeNameID() or [])}

        for idx, link_id in enumerate(link_ids, start=1):
            if link_id not in pipe_ids:
                continue

            diameter_value = 0.0
            length_m = float((link_meta or {}).get(link_id, {}).get('length', 0.0) or 0.0)
            roughness = 0.0

            try:
                diameter_value = float(wn.getLinkDiameter(idx))
                if not math.isfinite(diameter_value):
                    diameter_value = 0.0
            except Exception:
                diameter_value = 0.0

            try:
                raw_length = float(wn.getLinkLength(idx))
                if math.isfinite(raw_length) and raw_length > 0:
                    length_m = raw_length
            except Exception:
                pass

            try:
                roughness = float(wn.getLinkRoughnessCoeff(idx))
                if not math.isfinite(roughness):
                    roughness = 0.0
            except Exception:
                roughness = 0.0

            diameter_mm = diameter_value
            diameter_m = diameter_mm / 1000 if diameter_mm > 0 else 0.0

            pipe_props[link_id] = {
                'diameter_m': diameter_m,
                'diameter_mm': diameter_mm,
                'length_m': length_m,
                'roughness': roughness,
            }
    except Exception:
        pass
    
    return pipe_props


def _analyze_path_segments(
    path: List[Dict[str, Any]],
    link_meta: Dict[str, Dict[str, Any]],
    pipe_properties: Dict[str, Dict[str, Any]],
    pressure_results: Dict[str, List[float]],
    elev_by_node: Dict[str, float],
    instant: int,
    velocity_results: Optional[Dict[str, List[float]]] = None,
) -> Dict[str, Any]:
    """
    Analyse détaillée des segments d'un chemin hydraulique, à l'instant donné.
    """
    segments = []
    total_length_m = 0.0
    total_head_loss_m = 0.0
    
    bottleneck_pipe = None
    bottleneck_reason = None
    max_bottleneck_score = -1.0
    max_head_loss_seen = -1.0
    
    for idx in range(1, len(path)):
        prev_step = path[idx - 1]
        curr_step = path[idx]
        
        node_from = prev_step['node']
        node_to = curr_step['node']
        link_id = curr_step.get('link_in')
        
        if not link_id:
            continue
        
        pipe_props = pipe_properties.get(link_id, {})
        diameter_mm = pipe_props.get('diameter_mm', 0)
        length_m = pipe_props.get('length_m', 0) or float(link_meta.get(link_id, {}).get('length', 0.0) or 0.0)
        roughness = pipe_props.get('roughness', 0)
        
        total_length_m += length_m
        
        p_from = pressure_results.get(node_from, [0])[instant] if node_from in pressure_results else 0
        p_to = pressure_results.get(node_to, [0])[instant] if node_to in pressure_results else 0
        
        elev_from = elev_by_node.get(node_from, 0)
        elev_to = elev_by_node.get(node_to, 0)
        
        h_from = p_from + elev_from
        h_to = p_to + elev_to
        head_loss_m = max(0, h_from - h_to)
        
        total_head_loss_m += head_loss_m
        
        velocity = 0.0
        velocity_status = "normal"
        if velocity_results and link_id in velocity_results and instant < len(velocity_results[link_id]):
            velocity = velocity_results[link_id][instant]
            if velocity > 2.0:
                velocity_status = "excessive"
            elif velocity < 0.3:
                velocity_status = "stagnation"
            elif velocity > 1.5:
                velocity_status = "haute"
        
        bottleneck_score = _calculate_bottleneck_score(
            diameter_mm=diameter_mm,
            length_m=length_m,
            head_loss_m=head_loss_m,
            roughness=roughness,
            velocity=velocity,
            velocity_status=velocity_status,
        )
        
        if bottleneck_score > max_bottleneck_score:
            max_bottleneck_score = bottleneck_score
            max_head_loss_seen = head_loss_m
            bottleneck_pipe = link_id
            bottleneck_reason = _identify_bottleneck_reason(
                diameter_mm=diameter_mm,
                length_m=length_m,
                head_loss_m=head_loss_m,
                roughness=roughness,
                velocity=velocity,
                velocity_status=velocity_status,
            )
        elif bottleneck_score == max_bottleneck_score and head_loss_m > max_head_loss_seen:
            max_head_loss_seen = head_loss_m
            bottleneck_pipe = link_id
            bottleneck_reason = _identify_bottleneck_reason(
                diameter_mm=diameter_mm,
                length_m=length_m,
                head_loss_m=head_loss_m,
                roughness=roughness,
                velocity=velocity,
                velocity_status=velocity_status,
            )
        
        segments.append({
            'pipe_id': link_id,
            'node_from': node_from,
            'node_to': node_to,
            'diameter_mm': diameter_mm,
            'length_m': length_m,
            'roughness': roughness,
            'head_loss_m': head_loss_m,
            'head_loss_per_km': (head_loss_m / (length_m / 1000)) if length_m > 0 else 0,
            'velocity_m_s': velocity,
            'velocity_status': velocity_status,
            'bottleneck_score': bottleneck_score,
        })
    
    other_critical_segments = [
        s for s in segments
        if s.get('bottleneck_score', 0) > 5.0 and s.get('pipe_id') != bottleneck_pipe
    ]
    other_critical_segments.sort(key=lambda s: s.get('bottleneck_score', 0), reverse=True)

    # Génération des recommandations
    recommended_actions = _generate_recommendations(
        bottleneck_pipe=bottleneck_pipe,
        bottleneck_reason=bottleneck_reason,
        segments=segments,
        pipe_properties=pipe_properties,
    )
    
    return {
        'total_length_m': total_length_m,
        'total_head_loss_m': total_head_loss_m,
        'segments': segments,
        'other_critical_segments': other_critical_segments,
        'bottleneck_pipe': bottleneck_pipe,
        'bottleneck_reason': bottleneck_reason,
        'recommended_actions': recommended_actions,
    }


def _calculate_bottleneck_score(
    diameter_mm: float,
    length_m: float,
    head_loss_m: float,
    roughness: float,
    velocity: float = 0.0,
    velocity_status: str = "normal",
) -> float:
    """
    Calcule un score de goulot d'étranglement pour une conduite.
    
    Score élevé = conduite très limitante
    Critères:
    - Perte de charge élevée (40%)
    - Diamètre faible (30%)
    - Longueur importante (20%)
    - Rugosité élevée (10%)
    - Vitesse anormale (bonus 10%)
    """
    score = 0.0
    
    if length_m > 0:
        loss_per_km = head_loss_m / (length_m / 1000)
        score += loss_per_km * 0.4
    
    if diameter_mm > 0:
        diameter_penalty = max(0, (200 - diameter_mm) / 200) * 15
        score += diameter_penalty * 0.3
    
    if length_m > 500:
        length_factor = min(length_m / 5000, 1.0) * 10
        score += length_factor * 0.2
    
    if roughness > 100:
        roughness_factor = min(roughness / 150, 1.0) * 5
        score += roughness_factor * 0.1
    
    if velocity_status == "excessive":
        score += 3.0
    elif velocity_status == "stagnation":
        score += 2.0
    elif velocity_status == "haute":
        score += 1.0
    
    return score


def _identify_bottleneck_reason(
    diameter_mm: float,
    length_m: float,
    head_loss_m: float,
    roughness: float,
    velocity: float = 0.0,
    velocity_status: str = "normal",
) -> str:
    """Identifie la raison principale du goulot d'étranglement."""
    reasons = []
    
    if diameter_mm > 0 and diameter_mm < 100:
        reasons.append(f"Diamètre très faible (DN{round(diameter_mm)})")
    elif diameter_mm > 0 and diameter_mm < 150:
        reasons.append(f"Diamètre insuffisant (DN{round(diameter_mm)})")
    
    if length_m > 0:
        loss_per_km = head_loss_m / (length_m / 1000)
        if loss_per_km > 10:
            reasons.append(f"Perte de charge excessive ({loss_per_km:.1f} m/km)")
        elif loss_per_km > 5:
            reasons.append(f"Perte de charge élevée ({loss_per_km:.1f} m/km)")
    
    if roughness > 130:
        reasons.append(f"Rugosité très élevée (C={roughness:.0f})")
    elif roughness > 110:
        reasons.append(f"Rugosité élevée (C={roughness:.0f})")
    
    if velocity_status == "excessive":
        reasons.append(f"Vitesse excessive ({velocity:.2f} m/s)")
    elif velocity_status == "stagnation":
        reasons.append(f"Vitesse stagnation ({velocity:.2f} m/s)")
    elif velocity_status == "haute":
        reasons.append(f"Vitesse élevée ({velocity:.2f} m/s)")
    
    if length_m > 2000:
        reasons.append(f"Conduite très longue ({length_m/1000:.2f} km)")
    elif length_m > 1000:
        reasons.append(f"Conduite longue ({length_m/1000:.2f} km)")
    
    if reasons:
        return " + ".join(reasons)
    if head_loss_m > 0:
        return f"Perte de charge localisée observée ({head_loss_m:.2f} m)"
    return "Conduite limitante"


def _generate_recommendations(
    bottleneck_pipe: Optional[str],
    bottleneck_reason: Optional[str],
    segments: List[Dict[str, Any]],
    pipe_properties: Dict[str, Dict[str, Any]],
) -> List[str]:
    """
    Génère des recommandations d'actions pour améliorer le chemin hydraulique.
    """
    recommendations = []
    
    if not bottleneck_pipe:
        return ["Aucune conduite limitante identifiée sur ce chemin."]
    
    # Récupération des propriétés du goulot
    bottleneck_props = pipe_properties.get(bottleneck_pipe, {})
    current_diameter_mm = bottleneck_props.get('diameter_mm', 0)
    length_m = bottleneck_props.get('length_m', 0)
    
    # Recommandation de remplacement de diamètre
    if current_diameter_mm > 0 and current_diameter_mm < 200:
        # Proposer un diamètre 1.5x supérieur
        recommended_diameter = int(current_diameter_mm * 1.5)
        # Arrondir au DN standard le plus proche
        standard_dns = [100, 125, 150, 200, 250, 300, 400, 500, 600]
        recommended_dn = min(standard_dns, key=lambda x: abs(x - recommended_diameter))
        
        recommendations.append(
            f"Remplacer la conduite {bottleneck_pipe} (DN{round(current_diameter_mm)}) "
            f"par DN{recommended_dn} sur {length_m:.0f}m"
        )
    
    # Recommandation de nettoyage/réhabilitation si rugosité élevée
    roughness = bottleneck_props.get('roughness', 0)
    if roughness > 110:
        recommendations.append(
            f"Nettoyer/réhabiliter la conduite {bottleneck_pipe} "
            f"(rugosité élevée C={roughness:.0f})"
        )
    
    # Recommandation de by-pass si conduite très longue
    if length_m > 1500:
        recommendations.append(
            f"Étudier un by-pass pour court-circuiter la conduite {bottleneck_pipe} "
            f"({length_m/1000:.2f} km)"
        )
    
    bottleneck_segment = next((s for s in segments if s['pipe_id'] == bottleneck_pipe), None)
    if bottleneck_segment:
        vel = bottleneck_segment.get('velocity_m_s', 0)
        vel_status = bottleneck_segment.get('velocity_status', 'normal')
        if vel_status == "excessive":
            recommendations.append(
                f"Réduire la vitesse dans {bottleneck_pipe} (actuellement {vel:.2f} m/s > 2.0 m/s)"
            )
        elif vel_status == "stagnation":
            recommendations.append(
                f"Surveiller la qualité de l'eau dans {bottleneck_pipe} (vitesse stagnation: {vel:.2f} m/s)"
            )
    
    critical_segments = [s for s in segments if s.get('bottleneck_score', 0) > 5.0 and s.get('pipe_id') != bottleneck_pipe]
    if critical_segments:
        critical_segments.sort(key=lambda s: s.get('bottleneck_score', 0), reverse=True)
        recommendations.append(
            f"Surveiller également {len(critical_segments)} autre(s) conduite(s) avec pertes de charge significatives :"
        )
        for s in critical_segments:
            dn_val = int(round(s.get('diameter_mm', 0)))
            length_val = round(s.get('length_m', 0))
            loss_val = s.get('head_loss_m', 0.0)
            loss_km = s.get('head_loss_per_km', 0.0)
            vel_val = s.get('velocity_m_s', 0.0)
            score_val = s.get('bottleneck_score', 0.0)
            recommendations.append(
                f"  • Conduite {s['pipe_id']} (DN{dn_val}, L={length_val}m) : "
                f"perte={loss_val:.2f}m ({loss_km:.1f} m/km), vitesse={vel_val:.2f} m/s [score={score_val:.1f}]"
            )
    
    return recommendations


def format_critical_paths_summary(critical_paths: Dict[str, Any]) -> List[str]:
    """
    Formate un résumé textuel des chemins critiques pour le rapport.
    """
    lines = []
    
    if not critical_paths:
        return ["Aucun chemin hydraulique critique identifié."]
    
    lines.append("=== ANALYSE DES CHEMINS HYDRAULIQUES CRITIQUES ===\n")
    
    for idx, (target_node, path_data) in enumerate(sorted(critical_paths.items()), start=1):
        source = path_data.get('source', 'Inconnu')
        total_loss = path_data.get('total_head_loss_m', 0)
        length_km = path_data.get('path_length_m', 0) / 1000
        bottleneck = path_data.get('bottleneck_pipe', 'Aucun')
        reason = path_data.get('bottleneck_reason', '')
        
        lines.append(f"\n{idx}. Chemin: {source} → {target_node}")
        if path_data.get('hour') is not None:
            lines.append(f"   Heure la plus défavorable: {path_data['hour']:.2f} h")
        lines.append(f"   Longueur totale: {length_km:.2f} km")
        lines.append(f"   Perte de charge totale: {total_loss:.2f} m")
        lines.append(f"   Conduite limitante: {bottleneck}")
        if reason:
            lines.append(f"   Raison: {reason}")
        
        # Recommandations
        actions = path_data.get('recommended_actions', [])
        if actions:
            lines.append("   Recommandations:")
            for action in actions:
                if action.startswith("  •"):
                    lines.append(f"   {action}")
                else:
                    lines.append(f"   - {action}")
    
    return lines
