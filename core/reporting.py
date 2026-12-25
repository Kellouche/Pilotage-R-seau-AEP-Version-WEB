from datetime import datetime
from pathlib import Path
import re

from core.branding import AUTHOR_NAME, PROGRAM_NAME
from core.decision_readiness import INPUT_REQUIREMENTS, missing_inputs_user_lines
from core.network_inventory import sans_pompage

DEFAULT_TECH_LOG_PATH = "reports/logs/technique.log"
DEFAULT_EXPLOIT_LOG_PATH = "reports/logs/exploitation.log"
DEFAULT_DECISION_REPORT_PATH = "reports/rapports/decision_report.txt"


def _sanitize_text_for_assets(text, asset_info):
    s = str(text or "")
    has_pump = int((asset_info or {}).get("pump_count", 0) or 0) > 0
    if has_pump:
        return s
    patterns = [
        (r"\bconsigne\s+de\s+la\s+pompe\b", "consigne de pilotage"),
        (r"\bconsigne\s+de\s+pompe\b", "consigne de pilotage"),
        (r"\bconsigne\s+pompe\b", "consigne de pilotage"),
        (r"\bla\s+pompe\s+garde\s+le\s+m(?:e|ê)me\s+r(?:e|é)glage\b", "le pilotage garde le même réglage"),
        (r"\bla\s+pompe\s+garde\b", "le pilotage garde"),
        (r"\bpompe\s+principale\b", "axe principal"),
        (r"\babaisser\s+temporairement\s+la\s+consigne\s+pompe\b", "abaisser temporairement la consigne de pilotage"),
        (r"\bbooster\s*/\s*vsd\b", "renforcement/ouvrage de régulation"),
    ]
    for pat, dst in patterns:
        s = re.sub(pat, dst, s, flags=re.IGNORECASE)
    s = re.sub(r"\bpompes?\b", "pilotage", s, flags=re.IGNORECASE)
    return s


def _format_duree_h_mn(hours):
    h = max(0.0, float(hours or 0.0))
    total_min = int(round(h * 60.0))
    hh = total_min // 60
    mm = total_min % 60
    return f"{hh} h {mm:02d} mn"


def dated_report_path(path, date_value=None):
    base = Path(path)
    dt = date_value or datetime.now()
    stamp = dt.strftime("%Y-%m-%d")
    suffix = "".join(base.suffixes) or ".txt"
    stem = base.name[: -len(suffix)] if suffix and base.name.endswith(suffix) else base.stem
    if stem.endswith(f"_{stamp}"):
        return str(base)
    return str(base.with_name(f"{stem}_{stamp}{suffix}"))


def _profil_lisible(profil) -> str:
    """« MODELE » (ou rien) : aucun profil imposé, celui du fichier EPANET s'applique."""
    return "celui du modèle" if str(profil or "MODELE").upper() in {"MODELE", "NONE"} else str(profil)


def _basename_only(value):
    s = str(value or "").strip()
    if not s or s == "N/A":
        return "N/A"
    return Path(s).name


def _missing_inputs_bullets(readiness):
    missing = list((readiness or {}).get("missing_inputs", []) or [])
    if not missing:
        return ["- Non précisées"]
    lines = []
    for key in missing:
        meta = INPUT_REQUIREMENTS.get(key, {})
        label = str(meta.get("label", key))
        lines.append(f"- {label}")
    return lines


def _readiness_checks_lines(readiness):
    checks = dict((readiness or {}).get("checks", {}) or {})
    labels = {
        "pressure_timeseries_min_3_points": "Série temporelle de pression (au moins 3 points)",
        "inlet_flow_timeseries": "Série temporelle de débit entrant",
        "hourly_demand_pattern": "Profil horaire de demande",
        "releves_concordants": "Accord entre relevés et calcul",
    }
    lines = []
    for key in ["pressure_timeseries_min_3_points", "inlet_flow_timeseries", "hourly_demand_pattern", "releves_concordants"]:
        if key == "releves_concordants" and key not in checks:
            continue
        check = dict(checks.get(key, {}) or {})
        status = "OK" if bool(check.get("ok")) else "MANQUANT"
        detail = str(check.get("detail", "non renseigné")).strip() or "non renseigné"
        lines.append(f"- {labels.get(key, key)}: {status} ({detail})")
    return lines


def _non_conformity_kpis(items):
    rows = [x for x in (items or []) if int(x.get("steps", 0) or 0) > 0]
    if not rows:
        return {
            "max_node": "N/A",
            "max_rate": 0.0,
            "max_count": 0,
            "min_node": "N/A",
            "min_rate": 0.0,
            "min_count": 0,
            "mean_rate": 0.0,
        }
    ranked = sorted(rows, key=lambda x: float(x.get("rate_pct", 0.0)), reverse=True)
    max_item = ranked[0]
    min_item = sorted(rows, key=lambda x: float(x.get("rate_pct", 0.0)))[0]
    mean_rate = sum(float(x.get("rate_pct", 0.0)) for x in rows) / len(rows)
    return {
        "max_node": str(max_item.get("node", "N/A")),
        "max_rate": float(max_item.get("rate_pct", 0.0)),
        "max_count": int(max_item.get("non_ok_count", 0) or 0),
        "min_node": str(min_item.get("node", "N/A")),
        "min_rate": float(min_item.get("rate_pct", 0.0)),
        "min_count": int(min_item.get("non_ok_count", 0) or 0),
        "mean_rate": float(mean_rate),
    }


def write_non_conformity_listing_report(path, payload, threshold_pct=20.0):
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    th = float(threshold_pct)
    p_items = [x for x in (payload.get("node_non_conformity", []) or []) if float(x.get("rate_pct", 0.0)) >= th]
    v_items = [x for x in (payload.get("node_velocity_non_conformity", []) or []) if float(x.get("rate_pct", 0.0)) >= th]
    params_used = dict(payload.get("params_used", {}) or {})
    time_step_s = float(params_used.get("time_step_s", 0.0) or 0.0)
    if time_step_s > 0:
        time_step_label = f"{time_step_s:.0f} s ({time_step_s / 3600.0:.2f} h)"
    else:
        time_step_label = "INP (pas de temps du modèle)"

    lines = [
        "=" * 72,
        "Listing détaillé des non-conformités",
        f"Programme: {PROGRAM_NAME}",
        f"Auteur: {AUTHOR_NAME}",
        f"Réseau: {payload.get('inp', 'N/A')}",
        f"Seuil de listing: {th:.1f}%",
        "Paramètres appliqués:",
        f"- Profil: {_profil_lisible(params_used.get('profile'))}",
        f"- Scénario: {params_used.get('scenario_name', 'N/A')}",
        f"- Mode pompe: {params_used.get('mode_pompe', 'N/A')}",
        f"- Pression min/max: {params_used.get('seuil', 'N/A')} / {params_used.get('seuil_max', 'N/A')} m",
        f"- Vitesse min/max: {params_used.get('seuil_vitesse_min', 'N/A')} / {params_used.get('seuil_vitesse_max', 'N/A')} m/s",
        f"- Pas de temps: {time_step_label}",
        f"- Max tours: {params_used.get('max_rounds', 'N/A')}",
        "=" * 72,
        "Pression (nœuds au-dessus du seuil):",
    ]
    if p_items:
        for item in sorted(p_items, key=lambda x: float(x.get("rate_pct", 0.0)), reverse=True):
            lines.append(
                f"- {item['node']}: {float(item.get('rate_pct', 0.0)):.1f}% "
                f"({int(item.get('non_ok_count', 0) or 0)}/{int(item.get('steps', 0) or 0)}, "
                f"sous={int(item.get('under_count', 0) or 0)}, sur={int(item.get('over_count', 0) or 0)})"
            )
    else:
        lines.append("- Aucun nœud")
    lines.append("")
    lines.append("Vitesse (nœuds au-dessus du seuil):")
    if v_items:
        for item in sorted(v_items, key=lambda x: float(x.get("rate_pct", 0.0)), reverse=True):
            lines.append(
                f"- {item['node']}: {float(item.get('rate_pct', 0.0)):.1f}% "
                f"({int(item.get('non_ok_count', 0) or 0)}/{int(item.get('steps', 0) or 0)}, "
                f"stagnation={int(item.get('low_count', 0) or 0)}, usure={int(item.get('high_count', 0) or 0)})"
            )
    else:
        lines.append("- Aucun nœud")
    lines.append("")
    with out_path.open("w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    return str(out_path)


def actions_techniques(
    analysis,
    warnings_case,
    mode_pompe,
    pressure_diag=None,
    energy_diag=None,
    asset_info=None,
):
    pressure_diag = pressure_diag or {}
    energy_diag = energy_diag or {}
    asset_info = asset_info or {}
    actions = []

    # Aucun conseil sur un ouvrage que le réseau n'a pas (ADR 0026).
    pompage = not sans_pompage(asset_info)
    recurrent_pressure = bool(pressure_diag.get("recurrence"))
    recurrent_energy = bool(energy_diag.get("recurrence"))
    persistent_under = pressure_diag.get("persistent_under_nodes", [])
    persistent_over = pressure_diag.get("persistent_over_nodes", [])
    persistent_low_v = energy_diag.get("persistent_low_velocity_nodes", [])
    persistent_high_v = energy_diag.get("persistent_high_velocity_nodes", [])

    if recurrent_pressure and persistent_under:
        top_node = persistent_under[0][0]
        actions.append(
            f"Agent Pression: sous-pression récurrente sur {top_node}; vérifier le "
            "dimensionnement de l'axe amont et étudier un renforcement (diamètre, conduite parallèle)."
        )
        if pompage and mode_pompe == "onoff":
            actions.append(
                "Agent Énergie: pilotage ON/OFF insuffisant en régime persistant; "
                "proposer l'ajout d'un variateur de vitesse sur la pompe principale."
            )
        elif pompage:
            actions.append(
                "Agent Énergie: variateur insuffisant en régime persistant; vérifier la réserve de "
                "la courbe H-Q ou étudier une pompe de reprise en tête de zone."
            )
        actions.append(
            "Agent Pression: prévoir clapet anti-retour et instrumentation (pression amont/aval) "
            "sur l'axe sous-pression pour sécuriser l'exploitation."
        )

    if recurrent_pressure and persistent_over:
        top_node = persistent_over[0][0]
        if not asset_info.get("has_prv", False):
            actions.append(
                f"Agent Pression: surpression récurrente sur {top_node}; proposer l'installation "
                "d'une vanne PRV sur la branche concernée."
            )
        else:
            actions.append(
                f"Agent Pression: surpression récurrente sur {top_node}; recalibrer les consignes "
                "des PRV existantes et ajouter une redondance PRV sur les branches les plus critiques."
            )
        if not asset_info.get("has_psv", False):
            actions.append(
                "Agent Pression: envisager une PSV en protection ponctuelle des points hauts sensibles."
            )
        if pompage:
            actions.append(
                "Agent Énergie: réduire la charge en tête par consigne pompe plus conservative et "
                "mise en place d'un pilotage par pression cible."
            )

    if pompage and energy_diag.get("stuck_consigne"):
        actions.append(
            "Agent Énergie: la pompe garde le même réglage alors que le réseau reste en défaut; "
            "passer à un réglage automatique selon l'heure, la pression et le niveau des réservoirs."
        )
    if pompage and energy_diag.get("oscillation"):
        actions.append(
            "Agent Énergie: oscillations de consigne détectées; décaler le seuil de redémarrage et imposer "
            "un délai minimal entre deux changements pour stabiliser le pilotage."
        )
    if pompage and energy_diag.get("capacity_warning"):
        actions.append(
            "Agent Énergie: alerte de capacité H-Q; réviser le point de fonctionnement et étudier "
            "un second groupe de pompage en parallèle pour la pointe."
        )

    if persistent_low_v:
        top_node = persistent_low_v[0][0]
        actions.append(
            f"Agent Pression: stagnation récurrente (vitesse faible) autour de {top_node}; "
            "prévoir purge sectorielle et optimisation de la sectorisation pour augmenter le renouvellement."
        )
        actions.append(
            "Agent Énergie: programmer des séquences courtes de débit fort (rinçage du secteur) "
            "en heures creuses, sans dépasser les seuils de surpression."
        )
    if persistent_high_v:
        top_node = persistent_high_v[0][0]
        actions.append(
            f"Agent Pression: vitesses élevées récurrentes vers {top_node}; "
            "vérifier pertes de charge et étudier renforcement hydraulique (diamètre/branche parallèle)."
        )
        if pompage:
            actions.append(
                "Agent Énergie: limiter les pics (rampe de vitesse, lissage horaire, délai minimal entre changements) "
                "pour réduire usure et surconsommation."
            )

    warning_text = " ".join(warnings_case).lower()
    if "system hydraulically unbalanced" in warning_text:
        actions.append(
            "Agent Pression: déséquilibre hydraulique récurrent; vérifier connectivité, statut réel "
            "des organes et calibration des pertes singulières."
        )

    if not actions:
        actions.append(
            "Agents Pression/Énergie: pas de persistance majeure détectée; maintenir l'architecture "
            "actuelle et poursuivre la maintenance préventive."
        )

    return actions


def actions_exploitation(analysis, warnings_case, consigne, mode_pompe, seuil_min, seuil_max, sans_pompe=False, sans_vanne=False):
    """Consignes immédiates ; sans_pompe : réseau sans pompage, aucune consigne de vitesse ou de marche à y donner ;
    sans_vanne : modèle sans vanne de régulation, aucun réglage à y contrôler (ADR 0026)."""
    actions = []
    if mode_pompe == "onoff":
        consigne_txt = "MARCHE" if int(consigne) >= 1 else "ARRÊT"
    else:
        consigne_txt = f"vitesse {float(consigne):.2f}" if float(consigne) > 0 else "ARRÊT"

    if analysis["under"]:
        pompage = "" if sans_pompe else f"maintenir une consigne favorable ({consigne_txt}) et "
        actions.append(
            f"Sous-pression sur {analysis['min_node']}: {pompage}"
            "vérifier immédiatement les vannes/PRV/clapets sur la branche concernée."
        )
        actions.append(
            "Lancer un contrôle fuite prioritaire sur le secteur et réduire temporairement les usages non critiques."
        )
        actions.append(
            "Reconfigurer ponctuellement la sectorisation (basculement/isolement) pour soutenir la zone basse."
        )
    if analysis["over"]:
        actions.append(
            f"Surpression sur {analysis['max_node']}: "
            + ("réduire temporairement la pression d'alimentation du secteur selon procédure." if sans_pompe
               else f"réduire temporairement la consigne ({consigne_txt}) ou appliquer un arrêt temporaire selon procédure.")
        )
        actions.append(
            "Vérifier si une autre alimentation permet un basculement de secteur." if sans_vanne
            else "Vérifier le réglage des PRV et réaliser un basculement de secteur si une alternative d'alimentation existe."
        )
    if not analysis["under"] and not analysis["over"]:
        actions.append(
            f"Maintenir {'la conduite actuelle' if sans_pompe else f'la consigne {consigne_txt}'} et surveiller la plage "
            f"[{seuil_min:.0f}, {seuil_max:.0f}] m."
        )

    v_low_nodes = analysis.get("velocity_low_nodes", [])
    v_high_nodes = analysis.get("velocity_high_nodes", [])
    if v_low_nodes:
        top_vlow = v_low_nodes[0][0]
        actions.append(
            f"Stagnation instantanée sur {top_vlow}: lancer une purge ciblée et vérifier les organes de secteur."
        )
    if v_high_nodes:
        top_vhigh = v_high_nodes[0][0]
        actions.append(
            f"Vitesse élevée sur {top_vhigh}: réduire temporairement la sollicitation et "
            "surveiller les transitoires (usure/coup de bélier)."
        )

    warning_text = " ".join(warnings_case).lower()
    if "cannot deliver enough flow or head" in warning_text:
        actions.append(
            "Activer le mode pointe: limiter consommations non prioritaires et vérifier disponibilité des pompes."
        )
    if "system hydraulically unbalanced" in warning_text:
        actions.append("Faire une ronde vannes terrain (positions réelles) et corriger les écarts d'état.")
    return actions


def append_actions_log(path, section_title, round_id, verdict, actions, coordinator_note=None, dialogue=None, scenario_name=None):
    log_path = Path(path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        f"{PROGRAM_NAME} | Auteur: {AUTHOR_NAME}",
        f"[{timestamp}] {section_title}",
        f"Scénario: {scenario_name or 'non_precise'}",
        f"Itération retenue: {round_id}",
        f"Verdict: {verdict}",
        f"Coordinateur: {coordinator_note or 'N/A'}",
        "Actions:",
    ]
    lines.extend(f"- {action}" for action in actions)
    if dialogue:
        lines.append("Extraits de dialogue agents:")
        for turn in dialogue[:4]:
            speaker = str(turn.get("speaker", "Agent")).strip() or "Agent"
            text = str(turn.get("text", "")).strip()
            if text:
                lines.append(f"- {speaker}: {text}")
    lines.append("")
    with log_path.open("w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))


def append_decision_report(path, payload):
    report_path = Path(path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    timestamp = now.strftime("%Y-%m-%d %H:%M:%S")
    date_txt = now.strftime("%Y-%m-%d")
    hour_txt = now.strftime("%H:%M:%S")
    network_name = Path(str(payload.get("inp", "N/A"))).stem
    mode_pompe = str(payload.get("mode_pompe", "")).strip().lower()
    asset_info = dict(payload.get("asset_info", {}) or {})
    has_pump = int(asset_info.get("pump_count", 0) or 0) > 0
    consigne_raw = payload.get("consigne")
    if not has_pump:
        consigne_txt = "N/A (pilotage pompe non applicable)"
    elif mode_pompe == "speed" and consigne_raw != "ARRÊT":
        consigne_txt = f"{consigne_raw} (coefficient de vitesse pompe)"
    elif mode_pompe in ("onoff", "speed"):
        consigne_txt = f"{consigne_raw} (état de la pompe)"
    else:
        consigne_txt = str(consigne_raw)

    p_kpi = _non_conformity_kpis(payload.get("node_non_conformity", []))
    v_kpi = _non_conformity_kpis(payload.get("node_velocity_non_conformity", []))
    readiness = dict(payload.get("decision_data_readiness", {}) or {})
    pumping_context = dict(payload.get("pumping_context", {}) or {})
    decision_confidence = dict(payload.get("decision_confidence", {}) or {})
    inlet_ctx = dict(pumping_context.get("inlet_flow_context", {}) or {})
    inlet_bounds = dict((inlet_ctx.get("bounds", {}) or {}).get("global", {}) or {})
    decision_contradictions = dict(payload.get("decision_contradictions", {}) or {})
    traceable_actions = list(payload.get("traceable_actions", []) or [])
    actions_by_horizon = dict(payload.get("actions_by_horizon", {}) or {})
    readiness_missing_lines = _missing_inputs_bullets(readiness)
    readiness_checks_lines = _readiness_checks_lines(readiness)
    readiness_help = missing_inputs_user_lines(readiness)

    params_used = dict(payload.get("params_used", {}) or {})
    time_step_s = float(params_used.get("time_step_s", 0.0) or 0.0)
    if time_step_s > 0:
        time_step_label = f"{time_step_s:.0f} s ({time_step_s / 3600.0:.2f} h)"
    else:
        time_step_label = "INP (pas de temps du modèle)"

    lines = [
        "=" * 72,
        "Simulation Multi-Agents",
        f"Programme: {PROGRAM_NAME}",
        f"Auteur: {AUTHOR_NAME}",
        "Usage: Exploitation terrain et aide à la décision en conduite",
        f"Date: {date_txt}",
        f"Heure: {hour_txt}",
        f"Nom du réseau: {network_name}",
        f"Scénario: {payload.get('scenario_name', 'non_precise')}",
        "=" * 72,
        "Paramètres appliqués:",
        f"- Profil: {_profil_lisible(params_used.get('profile'))}",
        f"- Mode pompe: {params_used.get('mode_pompe', 'N/A')}",
        f"- Pression min/max: {params_used.get('seuil', 'N/A')} / {params_used.get('seuil_max', 'N/A')} m",
        f"- Vitesse min/max: {params_used.get('seuil_vitesse_min', 'N/A')} / {params_used.get('seuil_vitesse_max', 'N/A')} m/s",
        f"- Pas de temps: {time_step_label}",
        f"- Max tours: {params_used.get('max_rounds', 'N/A')}",
        f"- Seuils récurrence P/E/V: {params_used.get('seuil_recurrence_pression', 'N/A')} / {params_used.get('seuil_recurrence_energie', 'N/A')} / {params_used.get('seuil_recurrence_vitesse', 'N/A')}",
        f"- Comparatif: {params_used.get('comparatif_scope', 'N/A')}",
        f"- Courbes: {'ignorées' if params_used.get('skip_courbes') else 'générées'}",
        f"- Audit hydraulique: {'ignoré' if params_used.get('skip_audit_hydraulique') else 'effectué'}",
        "",
        f"[{timestamp}] Décision exploitant",
        f"Réseau: {payload['inp']}",
        f"Itération retenue: {payload['round']}",
        f"Verdict final: {payload['verdict']}",
        f"Verdict global: {payload.get('verdict_global', payload['verdict'])}",
        f"Consigne de la pompe dans le modèle: {consigne_txt}",
        f"Nœud focus: {payload['node_focus']} ({payload['focus_pressure']:.2f} m)",
        (
            f"Heure critique: H+{payload['time_hour']:.2f} h"
            if payload.get("time_hour") is not None
            else "Heure critique: N/A"
        ),
        (
            "Couverture simulation: "
            f"{payload.get('steps_total', 'N/A')} pas "
            f"(valides={payload.get('steps_valid', 'N/A')}, "
            f"invalides={payload.get('steps_invalid', 'N/A')}, "
            f"non conformes={payload.get('steps_non_ok', 'N/A')})"
        ),
        f"Procédure déclenchée: {'OUI' if payload.get('procedure_declenchee') else 'NON'}",
        (
            "Critère de déclenchement: "
            f"taux global={payload.get('recurrence_ratio_pct', 'N/A')}% "
            f"(seuil P>={payload.get('seuil_recurrence_pression_pct', 'N/A')}%, "
            f"E>={payload.get('seuil_recurrence_energie_pct', 'N/A')}%)"
        ),
        (
            "Statut qualification donnees: "
            f"{readiness.get('status', 'indicatif_uniquement')}"
        ),
        (
            "Contexte hydraulique: "
            f"{pumping_context.get('mode', 'inconnu')} "
            f"(pompage_modele_inp={'OUI' if pumping_context.get('has_pump_in_model') else 'NON'}, "
            f"pompage_documente_hors_modele={'OUI' if pumping_context.get('has_external_pumping') else 'NON'})"
        ),
        (
            "Disponibilité données pompage: "
            f"debit_entrant={'OK' if pumping_context.get('inlet_flow_available') else 'MANQUANT'}, "
            f"courbe_pompe={'OK' if pumping_context.get('pump_curve_available') else 'MANQUANT/N.A.'}"
        ),
        (
            "Données pompage manquantes: "
            + (", ".join(list(pumping_context.get('missing_inputs', []) or [])) if list(pumping_context.get('missing_inputs', []) or []) else "Aucune")
        ),
        (
            "Bornes métier débit entrant (m3/h): "
            f"min={inlet_bounds.get('min_m3_h', 'N/A')}, max={inlet_bounds.get('max_m3_h', 'N/A')}"
        ),
        (
            "Traçabilité débit entrant validé: "
            f"points_valides={inlet_ctx.get('valid_count', 0)}, "
            f"points_utilises={inlet_ctx.get('used_count', 0)}, "
            f"points_rejetes_hors_bornes={inlet_ctx.get('rejected_out_of_bounds', 0)}"
        ),
        "Chroniques et profils pris en compte:",
        *readiness_checks_lines,
        "Données minimales manquantes:",
        *readiness_missing_lines,
        (
            "Confiance décision multi-agents: "
            f"score={decision_confidence.get('score', 'N/A')}/100, "
            f"niveau={decision_confidence.get('level', 'N/A')}"
        ),
        (
            "Contradictions détectées: "
            f"{decision_contradictions.get('count', 0)} "
            f"(conflit_global={'OUI' if decision_contradictions.get('has_conflict') else 'NON'})"
        ),
        f"Liste < min: {payload['under_fmt']}",
        f"Liste > max: {payload['over_fmt']}",
        f"Carte actuelle: {_basename_only(payload.get('network_map_path', 'N/A'))}",
        f"Carte future: {_basename_only(payload.get('network_map_future_path', 'N/A'))}",
        f"INP futur simulé: {_basename_only(payload.get('future_inp_path', 'N/A'))}",
        f"Suivi noeuds zone balance: {_basename_only(payload.get('zone_balance_nodes_csv', 'N/A'))}",
        f"Journal audit décision: {_basename_only(payload.get('decision_audit_log_path', 'N/A'))}",
        "",
        "Indicateurs non-conformité pression:",
        f"- Max: {p_kpi['max_rate']:.1f}%, nombre d'occurrences: {p_kpi['max_count']}",
        f"- Min: {p_kpi['min_rate']:.1f}%, nombre d'occurrences: {p_kpi['min_count']}",
        f"- Moyen: {p_kpi['mean_rate']:.1f}%",
        "",
        "Indicateurs non-conformité vitesse:",
        f"- Max: {v_kpi['max_rate']:.1f}%, nombre d'occurrences: {v_kpi['max_count']}",
        f"- Min: {v_kpi['min_rate']:.1f}%, nombre d'occurrences: {v_kpi['min_count']}",
        f"- Moyen: {v_kpi['mean_rate']:.1f}%",
        "",
    ]
    lines.append("Aide données minimales (définitions et fichiers à préparer):")
    for item in readiness_help:
        lines.append(item)
    lines.append("")

    lines.append("Actions classées par horizon:")
    for key, label in [
        ("immediat_0_24h", "Immédiat 0-24h"),
        ("court_terme_1_7j", "Court terme 1-7j"),
        ("structurel_plus_7j", "Structurel >7j"),
    ]:
        bucket = list(actions_by_horizon.get(key, []) or [])
        lines.append(f"- {label}: {len(bucket)} action(s)")
        for item in bucket[:5]:
            lines.append(f"  - {item.get('action', 'N/A')}")
    lines.append("")

    lines.append("Actions traçables (preuve -> action -> impact):")
    if traceable_actions:
        for item in traceable_actions[:10]:
            lines.append(f"- Agent: {item.get('agent_source', 'Coordinateur')}")
            lines.append(f"  Action: {item.get('action', 'N/A')}")
            lines.append(f"  Horizon: {item.get('horizon', 'N/A')}")
            lines.append(f"  Seuil: {item.get('trigger_threshold', 'N/A')}")
            preuves = list(item.get('evidence', []) or [])
            if preuves:
                lines.append(f"  Preuves: {' | '.join(preuves)}")
            lines.append(f"  Impact attendu: {item.get('expected_impact', 'N/A')}")
    else:
        lines.append("- Aucune action traçable.")
    lines.append("")

    compare_future = payload.get("compare_future")
    if compare_future:
        p_cur = compare_future.get("pressure", {}).get("current", {})
        p_fut = compare_future.get("pressure", {}).get("future", {})
        v_cur = compare_future.get("velocity", {}).get("current", {})
        v_fut = compare_future.get("velocity", {}).get("future", {})
        has_gain = bool(compare_future.get("has_gain", False))
        future_actions = list(compare_future.get("future_actions", []) or [])
        selected_variant = str(compare_future.get("selected_variant", "Variante future"))
        opt_iters = int(compare_future.get("optimization_iterations", 0) or 0)
        lines.extend(
            [
                "Comparatif actuel vs futur (simulation INP futur):",
                f"Nombre de simulations futures testées: {opt_iters}",
                f"Variante retenue: {selected_variant}",
                "Pression non-conformité (%):",
                (
                    f"- Max: actuel {float(p_cur.get('max_rate', 0.0)):.1f} | "
                    f"futur {float(p_fut.get('max_rate', 0.0)):.1f} | "
                    f"gain {float(compare_future.get('pressure', {}).get('gain_max_pct', 0.0)):+.1f} pts"
                ),
                (
                    f"- Min: actuel {float(p_cur.get('min_rate', 0.0)):.1f} | "
                    f"futur {float(p_fut.get('min_rate', 0.0)):.1f} | "
                    f"gain {float(compare_future.get('pressure', {}).get('gain_min_pct', 0.0)):+.1f} pts"
                ),
                (
                    f"- Moyen: actuel {float(p_cur.get('mean_rate', 0.0)):.1f} | "
                    f"futur {float(p_fut.get('mean_rate', 0.0)):.1f} | "
                    f"gain {float(compare_future.get('pressure', {}).get('gain_mean_pct', 0.0)):+.1f} pts"
                ),
                "Vitesse non-conformité (%):",
                (
                    f"- Max: actuel {float(v_cur.get('max_rate', 0.0)):.1f} | "
                    f"futur {float(v_fut.get('max_rate', 0.0)):.1f} | "
                    f"gain {float(compare_future.get('velocity', {}).get('gain_max_pct', 0.0)):+.1f} pts"
                ),
                (
                    f"- Min: actuel {float(v_cur.get('min_rate', 0.0)):.1f} | "
                    f"futur {float(v_fut.get('min_rate', 0.0)):.1f} | "
                    f"gain {float(compare_future.get('velocity', {}).get('gain_min_pct', 0.0)):+.1f} pts"
                ),
                (
                    f"- Moyen: actuel {float(v_cur.get('mean_rate', 0.0)):.1f} | "
                    f"futur {float(v_fut.get('mean_rate', 0.0)):.1f} | "
                    f"gain {float(compare_future.get('velocity', {}).get('gain_mean_pct', 0.0)):+.1f} pts"
                ),
                f"Statut amélioration: {'OUI' if has_gain else 'NON (gain nul ou non significatif)'}",
                "",
            ]
        )
        if future_actions:
            lines.append("Actions appliquées dans l'INP futur:")
            for act in future_actions:
                lines.append(f"- {act}")
            lines.append("")
        assessments = list(compare_future.get("agent_assessment", []) or [])
        if assessments:
            lines.append("Constat des agents sur les variantes:")
            for item in assessments:
                lines.append(f"- {item}")
            lines.append("")
    if payload.get("listing_non_conformites_path"):
        lines.append(f"Listing détaillé non-conformités: {payload.get('listing_non_conformites_path')}")
        lines.append("")

    lines.append(
        f"Décision du coordinateur: {_sanitize_text_for_assets(payload.get('coordinator_decision', 'N/A'), asset_info)}"
    )
    lines.append("")
    lines.append("Plages horaires pointe de soutirage (sous-pression):")
    peaks = payload.get("withdrawal_peaks", [])
    if peaks:
        seuil_min = payload.get("seuil_min")
        for i, peak in enumerate(peaks, start=1):
            top_nodes = ", ".join(peak.get("top_nodes", [])[:5]) or "N/A"
            ecart_txt = (
                f"{float(peak.get('max_gap_m', 0.0)):.2f} m sous le seuil min {float(seuil_min):.1f} m"
                if seuil_min is not None
                else f"{float(peak.get('max_gap_m', 0.0)):.2f} m"
            )
            lines.append(
                f"- Pointe {i}: H+{float(peak.get('start_hour', 0.0)):.2f} -> "
                f"H+{float(peak.get('end_hour', 0.0)):.2f} "
                f"(durée {_format_duree_h_mn(peak.get('duration_h', 0.0))}), "
                f"nœuds affectés: {top_nodes}, écart max: {ecart_txt}"
            )
    else:
        lines.append("- Aucune pointe de soutirage détectée sur les pas valides.")
    lines.append("")

    dialogue = payload.get("agent_dialogue", []) or []
    lines.append("Échange multi-agents (salle d'exploitation):")
    if dialogue:
        for turn in dialogue:
            speaker = str(turn.get("speaker", "Agent")).strip() or "Agent"
            text = str(turn.get("text", "")).strip()
            if text:
                lines.append(f"- {speaker}: {_sanitize_text_for_assets(text, asset_info)}")
    else:
        lines.append("- Aucun échange structuré disponible.")
    lines.append("")

    theses = payload.get("agent_theses", []) or []
    lines.append("Thèses techniques des agents (preuve -> action -> impact):")
    if theses:
        for item in theses:
            agent = str(item.get("agent", "Agent")).strip() or "Agent"
            constat = str(item.get("constat", "")).strip()
            proposition = str(item.get("proposition", "")).strip()
            impact = str(item.get("impact_attendu", "")).strip()
            priorite = str(item.get("priorite", "")).strip()
            preuves = list(item.get("preuves", []) or [])
            lines.append(f"- {agent}")
            if constat:
                lines.append(f"  Constat: {constat}")
            if preuves:
                lines.append("  Preuves:")
                for p in preuves:
                    lines.append(f"  - {p}")
            if proposition:
                lines.append(f"  Proposition: {proposition}")
            if impact:
                lines.append(f"  Impact attendu: {impact}")
            if priorite:
                lines.append(f"  Priorité: {priorite}")
    else:
        lines.append("- Aucune thèse agent disponible.")
    lines.append("")

    graph_notes = payload.get("agent_graph_notes", []) or []
    lines.append("Lecture des graphes par les agents:")
    if graph_notes:
        for note in graph_notes:
            lines.append(f"- {_sanitize_text_for_assets(note, asset_info)}")
    else:
        lines.append("- Aucune remarque graphique disponible.")
    lines.append("")

    lines.append("Plan conjoint - recommandations techniques:")
    tech = payload.get("agent_actions_technique", []) or []
    if tech:
        for action in tech:
            lines.append(f"- {_sanitize_text_for_assets(action, asset_info)}")
    else:
        lines.append("- Aucune recommandation technique.")
    lines.append("")

    lines.append("Plan conjoint - consignes exploitation:")
    expo = payload.get("agent_actions_exploitation", []) or []
    if expo:
        for action in expo:
            lines.append(f"- {_sanitize_text_for_assets(action, asset_info)}")
    else:
        lines.append("- Aucune consigne d'exploitation.")
    lines.append("")

    with report_path.open("w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
