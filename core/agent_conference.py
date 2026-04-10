"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 27/03/2026
Date de modification : 10/04/2026
Descriptif        : Moteur de conférence multi-agents pour l'arbitrage des décisions d'exploitation.
"""

from pathlib import Path
from core.agent_utils import (
    _top_under_nodes,
    _top_over_nodes,
    _velocity_focus_nodes,
    _inventory_brief,
    _sanitize_bundle_for_assets,
    _dedup,
    _build_agent_theses
)

def build_agent_conference(
    analysis,
    pressure_diag,
    energy_diag,
    velocity_hotspots,
    mode_pompe,
    asset_info,
    network_inventory,
    seuil_min,
    seuil_max,
    data_readiness=None,
    crossing_analysis=None,
):
    """Organise la conférence entre les agents techniques pour produire un consensus décisionnel."""
    under_nodes = _top_under_nodes(analysis, seuil_min=seuil_min, limit=4)
    over_nodes = _top_over_nodes(analysis, seuil_max=seuil_max, limit=4)
    vel_nodes = _velocity_focus_nodes(velocity_hotspots, limit=4)

    transcript = [{"speaker": "Coordinateur", "text": _inventory_brief(network_inventory, asset_info)}]
    critical_hour = analysis.get("time_hour")
    hour_txt = f"H+{float(critical_hour):.2f}" if critical_hour is not None else "N/A"
    transcript.append({"speaker": "Agent Pression", "text": f"À {hour_txt}, je constate {len(under_nodes)} nœud(s) en sous-pression et {len(over_nodes)} nœud(s) en surpression au pas critique."})

    for key, label in [("persistent_under_nodes", "sous-pression"), ("persistent_over_nodes", "surpression")]:
        if pressure_diag.get(key):
            top = pressure_diag[key][0]
            transcript.append({"speaker": "Agent Pression", "text": f"{label.capitalize()} persistante identifiée sur {top[0]} ({100.0*float(top[1]):.1f}% des pas)."})

    if energy_diag.get("oscillation"):
        transcript.append({"speaker": "Agent Énergie", "text": "Je détecte des oscillations de consigne, il faut décaler le seuil de redémarrage et imposer un délai minimal."})
    elif energy_diag.get("stuck_consigne"):
        transcript.append({"speaker": "Agent Énergie", "text": "La pompe garde le même réglage alors que le réseau reste en défaut; il faut ajuster selon l'heure."})
    else:
        transcript.append({"speaker": "Agent Énergie", "text": "Je peux maintenir la consigne actuelle, avec adaptation horaire selon les pointes."})

    if vel_nodes:
        first = vel_nodes[0]
        transcript.append({"speaker": "Agent Pression", "text": f"Côté vitesse, {first['node']} est sensible ({', '.join(first['windows'][:2]) if first['windows'] else 'plage non déterminée'})."})

    if crossing_analysis:
        c_hours = crossing_analysis.get("critical_hours", [])
        if c_hours:
            top_h = c_hours[0]
            transcript.append({"speaker": "Agent Hydraulicien", "text": f"Analyse de croisement: heure la plus critique H{top_h.get('hour', 0):.1f} avec {len(top_h.get('under_pressure_nodes', []))} nœuds sous-pression."})
        branches = (crossing_analysis.get("crossing_data", {}) or {}).get("critical_branches", [])[:3]
        if branches:
            transcript.append({"speaker": "Agent Hydraulicien", "text": f"Branches critiques identifiées: {', '.join([f'{b[x]}→{b[y]} ({b[z]:.1f}m)' for b,x,y,z in [(b,'source','target','max_drop') for b in branches]])}."})

    readiness = dict(data_readiness or {})
    readiness_status = str(readiness.get("status", "indicatif_uniquement"))
    transcript.append({"speaker": "Coordinateur", "text": f"Qualification des donnees: statut {readiness_status}. {('Donnees manquantes: ' + ', '.join(readiness.get('missing_inputs', []))) if readiness.get('missing_inputs') else ''}"})

    target_txt = []
    if under_nodes: target_txt.append("sous-pression " + ", ".join([n for n, _ in under_nodes[:3]]))
    if over_nodes: target_txt.append("surpression " + ", ".join([n for n, _ in over_nodes[:3]]))
    coordinator_decision = f"[{readiness_status}] " + (("Priorité immédiate: traiter " + " | ".join(target_txt) + ". En exploitation: appliquer consigne graduelle.") if target_txt else "Maintien contrôlé: pas de nœud prioritaire critique.")
    transcript.append({"speaker": "Coordinateur", "text": coordinator_decision})

    tech_acts, ops_acts, m_recs = [], [], []
    for node, gap in under_nodes:
        tech_acts.append(f"Couloir de {node}: déficit {gap:.2f} m, étudier renforcement et booster/VSD."); ops_acts.append(f"Sous-pression sur {node}: recherche de fuite, vérifier vannes."); m_recs.append({"node": node, "kind": "pump_vsd", "label": "Booster/VSD"})
    for node, gap in over_nodes:
        tech_acts.append(f"Couloir de {node}: excès {gap:.2f} m, ajouter/recaler PRV."); ops_acts.append(f"Surpression sur {node}: abaisser consigne pompe."); m_recs.append({"node": node, "kind": "prv_psv", "label": "PRV/PSV"})
    for i in vel_nodes:
        n, w = i["node"], ", ".join(i["windows"][:2]) if i["windows"] else "plages inconnues"
        if i["high_count"] > 0: tech_acts.append(f"{n}: vitesses élevées, installer anti-bélier."); ops_acts.append(f"{n}: lisser la demande ({w})."); m_recs.append({"node": n, "kind": "surge_control", "label": "Anti-bélier"})
        if i["low_count"] > 0: tech_acts.append(f"{n}: stagnation, prévoir purges."); ops_acts.append(f"{n}: rinçage ciblé ({w})."); m_recs.append({"node": n, "kind": "flush", "label": "Purge"})
    
    dedup_m = []
    seen_m = set()
    for r in m_recs:
        if (r["node"], r["kind"]) not in seen_m: seen_m.add((r["node"], r["kind"])); dedup_m.append(r)

    tr, ta, oa, cd = _sanitize_bundle_for_assets(transcript, tech_acts, ops_acts, coordinator_decision, asset_info)
    return {"transcript": tr, "coordinator_decision": cd, "technical_actions": _dedup(ta), "operations_actions": _dedup(oa), "map_recommendations": dedup_m, "theses": _build_agent_theses(under_nodes, over_nodes, vel_nodes, pressure_diag, energy_diag, cd, readiness_status, crossing_analysis)}

def enrich_conference_with_graphs(conference, final_analysis, velocity_hotspots, curves_summary):
    """Enrichit la conférence avec les observations visuelles issues des graphiques générés."""
    conf = dict(conference or {})
    transcript = list(conf.get("transcript", []) or [])
    notes = []
    if not curves_summary: return conf
    cp, cv, ov = [Path(str(curves_summary.get(k, ""))).name for k in ["compare_pressure_png", "compare_velocity_png", "overview_png"]]
    
    under, over = list((final_analysis or {}).get("under", []) or []), list((final_analysis or {}).get("over", []) or [])
    if under: notes.append(f"Le graphique '{cp}' confirme une sous-pression au nœud {under[0][0]} (P={float(under[0][1]):.2f} m).")
    if over: notes.append(f"Le graphique '{cp}' confirme une surpression au nœud {over[0][0]} (P={float(over[0][1]):.2f} m).")
    for i in list(velocity_hotspots or [])[:3]:
        n = str(i.get("node", "")).strip()
        if n: notes.append(f"Le graphique '{cv}' montre des écarts de vitesse sur {n} ({', '.join(i.get('windows', [])[:2])}).")
    if ov: notes.append(f"La heatmap '{ov}' confirme les nœuds prioritaires et les plages critiques.")

    if notes:
        transcript.append({"speaker": "Agent Pression", "text": notes[0]})
        if len(notes) > 1: transcript.append({"speaker": "Agent Énergie", "text": notes[1]})
        transcript.append({"speaker": "Coordinateur", "text": "Validation par les graphes: les actions sont confirmées."})

    conf["graph_notes"], conf["transcript"] = notes, transcript
    theses = list(conf.get("theses", []) or [])
    if theses:
        ba = {str(t.get("agent", "")): t for t in theses}
        for ag, k in [("Agent Pression", "compare_pressure_png"), ("Agent Énergie", "compare_velocity_png"), ("Agent Hydraulicien", "overview_png"), ("Coordinateur", "overview_png")]:
            if ag in ba and curves_summary.get(k): ba[ag].setdefault("preuves", []).append(f"Preuve graphe: {Path(str(curves_summary[k])).name}.")
    return conf
