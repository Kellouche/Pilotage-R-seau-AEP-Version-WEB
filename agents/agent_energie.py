def agent_energie(wn, pump_id, mode_pompe, consigne):
    """Applique une consigne énergie sur la pompe (MARCHE/ARRÊT ou vitesse)."""
    if pump_id is None:
        # Réseau sans pompe pilotable: simulation passive.
        if mode_pompe == "onoff":
            return 1 if int(consigne) >= 1 else 0
        if mode_pompe == "speed":
            return float(consigne)
        raise ValueError(f"Mode pompe invalide: {mode_pompe}")

    try:
        pump_index = wn.getLinkIndex(pump_id)
    except Exception as exc:
        raise ValueError(f"Pompe introuvable: {pump_id}") from exc

    if mode_pompe == "onoff":
        status = 1 if int(consigne) >= 1 else 0
        wn.setLinkInitialStatus(pump_index, status)
        return status
    if mode_pompe == "speed":
        wn.setLinkInitialSetting(pump_index, float(consigne))
        return float(consigne)
    raise ValueError(f"Mode pompe invalide: {mode_pompe}")


def consigne_du_modele(wn, pump_id, mode_pompe):
    """Réglage de la pompe tel que le modèle le donne : 1 ou 0 en marche/arrêt ; vitesse relative sinon (0 : pompe fermée)."""
    pump_index = wn.getLinkIndex(pump_id)
    if mode_pompe == "onoff":
        return 1 if float(wn.getLinkInitialStatus(pump_index)) >= 1 else 0
    return float(wn.getLinkInitialSetting(pump_index))


def pompe_pilotee(wn, pump_id):
    """Vrai si le modèle fait déjà varier cette pompe : profil de vitesse, commande simple ou règle."""
    if int(wn.api.ENgetlinkvalue(wn.getLinkIndex(pump_id), wn.ToolkitConstants.EN_LINKPATTERN)) > 0:
        return True
    commandes = [str(c.Control) for c in (wn.getControls() or {}).values()] if wn.getControlCount() else []
    regles = [str(r['Rule']) for r in (wn.getRules() or {}).values()] if wn.getRuleCount() else []
    return any(str(pump_id) in texte.split() for texte in commandes + regles)


def proposer_consigne_energie(
    current_consigne,
    target_consigne,
    mode_pompe,
    seuil_min=None,
    seuil_max=None,
    hysteresis_m=5.0,
    has_pump=True,
):
    """Produit la réponse de l'agent énergie à la proposition pression."""
    if not has_pump:
        if mode_pompe == "onoff":
            current = 1 if int(current_consigne) >= 1 else 0
        else:
            current = float(current_consigne)
        return current, "Aucune action pompe: réseau sans pompe pilotable (analyse hydraulique seule)."

    if mode_pompe == "onoff":
        current = 1 if int(current_consigne) >= 1 else 0
        target = 1 if int(target_consigne) >= 1 else 0
        if current == target:
            return current, "Aucune modification: état pompe conservé."
        if target == 1:
            return target, "Passage en MARCHE pour soutenir la pression."
        if seuil_max is not None:
            restart_threshold = float(seuil_max) - float(hysteresis_m)
            return (
                target,
                (
                    "Passage en ARRÊT temporaire de la pompe pour réduire la surpression "
                    "(pas un arrêt automatique de la distribution). "
                    f"Reprise recommandée quand la pression repasse sous ~{restart_threshold:.1f} m "
                    "(redémarrage différé pour éviter les marches/arrêts répétés)."
                ),
            )
        return (
            target,
            "Passage en ARRÊT temporaire de la pompe pour réduire la surpression "
            "(pas un arrêt automatique de la distribution).",
        )

    if mode_pompe == "speed":
        current = float(current_consigne)
        target = float(target_consigne)
        if abs(target - current) < 1e-9:
            return current, "Aucune modification énergétique nécessaire."
        if target > current:
            return target, "Augmentation de vitesse acceptée pour soutenir la pression."
        return target, "Réduction de vitesse acceptée pour limiter la surpression."

    raise ValueError(f"Mode pompe invalide: {mode_pompe}")


def diagnostiquer_persistance_energie(
    rounds,
    mode_pompe,
    seuil_recurrence=0.20,
    seuil_recurrence_vitesse=0.20,
):
    if not rounds:
        return {
            "recurrence": False,
            "stuck_consigne": False,
            "oscillation": False,
            "capacity_warning": False,
            "low_velocity_recurrence": False,
            "high_velocity_recurrence": False,
            "persistent_low_velocity_nodes": [],
            "persistent_high_velocity_nodes": [],
        }

    non_ok_rounds = [r for r in rounds if r["analysis"].get("verdict", "OK") != "OK"]
    recurrence = (len(non_ok_rounds) / len(rounds)) >= seuil_recurrence
    consignes = [r["consigne"] for r in rounds]
    if mode_pompe == "onoff":
        norm = [int(c) for c in consignes]
    else:
        norm = [round(float(c), 6) for c in consignes]

    stuck_consigne = len(set(norm)) == 1 and recurrence
    switches = sum(1 for i in range(1, len(norm)) if norm[i] != norm[i - 1])
    oscillation = switches >= 2
    all_warnings = " ".join(
        " ".join(r.get("warnings", [])) for r in rounds if r.get("warnings")
    ).lower()
    capacity_warning = "cannot deliver enough flow or head" in all_warnings
    velocity_stats = {}
    for entry in rounds:
        analysis = entry.get("analysis", {})
        for item in analysis.get("node_velocity_non_conformity", []):
            node = item["node"]
            agg = velocity_stats.setdefault(node, {"steps": 0, "low": 0, "high": 0})
            agg["steps"] += int(item.get("steps", 0) or 0)
            agg["low"] += int(item.get("low_count", 0) or 0)
            agg["high"] += int(item.get("high_count", 0) or 0)

    persistent_low_velocity_nodes = []
    persistent_high_velocity_nodes = []
    for node, agg in velocity_stats.items():
        if agg["steps"] <= 0:
            continue
        low_ratio = agg["low"] / agg["steps"]
        high_ratio = agg["high"] / agg["steps"]
        if low_ratio >= float(seuil_recurrence_vitesse):
            persistent_low_velocity_nodes.append((node, low_ratio))
        if high_ratio >= float(seuil_recurrence_vitesse):
            persistent_high_velocity_nodes.append((node, high_ratio))
    persistent_low_velocity_nodes.sort(key=lambda x: x[1], reverse=True)
    persistent_high_velocity_nodes.sort(key=lambda x: x[1], reverse=True)

    return {
        "recurrence": recurrence,
        "stuck_consigne": stuck_consigne,
        "oscillation": oscillation,
        "capacity_warning": capacity_warning,
        "low_velocity_recurrence": len(persistent_low_velocity_nodes) > 0,
        "high_velocity_recurrence": len(persistent_high_velocity_nodes) > 0,
        "persistent_low_velocity_nodes": persistent_low_velocity_nodes,
        "persistent_high_velocity_nodes": persistent_high_velocity_nodes,
    }


def generate_energy_proposals(energy_diag, has_pump=False, mode_pompe="speed"):
    """
    Génère des propositions liées à l'efficacité énergétique.

    Analyse le diagnostic énergie et propose des ajustements de vitesse
    variable ou d'efficacité pompe.
    """
    from core.modification_proposal import (
        create_proposal,
        CAT_VARIABLE_SPEED,
        CAT_PUMP_EFFICIENCY,
        COST_MEDIUM,
        COST_HIGH,
        PRIORITY_IMPORTANT,
        PRIORITY_SUGGESTED,
    )

    proposals = []
    if not has_pump:
        return proposals

    diag = dict(energy_diag or {})
    stuck = bool(diag.get("stuck_consigne"))
    oscillation = bool(diag.get("oscillation"))
    high_vel = list(diag.get("persistent_high_velocity_nodes", []) or [])
    low_vel = list(diag.get("persistent_low_velocity_nodes", []) or [])
    capacity_warning = bool(diag.get("capacity_warning"))

    # --- Proposition 1 : Vitesse variable si pompe fixe oscillante ---
    if oscillation and mode_pompe == "onoff":
        proposals.append(create_proposal(
            agent="energie",
            category=CAT_VARIABLE_SPEED,
            target_elements=["__pump__"],
            params={"convert_to": "speed"},
            expected_effect="Convertir pompe ON/OFF en vitesse variable pour réduire les oscillations et améliorer la stabilité",
            expected_pressure_gain=5.0,
            expected_velocity_gain=3.0,
            cost_level=COST_HIGH,
            priority=PRIORITY_IMPORTANT,
        ))

    # --- Proposition 2 : Ajustement efficacité si pompe hors zone ---
    if capacity_warning or stuck:
        proposals.append(create_proposal(
            agent="energie",
            category=CAT_PUMP_EFFICIENCY,
            target_elements=["__pump__"],
            params={"action": "reassess_operating_point"},
            expected_effect=(
                "Réévaluer le point de fonctionnement pompe — "
                + ("capacité insuffisante détectée" if capacity_warning else "consigne bloquée")
            ),
            expected_pressure_gain=3.0 if capacity_warning else 1.0,
            expected_velocity_gain=2.0 if capacity_warning else 0.5,
            cost_level=COST_MEDIUM,
            priority=PRIORITY_IMPORTANT if capacity_warning else PRIORITY_SUGGESTED,
        ))

    # --- Proposition 3 : Réduire vitesse si haute vitesse persistante ---
    if high_vel and mode_pompe == "speed":
        proposals.append(create_proposal(
            agent="energie",
            category=CAT_VARIABLE_SPEED,
            target_elements=[str(n[0]) for n in high_vel[:5]],
            params={"action": "reduce_speed", "delta": -0.05},
            expected_effect=f"Réduire vitesse pour résoudre haute vitesse persistante sur {len(high_vel)} nœuds",
            expected_pressure_gain=0.0,
            expected_velocity_gain=min(len(high_vel) * 2.0, 15.0),
            cost_level=COST_MEDIUM,
            priority=PRIORITY_SUGGESTED,
        ))

    return proposals
