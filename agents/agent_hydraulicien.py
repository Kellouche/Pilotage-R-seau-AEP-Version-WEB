from core.modification_proposal import (
    create_proposal,
    CAT_DIAMETER_UP,
    CAT_ROUGHNESS_REHAB,
    CAT_VALVE_ADD,
    CAT_FLOW_REBALANCE,
    CAT_TANK_ADJUST,
    COST_LOW,
    COST_MEDIUM,
    COST_HIGH,
    PRIORITY_IMPORTANT,
    PRIORITY_SUGGESTED,
)


def _safe_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return float(default)


def _pressure_severity(final_analysis):
    items = list((final_analysis or {}).get("node_non_conformity", []) or [])
    if not items:
        return 0.0
    vals = [_safe_float(x.get("rate_pct", 0.0), 0.0) for x in items]
    return sum(vals) / max(1.0, float(len(vals)))


def _readiness_snapshot(data_readiness):
    readiness = dict(data_readiness or {})
    checks = dict(readiness.get("checks", {}) or {})
    pressure_check = dict(checks.get("pressure_timeseries_min_3_points", {}) or {})
    inlet_check = dict(checks.get("inlet_flow_timeseries", {}) or {})
    return {
        "status": str(readiness.get("status", "indicatif_uniquement")),
        "pressure_ok": bool(pressure_check.get("ok")),
        "pressure_detail": str(pressure_check.get("detail", "non renseigné")),
        "inlet_ok": bool(inlet_check.get("ok")),
        "inlet_detail": str(inlet_check.get("detail", "non renseigné")),
    }


def generate_hydraulic_proposals(final_analysis, pressure_diag, assets, data_readiness=None):
    """
    Génère des propositions unitaires de modification hydraulique.

    Chaque proposition est indépendante et peut être combinée par le coordinateur.
    Contrairement à propose_hydraulic_variants() qui produit des variantes prédéfinies,
    cette fonction produit des actions granulaires que le coordinateur assemble.
    """
    proposals = []
    sev = _pressure_severity(final_analysis)
    persistent_under = list((pressure_diag or {}).get("persistent_under_nodes", []) or [])
    persistent_over = list((pressure_diag or {}).get("persistent_over_nodes", []) or [])
    readiness = _readiness_snapshot(data_readiness)
    data_qualified = (
        readiness["status"] != "indicatif_uniquement"
        and readiness["pressure_ok"]
        and readiness["inlet_ok"]
    )
    heavy_threshold = 35.0 if data_qualified else 40.0
    extreme_threshold = 55.0 if data_qualified else 60.0
    heavy = sev >= heavy_threshold or bool(persistent_under)
    extreme = sev >= extreme_threshold

    # --- Proposition 1 : Réduction de demande globale ---
    if heavy or sev >= 20.0:
        if extreme:
            mult = 0.65
            gain_p = sev * 0.3
            cost = COST_HIGH
            effect = f"Demande réduite à {mult:.0%} (sévérité extrême {sev:.0f}%)"
        elif heavy:
            mult = 0.82
            gain_p = sev * 0.2
            cost = COST_MEDIUM
            effect = f"Demande réduite à {mult:.0%} (sévérité élevée {sev:.0f}%)"
        else:
            mult = 0.92
            gain_p = sev * 0.1
            cost = COST_LOW
            effect = f"Demande réduite à {mult:.0%} (modération légère)"
        proposals.append(create_proposal(
            agent="hydraulique",
            category=CAT_FLOW_REBALANCE,
            target_elements=["__global__"],
            params={"demand_multiplier": mult},
            expected_effect=effect,
            expected_pressure_gain=round(gain_p, 1),
            expected_velocity_gain=round(gain_p * 0.3, 1),
            cost_level=cost,
            priority=PRIORITY_IMPORTANT if heavy else PRIORITY_SUGGESTED,
        ))

    # --- Proposition 2 : Renforcement de diamètres ciblés (sous-pression) ---
    if persistent_under:
        under_nodes = [str(n[0]) for n in sorted(persistent_under, key=lambda x: float(x[1]), reverse=True)]
        count = 15 if extreme else (8 if heavy else 3)
        factor = 1.45 if extreme else (1.25 if heavy else 1.10)
        gain_p = min(len(under_nodes) * 2.0, 30.0)
        proposals.append(create_proposal(
            agent="hydraulique",
            category=CAT_DIAMETER_UP,
            target_elements=under_nodes[:count],
            params={"upsize_factor": factor, "pipe_count": count},
            expected_effect=(
                f"Diamètre augmenté x{factor:.2f} sur {min(count, len(under_nodes))} conduites "
                f"critiques ({', '.join(under_nodes[:3])}...)"
            ),
            expected_pressure_gain=round(gain_p, 1),
            expected_velocity_gain=round(gain_p * 0.2, 1),
            cost_level=COST_HIGH if extreme else COST_MEDIUM,
            priority=PRIORITY_IMPORTANT,
        ))

    # --- Proposition 3 : Réhabilitation de rugosité globale ---
    if heavy or extreme:
        factor = 1.10 if extreme else 1.05
        gain_p = 5.0 if extreme else 2.5
        proposals.append(create_proposal(
            agent="hydraulique",
            category=CAT_ROUGHNESS_REHAB,
            target_elements=["__all_pipes__"],
            params={"roughness_factor": factor},
            expected_effect=f"Rugosité améliorée x{factor:.2f} sur toutes les conduites (réhabilitation)",
            expected_pressure_gain=round(gain_p, 1),
            expected_velocity_gain=round(gain_p * 0.1, 1),
            cost_level=COST_HIGH if extreme else COST_MEDIUM,
            priority=PRIORITY_SUGGESTED,
        ))

    # --- Proposition 4 : Ajout de PRV (surpression) ---
    if persistent_over:
        over_nodes = [str(n[0]) for n in sorted(persistent_over, key=lambda x: float(x[1]), reverse=True)]
        count = 6 if extreme else (4 if heavy else 2)
        gain_v = min(len(over_nodes) * 1.5, 20.0)
        proposals.append(create_proposal(
            agent="hydraulique",
            category=CAT_VALVE_ADD,
            target_elements=over_nodes[:count],
            params={"valve_type": "PRV", "count": count},
            expected_effect=f"Ajout {min(count, len(over_nodes))} PRV sur segments en surpression ({', '.join(over_nodes[:3])}...)",
            expected_pressure_gain=0.0,
            expected_velocity_gain=round(gain_v, 1),
            cost_level=COST_MEDIUM,
            priority=PRIORITY_IMPORTANT,
        ))

    # --- Proposition 5 : Augmentation capacité stockage ---
    tank_ids = list((assets or {}).get("tank_ids", []) or [])
    if tank_ids and (heavy or persistent_under):
        diam_factor = 1.30 if extreme else (1.12 if heavy else 1.05)
        level_delta = 3.0 if extreme else (1.5 if persistent_under else 0.5)
        gain_p = 3.0 if extreme else 1.5
        proposals.append(create_proposal(
            agent="hydraulique",
            category=CAT_TANK_ADJUST,
            target_elements=tank_ids,
            params={"diameter_factor": diam_factor, "level_delta_m": level_delta},
            expected_effect=(
                f"Capacité bâche augmentée (diamètre x{diam_factor:.2f}, "
                f"niveau max +{level_delta:.1f}m)"
            ),
            expected_pressure_gain=round(gain_p, 1),
            expected_velocity_gain=0.0,
            cost_level=COST_HIGH if extreme else COST_MEDIUM,
            priority=PRIORITY_SUGGESTED,
        ))

    return proposals


def propose_hydraulic_variants(final_analysis, pressure_diag, assets, mode_pompe, data_readiness=None):
    """
    Génère des variantes d'investissement dynamiques (non figées) selon la sévérité.

    Conservé pour rétro-compatibilité. Le nouveau système utilise
    generate_hydraulic_proposals() + variant_coordinator.
    """
    sev = _pressure_severity(final_analysis)
    has_pump = int((assets or {}).get("pump_count", 0) or 0) > 0
    persistent_under = bool((pressure_diag or {}).get("persistent_under_nodes"))
    persistent_over = bool((pressure_diag or {}).get("persistent_over_nodes"))
    readiness = _readiness_snapshot(data_readiness)
    data_qualified = readiness["status"] != "indicatif_uniquement" and readiness["pressure_ok"] and readiness["inlet_ok"]
    heavy_threshold = 35.0 if data_qualified else 40.0
    extreme_threshold = 55.0 if data_qualified else 60.0
    heavy = sev >= heavy_threshold or persistent_under
    extreme = sev >= extreme_threshold

    variants = []

    # Variante 1: exploitation + réglage fin.
    variants.append(
        {
            "key": "pilotage",
            "label": "Variante A - Pilotage exploitation",
            "design": {
                "demand_multiplier": 0.92 if heavy else 0.97,
                "targeted_pipe_count": 3,
                "targeted_pipe_upsize_factor": 1.10,
                "global_upsize_factor": 1.00,
                "global_roughness_factor": 1.00,
                "tank_diameter_factor": 1.00,
                "tank_level_delta_m": 0.0,
                "pump_speed_delta": 0.04 if has_pump and mode_pompe == "speed" else 0.0,
                "schedule_rules": True,
            },
        }
    )

    # Variante 2: renforcement ciblé.
    variants.append(
        {
            "key": "renforcement",
            "label": "Variante B - Renforcement ciblé",
            "design": {
                "demand_multiplier": 0.82 if heavy else 0.90,
                "targeted_pipe_count": 8 if heavy else 5,
                "targeted_pipe_upsize_factor": 1.25 if heavy else 1.15,
                "global_upsize_factor": 1.00,
                "global_roughness_factor": 1.00,
                "tank_diameter_factor": 1.12 if heavy else 1.05,
                "tank_level_delta_m": 1.5 if persistent_under else 0.5,
                "pump_speed_delta": 0.08 if has_pump and mode_pompe == "speed" else 0.0,
                "schedule_rules": True,
            },
        }
    )

    # Variante 3: investissement lourd.
    variants.append(
        {
            "key": "investissement",
            "label": "Variante C - Investissement lourd",
            "design": {
                "demand_multiplier": 0.65 if heavy else 0.80,
                "targeted_pipe_count": 15 if extreme else 10,
                "targeted_pipe_upsize_factor": 1.45 if extreme else 1.30,
                "global_upsize_factor": 1.20 if heavy else 1.10,
                "global_roughness_factor": 1.10 if heavy else 1.05,
                "tank_diameter_factor": 1.30 if extreme else 1.18,
                "tank_level_delta_m": 3.0 if extreme else 2.0,
                "pump_speed_delta": 0.12 if has_pump and mode_pompe == "speed" else 0.0,
                "schedule_rules": True,
            },
        }
    )

    notes = [
        "Agent Hydraulicien: variantes générées selon la sévérité réelle (pression/vitesse) et la structure du réseau.",
        "Agent Hydraulicien: leviers utilisés = sectorisation (demande), redimensionnement, stockage, pompage, règles horaires.",
        (
            "Agent Hydraulicien: qualification des données = "
            f"{readiness['status']} (pression: {readiness['pressure_detail']}; débit entrant: {readiness['inlet_detail']})."
        ),
    ]
    if not data_qualified:
        notes.append(
            "Agent Hydraulicien: mode prudent appliqué (chroniques partielles/non qualifiées), "
            "priorité au diagnostic et à la collecte de mesures avant investissement lourd."
        )
    return variants, notes

