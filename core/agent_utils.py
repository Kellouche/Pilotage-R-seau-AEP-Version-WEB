"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 27/03/2026
Date de modification : 10/04/2026
Descriptif        : Utilitaires pour la salle de conférence multi-agents (traitement de texte, inventaire).
"""

import re

def _safe_float(value, default=0.0):
    """Conversion sécurisée en float."""
    try: return float(value)
    except: return float(default)

def _top_under_nodes(analysis, seuil_min, limit=4):
    """Identifie les nœuds les plus critiques en sous-pression."""
    items = []
    for node, p in analysis.get("under", []):
        gap = max(0.0, float(seuil_min) - _safe_float(p))
        items.append((str(node), gap))
    items.sort(key=lambda x: x[1], reverse=True)
    return items[: int(limit)]

def _top_over_nodes(analysis, seuil_max, limit=4):
    """Identifie les nœuds les plus critiques en surpression."""
    items = []
    for node, p in analysis.get("over", []):
        gap = max(0.0, _safe_float(p) - float(seuil_max))
        items.append((str(node), gap))
    items.sort(key=lambda x: x[1], reverse=True)
    return items[: int(limit)]

def _velocity_focus_nodes(velocity_hotspots, limit=4):
    """Sélectionne les nœuds avec les anomalies de vitesse les plus marquées."""
    out = []
    for item in velocity_hotspots or []:
        node = str(item.get("node"))
        if not node: continue
        out.append({"node": node, "low_count": int(item.get("low_count", 0) or 0), "high_count": int(item.get("high_count", 0) or 0), "windows": list(item.get("windows", []) or [])})
    return out[: int(limit)]

def _inventory_brief(components, asset_info):
    """Génère un résumé textuel de l'inventaire du réseau."""
    c = dict(components or {})
    nodes, links = c.get("nodes", {}), c.get("links", {})
    node_all, j_count = len(list(nodes.get("all", []) or [])), len(list(nodes.get("junctions", []) or []))
    r_count, t_count = len(list(nodes.get("reservoirs", []) or [])), len(list(nodes.get("tanks", []) or []))
    l_count, p_count = len(list(links.get("all", []) or [])), len(list(links.get("pipes", []) or []))
    v_count, pump_count = len(list(links.get("valves", []) or [])), int((asset_info or {}).get("pump_count", 0) or 0)
    return f"Lecture inventaire reseau: noeuds={node_all} (jonctions={j_count}, baches={r_count}, reservoirs={t_count}), liens={l_count} (conduites={p_count}, vannes={v_count}, pompes={pump_count})."

def _sanitize_text_for_assets(text, asset_info):
    """Adapte le vocabulaire technique selon la présence ou non de pompes pilotables."""
    s = str(text or "")
    if int((asset_info or {}).get("pump_count", 0) or 0) > 0: return s
    patterns = [
        (r"\bconsigne\s+de\s+la\s+pompe\b", "consigne de pilotage"), (r"\bconsigne\s+de\s+pompe\b", "consigne de pilotage"),
        (r"\bconsigne\s+pompe\b", "consigne de pilotage"), (r"\bla\s+pompe\s+garde\s+le\s+m(?:e|ê)me\s+r(?:e|é)glage\b", "le pilotage garde le même réglage"),
        (r"\bla\s+pompe\s+garde\b", "le pilotage garde"), (r"\bpompe\s+principale\b", "axe principal"),
        (r"\babaisser\s+temporairement\s+la\s+consigne\s+pompe\b", "abaisser temporairement la consigne de pilotage"), (r"\bbooster\s*/\s*vsd\b", "renforcement/ouvrage de régulation"),
    ]
    for pat, dst in patterns: s = re.sub(pat, dst, s, flags=re.IGNORECASE)
    return re.sub(r"\bpompes?\b", "pilotage", s, flags=re.IGNORECASE)

def _sanitize_bundle_for_assets(transcript, technical_actions, operations_actions, coordinator_decision, asset_info):
    """Applique la désinfection terminologique sur l'ensemble des sorties de la conférence."""
    tr = []
    for turn in list(transcript or []):
        item = dict(turn); item["text"] = _sanitize_text_for_assets(item.get("text", ""), asset_info); tr.append(item)
    tech = [_sanitize_text_for_assets(x, asset_info) for x in list(technical_actions or [])]
    ops = [_sanitize_text_for_assets(x, asset_info) for x in list(operations_actions or [])]
    coord = _sanitize_text_for_assets(coordinator_decision, asset_info)
    return tr, tech, ops, coord

def _dedup(seq):
    """Déduplication de liste en préservant l'ordre."""
    out, seen = [], set()
    for s in seq:
        k = str(s).strip()
        if k and k not in seen: seen.add(k); out.append(s)
    return out

def _build_agent_theses(under_nodes, over_nodes, vel_nodes, pressure_diag, energy_diag, coordinator_decision, readiness_status, crossing_analysis=None):
    """Construit les thèses techniques argumentées pour chaque agent."""
    p_persist = 100.0 * float((pressure_diag or {}).get("recurrence_ratio", 0.0) or 0.0)
    p_targets = [str(n) for n in ([n for n, _ in (under_nodes or [])[:2]] + [n for n, _ in (over_nodes or [])[:2]]) if str(n).strip()]
    pressure_thesis = {
        "agent": "Agent Pression", "constat": f"Écart de pression observé: sous={len(under_nodes or [])}, sur={len(over_nodes or [])}, récurrence={p_persist:.1f}%.",
        "preuves": ["Analyse des non-conformités de pression au pas critique.", "Nœuds persistants sous/sur pression identifiés."],
        "proposition": "Traiter en priorité les couloirs critiques avec réglage hydraulique et organes de régulation (PRV/PSV/booster selon le déficit ou l'excès).",
        "impact_attendu": "Réduction des écarts de pression et stabilisation du service.", "priorite": "Haute" if p_targets else "Moyenne",
    }
    vel_h, vel_l = sum(int(v.get("high_count", 0) or 0) for v in (vel_nodes or [])), sum(int(v.get("low_count", 0) or 0) for v in (vel_nodes or []))
    energy_state = "oscillante" if (energy_diag or {}).get("oscillation") else ("figée" if (energy_diag or {}).get("stuck_consigne") else "stable")
    energy_thesis = {
        "agent": "Agent Énergie", "constat": f"Stratégie énergétique {energy_state}; anomalies vitesse détectées (basse={vel_l}, haute={vel_h}).",
        "preuves": ["Lecture des plages horaires de vitesse hors-seuil.", "Évaluation de la stabilité de la consigne de pompage."],
        "proposition": "Appliquer un pilotage adaptatif horaire (rampe + seuil de reprise) pour limiter sur-vitesse, stagnation et usure des équipements.",
        "impact_attendu": "Moins de chocs hydrauliques, baisse des risques d'usure et de stagnation.", "priorite": "Haute" if (vel_h + vel_l) > 0 else "Moyenne",
    }
    tsc = dict(dict(crossing_analysis or {}).get("temporal_spatial_crossing", {}) or {})
    rows = list(tsc.get("crossing_results", []) or [])
    m_drop, t_seg = 0.0, "N/A"
    for r in rows:
        d = _safe_float(r.get("segment_delta_p", r.get("max_drop", r.get("delta_h_total_m", 0.0))), 0.0)
        if d > m_drop: m_drop, t_seg = d, str(r.get("segment_id", r.get("segment", r.get("target", "N/A"))))
    hydraulic_thesis = {
        "agent": "Agent Hydraulicien", "constat": f"Croisement temporel-spatial: {int(tsc.get('critical_segments', 0) or 0)} segment(s) critique(s), {int(tsc.get('critical_hours', 0) or 0)} instant(s) sensible(s), chute max {m_drop:.2f} m.",
        "preuves": ["Analyse des branches critiques issue du croisement temporel-spatial.", f"Segment prioritaire identifié: {t_seg}."],
        "proposition": "Prioriser les interventions de sectorisation et de régulation hydraulique sur les couloirs à plus forte chute de pression.",
        "impact_attendu": "Réduction des pertes de charge localisées et fiabilisation de la distribution en pointe.", "priorite": "Haute" if int(tsc.get('critical_segments', 0) or 0) > 0 else "Moyenne",
    }
    coordinator_thesis = {
        "agent": "Coordinateur", "constat": f"Statut de décision: {readiness_status}. Conflit pression/énergie présent sur certaines plages critiques.",
        "preuves": ["Confrontation des thèses Pression et Énergie.", "Validation des priorités par les indicateurs agrégés."],
        "proposition": coordinator_decision or "Arbitrage conjoint par nœud et par plage horaire.", "impact_attendu": "Plan d'action défendable techniquement et exploitable sur le terrain.", "priorite": "Haute",
    }
    return [pressure_thesis, energy_thesis, hydraulic_thesis, coordinator_thesis]
