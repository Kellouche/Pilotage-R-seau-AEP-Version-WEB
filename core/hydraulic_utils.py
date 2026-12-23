"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 27/03/2026
Date de modification : 10/04/2026
Descriptif        : Utilitaires d'analyse hydraulique pour l'identification des goulots d'étranglement.
"""

import math
from typing import Dict, List, Any, Optional

def _extract_pipe_properties(wn, link_meta: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Dict[str, Any]]:
    """Extrait les propriétés physiques (diamètre, rugosité, longueur) des conduites du réseau."""
    pipe_props = {}
    try:
        link_ids, pipe_ids = [str(x) for x in (wn.getLinkNameID() or [])], {str(x) for x in (wn.getLinkPipeNameID() or [])}
        for idx, link_id in enumerate(link_ids, start=1):
            if link_id not in pipe_ids: continue
            try: d_mm = float(wn.getLinkDiameter(idx))
            except: d_mm = 0.0
            try: r_coeff = float(wn.getLinkRoughnessCoeff(idx))
            except: r_coeff = 0.0
            l_m = float((link_meta or {}).get(link_id, {}).get('length', 0.0) or 0.0)
            try:
                raw_l = float(wn.getLinkLength(idx))
                if math.isfinite(raw_l) and raw_l > 0: l_m = raw_l
            except: pass
            pipe_props[link_id] = {'diameter_m': d_mm/1000 if d_mm > 0 else 0.0, 'diameter_mm': d_mm, 'length_m': l_m, 'roughness': r_coeff}
    except: pass
    return pipe_props

def _calculate_bottleneck_score(diameter_mm: float, length_m: float, head_loss_m: float, roughness: float, velocity: float = 0.0, velocity_status: str = "normal") -> float:
    """Calcule un score de criticité (goulot d'étranglement) pour une conduite."""
    score = 0.0
    if length_m > 0: score += (head_loss_m / (length_m / 1000)) * 0.4
    if diameter_mm > 0: score += (max(0, (200 - diameter_mm) / 200) * 15) * 0.3
    if length_m > 500: score += (min(length_m / 5000, 1.0) * 10) * 0.2
    if roughness > 100: score += (min(roughness / 150, 1.0) * 5) * 0.1
    score += {"excessive": 3.0, "stagnation": 2.0, "haute": 1.0}.get(velocity_status, 0.0)
    return score

def _identify_bottleneck_reason(diameter_mm: float, length_m: float, head_loss_m: float, roughness: float, velocity: float = 0.0, velocity_status: str = "normal") -> str:
    """Détermine la cause technique identifiée d'un goulot d'étranglement."""
    reasons = []
    if 0 < diameter_mm < 100: reasons.append(f"Diamètre très faible (DN{round(diameter_mm)})")
    elif 100 <= diameter_mm < 150: reasons.append(f"Diamètre insuffisant (DN{round(diameter_mm)})")
    if length_m > 0:
        lpk = head_loss_m / (length_m / 1000)
        if lpk > 10: reasons.append(f"Perte de charge excessive ({lpk:.1f} m/km)")
        elif lpk > 5: reasons.append(f"Perte de charge élevée ({lpk:.1f} m/km)")
    if roughness > 130: reasons.append(f"Rugosité très élevée (C={roughness:.0f})")
    elif roughness > 110: reasons.append(f"Rugosité élevée (C={roughness:.0f})")
    if velocity_status in ("excessive", "stagnation", "haute"): reasons.append(f"Vitesse {velocity_status} ({velocity:.2f} m/s)")
    if length_m > 2000: reasons.append(f"Conduite très longue ({length_m/1000:.2f} km)")
    elif length_m > 1000: reasons.append(f"Conduite longue ({length_m/1000:.2f} km)")
    return " + ".join(reasons) if reasons else (f"Perte de charge localisée ({head_loss_m:.2f} m)" if head_loss_m > 0 else "Conduite limitante")

def _generate_recommendations(bottleneck_pipe, bottleneck_reason, segments, pipe_properties) -> List[str]:
    """Suggère des actions correctives pour supprimer les goulots d'étranglement hydrauliques."""
    recs = []
    if not bottleneck_pipe: return ["Aucune conduite limitante identifiée."]
    props = pipe_properties.get(bottleneck_pipe, {})
    d_mm, l_m = props.get('diameter_mm', 0), props.get('length_m', 0)
    if 0 < d_mm < 200:
        target_dn = min([100, 125, 150, 200, 250, 300, 400, 500, 600], key=lambda x: abs(x - int(d_mm * 1.5)))
        recs.append(f"Remplacer {bottleneck_pipe} (DN{round(d_mm)}) par DN{target_dn} sur {l_m:.0f}m")
    if props.get('roughness', 0) > 110: recs.append(f"Nettoyer/réhabiliter {bottleneck_pipe} (C={props['roughness']:.0f})")
    if l_m > 1500: recs.append(f"Étudier un by-pass pour {bottleneck_pipe} ({l_m/1000:.2f} km)")
    seg = next((s for s in segments if s['pipe_id'] == bottleneck_pipe), None)
    if seg and seg.get('velocity_status') in ("excessive", "stagnation"): recs.append(f"Ajuster la vitesse dans {bottleneck_pipe} ({seg['velocity_m_s']:.2f} m/s)")
    crit_count = len([s for s in segments if s['bottleneck_score'] > 5.0 and s['pipe_id'] != bottleneck_pipe])
    if crit_count: recs.append(f"Surveiller {crit_count} autre(s) conduite(s) critiques sur ce chemin.")
    return recs

def format_critical_paths_summary(critical_paths: Dict[str, Any]) -> List[str]:
    """Formate un résumé textuel clair des chemins critiques pour les rapports."""
    if not critical_paths: return ["Aucun chemin hydraulique critique identifié."]
    lines = ["=== ANALYSE DES CHEMINS HYDRAULIQUES CRITIQUES ===\n"]
    for idx, (target, data) in enumerate(sorted(critical_paths.items()), start=1):
        lines.append(f"\n{idx}. Chemin: {data.get('source', 'Inconnu')} → {target}")
        lines.append(f"   Longueur totale: {data.get('path_length_m', 0)/1000:.2f} km")
        lines.append(f"   Perte de charge totale: {data.get('total_head_loss_m', 0):.2f} m")
        lines.append(f"   Conduite limitante: {data.get('bottleneck_pipe', 'Aucun')}")
        if data.get('bottleneck_reason'): lines.append(f"   Raison: {data['bottleneck_reason']}")
        actions = data.get('recommended_actions', [])
        if actions:
            lines.append("   Recommandations:")
            for action in actions:
                if str(action).startswith("  •"):
                    lines.append(f"   {action}")
                else:
                    lines.append(f"   - {action}")
    return lines
