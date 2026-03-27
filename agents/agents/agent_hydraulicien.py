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


def propose_hydraulic_variants(final_analysis, pressure_diag, assets, mode_pompe, data_readiness=None):
    """
    Génère des variantes d'investissement dynamiques (non figées) selon la sévérité.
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

