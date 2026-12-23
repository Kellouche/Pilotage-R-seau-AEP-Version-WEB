"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 27/03/2026
Date de modification : 10/04/2026
Descriptif        : Utilitaires de formatage, de sanitisation et de génération de diagnostics pour les rapports.
"""

from datetime import datetime
from pathlib import Path
import re
from core.decision_readiness import INPUT_REQUIREMENTS

def _sanitize_text_for_assets(text, asset_info):
    """Nettoie le texte en fonction des actifs présents (ex: pompes)."""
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
    """Formate une durée en heures vers une chaîne 'X h YY mn'."""
    h = max(0.0, float(hours or 0.0))
    total_min = int(round(h * 60.0))
    hh = total_min // 60
    mm = total_min % 60
    return f"{hh} h {mm:02d} mn"

def dated_report_path(path, date_value=None):
    """Génère un chemin de rapport daté."""
    base = Path(path)
    dt = date_value or datetime.now()
    stamp = dt.strftime("%Y-%m-%d")
    suffix = "".join(base.suffixes) or ".txt"
    stem = base.name[: -len(suffix)] if suffix and base.name.endswith(suffix) else base.stem
    if stem.endswith(f"_{stamp}"):
        return str(base)
    return str(base.with_name(f"{stem}_{stamp}{suffix}"))

def _basename_only(value):
    """Retourne uniquement le nom de fichier d'un chemin."""
    s = str(value or "").strip()
    if not s or s == "N/A":
        return "N/A"
    return Path(s).name

def _missing_inputs_bullets(readiness):
    """Génère une liste à puces des entrées manquantes."""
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
    """Génère les lignes de vérification de préparation des données."""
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
    """Calcule les indicateurs clés de performance (KPI) pour les non-conformités."""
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

def actions_techniques(
    analysis,
    warnings_case,
    mode_pompe,
    pressure_diag=None,
    energy_diag=None,
    asset_info=None,
):
    """Génère les recommandations techniques basées sur l'analyse multi-agents."""
    pressure_diag = pressure_diag or {}
    energy_diag = energy_diag or {}
    asset_info = asset_info or {}
    actions = []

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
        if mode_pompe == "onoff":
            actions.append(
                "Agent Énergie: pilotage ON/OFF insuffisant en régime persistant; "
                "proposer l'ajout d'un variateur de vitesse sur la pompe principale."
            )
        else:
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
        actions.append(
            "Agent Énergie: réduire la charge en tête par consigne pompe plus conservative et "
            "mise en place d'un pilotage par pression cible."
        )

    if energy_diag.get("stuck_consigne"):
        actions.append(
            "Agent Énergie: la pompe garde le même réglage alors que le réseau reste en défaut; "
            "passer à un réglage automatique selon l'heure, la pression et le niveau des réservoirs."
        )
    if energy_diag.get("oscillation"):
        actions.append(
            "Agent Énergie: oscillations de consigne détectées; décaler le seuil de redémarrage et imposer "
            "un délai minimal entre deux changements pour stabiliser le pilotage."
        )
    if energy_diag.get("capacity_warning"):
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

def actions_exploitation(analysis, warnings_case, consigne, mode_pompe, seuil_min, seuil_max):
    """Génère les consignes d'exploitation immédiates."""
    actions = []
    if mode_pompe == "onoff":
        consigne_txt = "MARCHE" if int(consigne) >= 1 else "ARRÊT"
    else:
        consigne_txt = f"vitesse {float(consigne):.2f}"

    if analysis["under"]:
        actions.append(
            f"Sous-pression sur {analysis['min_node']}: maintenir une consigne favorable ({consigne_txt}) "
            "et vérifier immédiatement les vannes/PRV/clapets sur la branche concernée."
        )
        actions.append(
            "Lancer un contrôle fuite prioritaire sur le secteur et réduire temporairement les usages non critiques."
        )
        actions.append(
            "Reconfigurer ponctuellement la sectorisation (basculement/isolement) pour soutenir la zone basse."
        )
    if analysis["over"]:
        actions.append(
            f"Surpression sur {analysis['max_node']}: réduire temporairement la consigne ({consigne_txt}) "
            "ou appliquer un arrêt temporaire selon procédure."
        )
        actions.append(
            "Vérifier le réglage des PRV et réaliser un basculement de secteur si une alternative d'alimentation existe."
        )
    if not analysis["under"] and not analysis["over"]:
        actions.append(
            f"Maintenir la consigne {consigne_txt} et surveiller la plage "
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
