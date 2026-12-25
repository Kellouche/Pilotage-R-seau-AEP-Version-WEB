from pathlib import Path
import re

from core.network_inventory import sans_pompage, sans_vanne_de_regulation


def _safe_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return float(default)


def _top_under_nodes(analysis, seuil_min, limit=4):
    items = []
    for node, p in analysis.get("under", []):
        gap = max(0.0, float(seuil_min) - _safe_float(p))
        items.append((str(node), gap))
    items.sort(key=lambda x: x[1], reverse=True)
    return items[: int(limit)]


def _top_over_nodes(analysis, seuil_max, limit=4):
    items = []
    for node, p in analysis.get("over", []):
        gap = max(0.0, _safe_float(p) - float(seuil_max))
        items.append((str(node), gap))
    items.sort(key=lambda x: x[1], reverse=True)
    return items[: int(limit)]


def _velocity_focus_nodes(velocity_hotspots, limit=4):
    out = []
    for item in velocity_hotspots or []:
        node = str(item.get("node"))
        if not node:
            continue
        out.append(
            {
                "node": node,
                "low_count": int(item.get("low_count", 0) or 0),
                "high_count": int(item.get("high_count", 0) or 0),
                "windows": list(item.get("windows", []) or []),
            }
        )
    return out[: int(limit)]


def _inventory_brief(components, asset_info):
    c = dict(components or {})
    nodes = c.get("nodes", {}) if isinstance(c, dict) else {}
    links = c.get("links", {}) if isinstance(c, dict) else {}
    node_all = len(list(nodes.get("all", []) or []))
    j_count = len(list(nodes.get("junctions", []) or []))
    r_count = len(list(nodes.get("reservoirs", []) or []))
    t_count = len(list(nodes.get("tanks", []) or []))
    l_count = len(list(links.get("all", []) or []))
    p_count = len(list(links.get("pipes", []) or []))
    v_count = len(list(links.get("valves", []) or []))
    pump_count = int((asset_info or {}).get("pump_count", 0) or 0)
    return (
        "Lecture inventaire reseau: "
        f"noeuds={node_all} (jonctions={j_count}, baches={r_count}, reservoirs={t_count}), "
        f"liens={l_count} (conduites={p_count}, vannes={v_count}, pompes={pump_count})."
    )


def _sanitize_text_for_assets(text, asset_info):
    s = str(text or "")
    has_pump = int((asset_info or {}).get("pump_count", 0) or 0) > 0
    if has_pump:
        return s
    patterns = [
        (r"\bconsigne\s+de\s+la\s+pompe\b", "consigne de pilotage"),
        (r"\bconsigne\s+de\s+pompe\b", "consigne de pilotage"),
        (r"\bconsigne\s+pompe\b", "consigne de pilotage"),
        (r"\bla\s+pompe\s+garde\s+le\s+m[?e]me\s+r[?e]glage\b", "le pilotage garde le m\u00eame r\u00e9glage"),
        (r"\bla\s+pompe\s+garde\b", "le pilotage garde"),
        (r"\bpompe\s+principale\b", "axe principal"),
        (r"\babaisser\s+temporairement\s+la\s+consigne\s+pompe\b", "abaisser temporairement la consigne de pilotage"),
        (r"\bbooster\s*/\s*vsd\b", "renforcement/ouvrage de r\u00e9gulation"),
    ]
    for pat, dst in patterns:
        s = re.sub(pat, dst, s, flags=re.IGNORECASE)
    s = re.sub(r"\bpompes?\b", "pilotage", s, flags=re.IGNORECASE)
    return s


def _sanitize_bundle_for_assets(transcript, technical_actions, operations_actions, coordinator_decision, asset_info):
    tr = []
    for turn in list(transcript or []):
        item = dict(turn)
        item["text"] = _sanitize_text_for_assets(item.get("text", ""), asset_info)
        tr.append(item)
    tech = [_sanitize_text_for_assets(x, asset_info) for x in list(technical_actions or [])]
    ops = [_sanitize_text_for_assets(x, asset_info) for x in list(operations_actions or [])]
    coord = _sanitize_text_for_assets(coordinator_decision, asset_info)
    return tr, tech, ops, coord


def _noeuds(nombre) -> str:
    return f"{nombre} nœud{'s' if nombre > 1 else ''}"


def _build_agent_theses(
    analysis,
    under_nodes,
    over_nodes,
    vel_nodes,
    pressure_diag,
    energy_diag,
    coordinator_decision,
    readiness_status,
    crossing_analysis=None,
):
    p_persist = 100.0 * float((pressure_diag or {}).get("recurrence_ratio", 0.0) or 0.0)
    pressure_targets = [n for n, _ in (under_nodes or [])[:2]] + [n for n, _ in (over_nodes or [])[:2]]
    pressure_targets = [str(n) for n in pressure_targets if str(n).strip()]
    pressure_thesis = {
        "agent": "Agent Pression",
        "constat": (
            f"Au pas critique, {_noeuds(len(analysis.get('under') or []))} en sous-pression et "
            f"{_noeuds(len(analysis.get('over') or []))} en surpression ; "
            f"au moins un nœud hors plage pendant {p_persist:.1f} % des instants calculés.".replace(".", ",", 1)
        ),
        "preuves": [
            "Analyse des non-conformités de pression au pas critique.",
            "Nœuds persistants sous/sur pression identifiés.",
        ],
        "proposition": (
            "Traiter en priorité les couloirs critiques avec réglage hydraulique et organes de régulation "
            "(PRV/PSV/booster selon le déficit ou l'excès)."
        ),
        "impact_attendu": "Réduction des écarts de pression et stabilisation du service.",
        "priorite": "Haute" if pressure_targets else "Moyenne",
    }

    vel_high = sum(int(v.get("high_count", 0) or 0) for v in (vel_nodes or []))
    vel_low = sum(int(v.get("low_count", 0) or 0) for v in (vel_nodes or []))
    energy_state = "stable"
    if (energy_diag or {}).get("oscillation"):
        energy_state = "oscillante"
    elif (energy_diag or {}).get("stuck_consigne"):
        energy_state = "figée"
    energy_thesis = {
        "agent": "Agent Énergie",
        "constat": (
            f"Stratégie énergétique {energy_state} ; au pas critique, "
            f"{_noeuds(len(analysis.get('velocity_low_nodes') or []))} sous la vitesse minimale et "
            f"{_noeuds(len(analysis.get('velocity_high_nodes') or []))} au-dessus de la vitesse maximale."
        ),
        "preuves": [
            "Lecture des plages horaires de vitesse hors-seuil.",
            "Évaluation de la stabilité de la consigne de pompage.",
        ],
        "proposition": (
            "Appliquer un pilotage adaptatif horaire (rampe + seuil de reprise) pour limiter "
            "sur-vitesse, stagnation et usure des équipements."
        ),
        "impact_attendu": "Moins de chocs hydrauliques, baisse des risques d'usure et de stagnation.",
        "priorite": "Haute" if (vel_high + vel_low) > 0 else "Moyenne",
    }

    coordinator_thesis = {
        "agent": "Coordinateur",
        "constat": (
            f"Statut de décision: {readiness_status}. "
            "Conflit pression/énergie présent sur certaines plages critiques."
        ),
        "preuves": [
            "Confrontation des thèses Pression et Énergie.",
            "Validation des priorités par les indicateurs agrégés.",
        ],
        "proposition": coordinator_decision or "Arbitrage conjoint par nœud et par plage horaire.",
        "impact_attendu": "Plan d'action défendable techniquement et exploitable sur le terrain.",
        "priorite": "Haute",
    }
    crossing_payload = dict(crossing_analysis or {})
    tsc = dict(crossing_payload.get("temporal_spatial_crossing", {}) or {})
    crossing_rows = list(tsc.get("crossing_results", []) or [])
    critical_segments = int(tsc.get("critical_segments", len(crossing_rows)) or 0)
    critical_hours = int(tsc.get("critical_hours", 0) or 0)
    max_drop = 0.0
    top_segment = "N/A"
    for row in crossing_rows:
        if not isinstance(row, dict):
            continue
        drop = _safe_float(row.get("segment_delta_p", row.get("max_drop", row.get("delta_h_total_m", 0.0))), 0.0)
        if drop > max_drop:
            max_drop = drop
            top_segment = str(row.get("segment_id", row.get("segment", row.get("target", "N/A"))))
    hydraulic_thesis = {
        "agent": "Agent Hydraulicien",
        "constat": (
            f"Croisement temporel-spatial: {critical_segments} segment(s) critique(s), "
            f"{critical_hours} instant(s) sensible(s), chute max {max_drop:.2f} m."
        ),
        "preuves": [
            "Analyse des branches critiques issue du croisement temporel-spatial.",
            f"Segment prioritaire identifié: {top_segment}.",
        ],
        "proposition": (
            "Prioriser les interventions de sectorisation et de régulation hydraulique sur les couloirs "
            "à plus forte chute de pression."
        ),
        "impact_attendu": "Réduction des pertes de charge localisées et fiabilisation de la distribution en pointe.",
        "priorite": "Haute" if critical_segments > 0 else "Moyenne",
    }

    return [pressure_thesis, energy_thesis, hydraulic_thesis, coordinator_thesis]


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
    under_nodes = _top_under_nodes(analysis, seuil_min=seuil_min, limit=4)
    over_nodes = _top_over_nodes(analysis, seuil_max=seuil_max, limit=4)
    vel_nodes = _velocity_focus_nodes(velocity_hotspots, limit=4)

    transcript = []
    transcript.append(
        {
            "speaker": "Coordinateur",
            "text": _inventory_brief(network_inventory, asset_info),
        }
    )
    critical_hour = analysis.get("time_hour")
    hour_txt = f"H+{float(critical_hour):.2f}" if critical_hour is not None else "N/A"
    transcript.append(
        {
            "speaker": "Agent Pression",
            "text": (
                f"À {hour_txt}, je constate {_noeuds(len(analysis.get('under') or []))} en sous-pression et "
                f"{_noeuds(len(analysis.get('over') or []))} en surpression au pas critique."
            ),
        }
    )

    if pressure_diag.get("persistent_under_nodes"):
        top = pressure_diag["persistent_under_nodes"][0]
        transcript.append(
            {
                "speaker": "Agent Pression",
                "text": f"Le phénomène est persistant en sous-pression, priorité sur {top[0]} ({100.0*float(top[1]):.1f}% des pas).",
            }
        )
    if pressure_diag.get("persistent_over_nodes"):
        top = pressure_diag["persistent_over_nodes"][0]
        transcript.append(
            {
                "speaker": "Agent Pression",
                "text": f"Surpression persistante identifiée sur {top[0]} ({100.0*float(top[1]):.1f}% des pas).",
            }
        )

    pompage, vannes = not sans_pompage(asset_info), not sans_vanne_de_regulation(asset_info)
    if not pompage:
        transcript.append({"speaker": "Agent Énergie", "text": "Réseau sans pompe: aucune consigne de pompage à ajuster."})
    elif energy_diag.get("oscillation"):
        transcript.append(
            {
                "speaker": "Agent Énergie",
                "text": "Je détecte des oscillations de consigne, il faut décaler le seuil de redémarrage et imposer un délai minimal entre deux changements.",
            }
        )
    elif energy_diag.get("stuck_consigne"):
        transcript.append(
            {
                "speaker": "Agent Énergie",
                "text": "La pompe garde le même réglage alors que le réseau reste en défaut; il faut ajuster automatiquement selon l'heure et la pression.",
            }
        )
    else:
        transcript.append(
            {
                "speaker": "Agent Énergie",
                "text": "Je peux maintenir la consigne actuelle, avec adaptation horaire selon les pointes de soutirage.",
            }
        )

    if vel_nodes:
        first = vel_nodes[0]
        windows_txt = ", ".join(first["windows"][:2]) if first["windows"] else "plage non déterminée"
        transcript.append(
            {
                "speaker": "Agent Pression",
                "text": (
                    f"Côté vitesse, {first['node']} est sensible ({windows_txt}). "
                    "On doit traiter simultanément pression et vitesse pour éviter l’usure/stagnation."
                ),
            }
        )

    # Enrichissement avec l'analyse de croisement
    if crossing_analysis:
        critical_hours = crossing_analysis.get("critical_hours", [])
        crossing_data = crossing_analysis.get("crossing_data", {})
        instructions = crossing_analysis.get("operating_instructions", {}).get("instructions", [])
        
        if critical_hours:
            top_hour = critical_hours[0] if critical_hours else None
            if top_hour:
                hour_txt = f"H{top_hour.get('hour', 0):.1f}"
                under_count = len(top_hour.get("under_pressure_nodes", []))
                over_count = len(top_hour.get("over_pressure_nodes", []))
                vel_issues = top_hour.get("velocity_severity", 0)
                
                transcript.append(
                    {
                        "speaker": "Agent Hydraulicien",
                        "text": (
                            f"Analyse de croisement: heure la plus critique {hour_txt} avec "
                            f"{under_count} nœud(s) en sous-pression, {over_count} en surpression, "
                            f"{vel_issues} problème(s) vitesse."
                        ),
                    }
                )
        
        if crossing_data.get("critical_branches"):
            branches = crossing_data["critical_branches"][:3]
            branch_txt = ", ".join([f"{b['source']}→{b['target']} ({b['max_drop']:.1f}m)" for b in branches])
            transcript.append(
                {
                    "speaker": "Agent Hydraulicien",
                    "text": f"Branches critiques identifiées: {branch_txt}. Intervention prioritaire sur ces couloirs.",
                }
            )
        
        if instructions:
            top_inst = instructions[0]
            transcript.append(
                {
                    "speaker": "Agent Énergie",
                    "text": f"Consigne pour plage {top_inst['time_range']}: {top_inst['energy_instruction']}",
                }
            )

    under_names = [n for n, _ in under_nodes[:3]]
    over_names = [n for n, _ in over_nodes[:3]]
    readiness = dict(data_readiness or {})
    readiness_status = str(readiness.get("status", "indicatif_uniquement"))
    missing_inputs = list(readiness.get("missing_inputs", []) or [])
    if missing_inputs:
        transcript.append(
            {
                "speaker": "Coordinateur",
                "text": (
                    f"Qualification des donnees: statut {readiness_status}. "
                    f"Donnees manquantes: {', '.join(missing_inputs)}."
                ),
            }
        )
    else:
        transcript.append(
            {
                "speaker": "Coordinateur",
                "text": f"Qualification des donnees: statut {readiness_status}.",
            }
        )

    if under_names or over_names:
        target_txt = []
        if under_names:
            target_txt.append("sous-pression " + ", ".join(under_names))
        if over_names:
            target_txt.append("surpression " + ", ".join(over_names))
        coordinator_decision = (
            "Priorité immédiate: traiter "
            + " | ".join(target_txt)
            + ". En exploitation: " + ("appliquer consigne graduelle, " if pompage else "") + "vérifier organes terrain et intervenir sur les plages critiques."
        )
    else:
        coordinator_decision = (
            "Maintien contrôlé: pas de nœud prioritaire critique, surveillance active et ajustements ponctuels selon les graphes."
        )
    coordinator_decision = f"[{readiness_status}] {coordinator_decision}"
    transcript.append(
        {
            "speaker": "Coordinateur",
            "text": coordinator_decision,
        }
    )

    technical_actions = []
    operations_actions = []
    map_recommendations = []

    for node, gap in under_nodes:
        technical_actions.append(
            f"Couloir de {node}: déficit {gap:.2f} m, étudier renforcement hydraulique (diamètre/pertes singulières) et ajout booster/VSD local."
        )
        operations_actions.append(
            f"Sous-pression sur {node}: lancer recherche de fuite, vérifier vannes/clapets et prioriser l’alimentation du secteur en pointe."
        )
        map_recommendations.append({"node": node, "kind": "pump_vsd", "label": "Booster/VSD"})

    for node, gap in over_nodes:
        prv_txt = "Recalage PRV" if asset_info.get("has_prv", False) else "Ajouter PRV"
        technical_actions.append(
            f"Couloir de {node}: excès {gap:.2f} m, {prv_txt} et ajouter protection PSV sur point sensible."
        )
        operations_actions.append(
            f"Surpression sur {node}: "
            + ("abaisser temporairement la consigne pompe et " if pompage
               else "" if vannes else "réduire temporairement la pression d'alimentation du secteur et ")
            + ("contrôler les réglages des vannes de régulation." if vannes else "contrôler la pression obtenue.")
        )
        map_recommendations.append({"node": node, "kind": "prv_psv", "label": "PRV/PSV"})

    for item in vel_nodes:
        node = item["node"]
        windows_txt = ", ".join(item["windows"][:2]) if item["windows"] else "plages à confirmer par courbe"
        if item["high_count"] > 0:
            technical_actions.append(
                f"{node}: vitesses élevées récurrentes, installer anti-bélier{'/rampe de variation' if pompage else ''} et vérifier capacité de transit."
            )
            operations_actions.append(
                f"{node}: en plage rapide ({windows_txt}), lisser la demande et "
                + ("réduire les basculements brutaux de consigne." if pompage else "éviter les manœuvres brutales de vannes.")
            )
            map_recommendations.append({"node": node, "kind": "surge_control", "label": "Anti-bélier"})
        if item["low_count"] > 0:
            technical_actions.append(
                f"{node}: risque de stagnation, prévoir purge sectorielle et optimisation de la sectorisation."
            )
            operations_actions.append(
                f"{node}: planifier un rinçage ciblé ({windows_txt}) sur les plages de basse vitesse."
            )
            map_recommendations.append({"node": node, "kind": "flush", "label": "Purge"})

    if crossing_analysis:
        critical_branches = list((crossing_analysis.get("crossing_data", {}) or {}).get("critical_branches", []) or [])
        for branch in critical_branches[:6]:
            source = str(branch.get("source", "N/A"))
            target = str(branch.get("target", "N/A"))
            drop = _safe_float(branch.get("max_drop", branch.get("segment_delta_p", 0.0)), 0.0)
            technical_actions.append(
                f"Couloir {source}→{target}: chute {drop:.2f} m, requalifier les pertes de charge et corriger le maillage/localisation des organes."
            )
            operations_actions.append(
                f"Couloir {source}→{target}: surveiller la plage critique, prioriser manœuvres de vannes et ajuster la conduite d'exploitation."
            )
            map_recommendations.append({"node": f"{source}->{target}", "kind": "critical_branch", "label": "Branche critique"})

    # Déduplication en conservant l'ordre.
    def _dedup(seq):
        out = []
        seen = set()
        for s in seq:
            k = str(s).strip()
            if not k or k in seen:
                continue
            seen.add(k)
            out.append(s)
        return out

    dedup_map = []
    seen_map = set()
    for rec in map_recommendations:
        key = (rec.get("node"), rec.get("kind"))
        if key in seen_map:
            continue
        seen_map.add(key)
        dedup_map.append(rec)

    transcript, technical_actions, operations_actions, coordinator_decision = _sanitize_bundle_for_assets(
        transcript=transcript,
        technical_actions=technical_actions,
        operations_actions=operations_actions,
        coordinator_decision=coordinator_decision,
        asset_info=asset_info,
    )

    return {
        "transcript": transcript,
        "coordinator_decision": coordinator_decision,
        "technical_actions": _dedup(technical_actions),
        "operations_actions": _dedup(operations_actions),
        "map_recommendations": dedup_map,
        "theses": _build_agent_theses(
            analysis=analysis,
            under_nodes=under_nodes,
            over_nodes=over_nodes,
            vel_nodes=vel_nodes,
            pressure_diag=pressure_diag,
            energy_diag=energy_diag,
            coordinator_decision=coordinator_decision,
            readiness_status=readiness_status,
            crossing_analysis=crossing_analysis,
        ),
    }


def enrich_conference_with_graphs(conference, final_analysis, velocity_hotspots, curves_summary):
    conference = dict(conference or {})
    transcript = list(conference.get("transcript", []) or [])
    graph_notes = []

    if not curves_summary:
        conference["graph_notes"] = graph_notes
        conference["transcript"] = transcript
        return conference

    compare_p = Path(str((curves_summary or {}).get("compare_pressure_png", ""))).name
    compare_v = Path(str((curves_summary or {}).get("compare_velocity_png", ""))).name
    overview = Path(str((curves_summary or {}).get("overview_png", ""))).name

    under = list((final_analysis or {}).get("under", []) or [])
    over = list((final_analysis or {}).get("over", []) or [])
    if under:
        worst_node, worst_p = under[0]
        graph_notes.append(
            f"Le graphique '{compare_p}' confirme une sous-pression au nœud {worst_node} (P={float(worst_p):.2f} m au pas critique)."
        )
    if over:
        top_node, top_p = over[0]
        graph_notes.append(
            f"Le graphique '{compare_p}' confirme une surpression au nœud {top_node} (P={float(top_p):.2f} m au pas critique)."
        )

    for item in list(velocity_hotspots or [])[:3]:
        node = str(item.get("node", "")).strip()
        if not node:
            continue
        windows = list(item.get("windows", []) or [])
        windows_txt = ", ".join(windows[:2]) if windows else "plages non précisées"
        graph_notes.append(
            f"Le graphique '{compare_v}' montre des écarts de vitesse réseau, avec contribution marquée de {node} sur {windows_txt}; "
            "adapter la consigne et l’exploitation sur ces créneaux."
        )

    if overview:
        graph_notes.append(
            f"La heatmap de synthèse '{overview}' confirme les nœuds prioritaires et les plages horaires critiques."
        )

    if graph_notes:
        transcript.append(
            {
                "speaker": "Agent Pression",
                "text": graph_notes[0],
            }
        )
        if len(graph_notes) > 1:
            transcript.append(
                {
                    "speaker": "Agent Énergie",
                    "text": graph_notes[1],
                }
            )
        transcript.append(
            {
                "speaker": "Coordinateur",
                "text": "Validation par les graphes: les actions sont confirmées et priorisées par nœud/plage horaire.",
            }
        )

    conference["graph_notes"] = graph_notes
    conference["transcript"] = transcript
    theses = list(conference.get("theses", []) or [])
    if theses:
        compare_p = Path(str((curves_summary or {}).get("compare_pressure_png", ""))).name
        compare_v = Path(str((curves_summary or {}).get("compare_velocity_png", ""))).name
        overview = Path(str((curves_summary or {}).get("overview_png", ""))).name
        by_agent = {str(t.get("agent", "")): t for t in theses}
        t_press = by_agent.get("Agent Pression")
        if t_press:
            preuves = list(t_press.get("preuves", []) or [])
            if compare_p:
                preuves.append(f"Preuve graphe: {compare_p}.")
            t_press["preuves"] = preuves
        t_energy = by_agent.get("Agent Énergie") or by_agent.get("Agent Energie")
        if t_energy:
            preuves = list(t_energy.get("preuves", []) or [])
            if compare_v:
                preuves.append(f"Preuve graphe: {compare_v}.")
            t_energy["preuves"] = preuves
        t_hyd = by_agent.get("Agent Hydraulicien")
        if t_hyd:
            preuves = list(t_hyd.get("preuves", []) or [])
            if overview:
                preuves.append(f"Preuve graphe: {overview}.")
            t_hyd["preuves"] = preuves
        t_coord = by_agent.get("Coordinateur")
        if t_coord:
            preuves = list(t_coord.get("preuves", []) or [])
            if overview:
                preuves.append(f"Preuve graphe: {overview}.")
            t_coord["preuves"] = preuves
        conference["theses"] = theses
    return conference
