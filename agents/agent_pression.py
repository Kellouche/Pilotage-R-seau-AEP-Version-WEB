def evaluer_reseau_pression(results, junction_ids, seuil_min: float, seuil_max: float):
    """Évalue la qualité hydraulique du réseau sur les jonctions (un seul pas de temps)."""
    pressures = results["node"]["pressure"]
    items = [(node, pressures[node]) for node in junction_ids if node in pressures]
    if not items:
        raise ValueError("Aucune pression de jonction disponible.")

    min_node, min_p = min(items, key=lambda x: x[1])
    max_node, max_p = max(items, key=lambda x: x[1])
    under = [(node, p) for node, p in items if p < seuil_min]
    over = [(node, p) for node, p in items if p > seuil_max]

    severity = len(under) + len(over)
    if under and over:
        verdict = "CRITIQUE"
    elif severity > 0:
        verdict = "ALERTE"
    else:
        verdict = "OK"

    return {
        "verdict": verdict,
        "severity": severity,
        "min_node": min_node,
        "min_p": min_p,
        "max_node": max_node,
        "max_p": max_p,
        "under": under,
        "over": over,
    }


def evaluer_reseau_pression_temporelle(
    results,
    junction_ids,
    seuil_min: float,
    seuil_max: float,
    node_velocity_ts=None,
    seuil_vitesse_min: float = 0.30,
    seuil_vitesse_max: float = 2.00,
):
    """
    Évalue la qualité hydraulique sur toute la simulation et retient le pas critique.
    Le pas critique correspond à la plus forte sévérité (sous/surpressions + écarts).
    """
    pressure_ts = results["node"].get("pressure_ts", {})
    hours = results.get("time", {}).get("hours", [])
    if not pressure_ts or not hours:
        analysis = evaluer_reseau_pression(results, junction_ids, seuil_min, seuil_max)
        analysis["time_index"] = None
        analysis["time_hour"] = None
        analysis["steps_total"] = 1
        analysis["steps_valid"] = 1
        analysis["steps_invalid"] = 0
        analysis["steps_non_ok"] = 0 if analysis["verdict"] == "OK" else 1
        analysis["verdict_global"] = analysis["verdict"]
        analysis["node_non_conformity"] = []
        analysis["node_velocity_non_conformity"] = []
        analysis["velocity_low_nodes"] = []
        analysis["velocity_high_nodes"] = []
        analysis["velocity_steps_non_ok"] = 0
        return analysis

    n_steps = len(hours)
    per_step = []
    invalid_steps = 0
    for step_idx in range(n_steps):
        items = []
        for node in junction_ids:
            series = pressure_ts.get(node)
            if series is not None and step_idx < len(series):
                items.append((node, float(series[step_idx])))
        if not items:
            continue

        values = [p for _, p in items]
        has_invalid = any((p != p) or (abs(p) > 1e6) for p in values)
        if has_invalid:
            invalid_steps += 1
            continue

        min_node, min_p = min(items, key=lambda x: x[1])
        max_node, max_p = max(items, key=lambda x: x[1])
        under = [(node, p) for node, p in items if p < seuil_min]
        over = [(node, p) for node, p in items if p > seuil_max]
        under_gap = sum(max(0.0, seuil_min - p) for _, p in under)
        over_gap = sum(max(0.0, p - seuil_max) for _, p in over)
        severity = len(under) + len(over)
        score = severity + under_gap + over_gap

        if under and over:
            verdict = "CRITIQUE"
        elif severity > 0:
            verdict = "ALERTE"
        else:
            verdict = "OK"

        per_step.append(
            {
                "time_index": step_idx,
                "time_hour": float(hours[step_idx]),
                "min_node": min_node,
                "min_p": float(min_p),
                "max_node": max_node,
                "max_p": float(max_p),
                "under": under,
                "over": over,
                "severity": severity,
                "score": score,
                "verdict": verdict,
            }
        )

    velocity_steps_non_ok = 0
    if node_velocity_ts:
        for step in per_step:
            idx = int(step["time_index"])
            low_nodes = []
            high_nodes = []
            for node in junction_ids:
                series = node_velocity_ts.get(node, [])
                if idx >= len(series):
                    continue
                value = float(series[idx])
                if value != value or abs(value) > 1e6:
                    continue
                if value < float(seuil_vitesse_min):
                    low_nodes.append((node, value))
                elif value > float(seuil_vitesse_max):
                    high_nodes.append((node, value))
            step["velocity_low"] = sorted(low_nodes, key=lambda x: x[1])
            step["velocity_high"] = sorted(high_nodes, key=lambda x: x[1], reverse=True)
            if low_nodes or high_nodes:
                velocity_steps_non_ok += 1
    else:
        for step in per_step:
            step["velocity_low"] = []
            step["velocity_high"] = []

    if not per_step:
        raise ValueError("Aucune pression temporelle de jonction exploitable (pas convergés).")

    node_non_conformity = []
    for node in junction_ids:
        series = pressure_ts.get(node)
        if not series:
            continue
        valid_indices = []
        max_idx = min(len(series), n_steps)
        for idx in range(max_idx):
            value = float(series[idx])
            if value == value and abs(value) <= 1e6:
                valid_indices.append(idx)
        valid_steps = len(valid_indices)
        if valid_steps == 0:
            continue

        under_count = 0
        over_count = 0
        for idx in valid_indices:
            value = float(series[idx])
            if value < seuil_min:
                under_count += 1
            elif value > seuil_max:
                over_count += 1
        non_ok_count = under_count + over_count
        rate = 100.0 * non_ok_count / valid_steps
        node_non_conformity.append(
            {
                "node": node,
                "non_ok_count": non_ok_count,
                "steps": valid_steps,
                "rate_pct": rate,
                "under_count": under_count,
                "over_count": over_count,
            }
        )
    node_non_conformity.sort(
        key=lambda item: (item["rate_pct"], item["non_ok_count"], item["node"]),
        reverse=True,
    )

    node_velocity_non_conformity = []
    if node_velocity_ts:
        for node in junction_ids:
            series = node_velocity_ts.get(node, [])
            if not series:
                continue
            valid_values = []
            for value in series[:n_steps]:
                v = float(value)
                if v == v and abs(v) <= 1e6:
                    valid_values.append(v)
            valid_steps = len(valid_values)
            if valid_steps == 0:
                continue
            low_count = sum(1 for v in valid_values if v < float(seuil_vitesse_min))
            high_count = sum(1 for v in valid_values if v > float(seuil_vitesse_max))
            non_ok_count = low_count + high_count
            node_velocity_non_conformity.append(
                {
                    "node": node,
                    "non_ok_count": non_ok_count,
                    "steps": valid_steps,
                    "rate_pct": 100.0 * non_ok_count / valid_steps,
                    "low_count": low_count,
                    "high_count": high_count,
                }
            )
    node_velocity_non_conformity.sort(
        key=lambda item: (item["rate_pct"], item["non_ok_count"], item["node"]),
        reverse=True,
    )

    # Détection des plages de "pointe de soutirage": périodes continues avec sous-pression.
    withdrawal_peaks = []
    current_peak = None
    for step in sorted(per_step, key=lambda s: s["time_index"]):
        under_nodes = step["under"]
        has_under = len(under_nodes) > 0
        if has_under:
            gaps = [(node, max(0.0, seuil_min - p)) for node, p in under_nodes]
            top_gap = max((gap for _, gap in gaps), default=0.0)
            top_nodes = [node for node, _ in sorted(gaps, key=lambda x: x[1], reverse=True)]
            if current_peak is None:
                current_peak = {
                    "start_index": step["time_index"],
                    "end_index": step["time_index"],
                    "start_hour": step["time_hour"],
                    "end_hour": step["time_hour"],
                    "max_gap_m": top_gap,
                    "affected_count": {},
                }
            else:
                current_peak["end_index"] = step["time_index"]
                current_peak["end_hour"] = step["time_hour"]
                current_peak["max_gap_m"] = max(current_peak["max_gap_m"], top_gap)
            for node in top_nodes:
                current_peak["affected_count"][node] = current_peak["affected_count"].get(node, 0) + 1
        else:
            if current_peak is not None:
                ordered_nodes = sorted(
                    current_peak["affected_count"].items(),
                    key=lambda x: (x[1], x[0]),
                    reverse=True,
                )
                withdrawal_peaks.append(
                    {
                        "start_hour": float(current_peak["start_hour"]),
                        "end_hour": float(current_peak["end_hour"]),
                        "duration_h": float(current_peak["end_hour"] - current_peak["start_hour"]),
                        "max_gap_m": float(current_peak["max_gap_m"]),
                        "top_nodes": [node for node, _ in ordered_nodes[:5]],
                    }
                )
                current_peak = None
    if current_peak is not None:
        ordered_nodes = sorted(
            current_peak["affected_count"].items(),
            key=lambda x: (x[1], x[0]),
            reverse=True,
        )
        withdrawal_peaks.append(
            {
                "start_hour": float(current_peak["start_hour"]),
                "end_hour": float(current_peak["end_hour"]),
                "duration_h": float(current_peak["end_hour"] - current_peak["start_hour"]),
                "max_gap_m": float(current_peak["max_gap_m"]),
                "top_nodes": [node for node, _ in ordered_nodes[:5]],
            }
        )

    withdrawal_peaks.sort(key=lambda x: (x["max_gap_m"], x["duration_h"]), reverse=True)

    critical = max(per_step, key=lambda s: (s["score"], s["severity"], s["time_index"]))
    steps_non_ok = sum(1 for s in per_step if s["verdict"] != "OK")
    if any(s["verdict"] == "CRITIQUE" for s in per_step):
        verdict_global = "CRITIQUE"
    elif any(s["verdict"] == "ALERTE" for s in per_step):
        verdict_global = "ALERTE"
    else:
        verdict_global = "OK"

    return {
        "time_index": critical["time_index"],
        "time_hour": critical["time_hour"],
        "min_node": critical["min_node"],
        "min_p": critical["min_p"],
        "max_node": critical["max_node"],
        "max_p": critical["max_p"],
        "under": critical["under"],
        "over": critical["over"],
        "severity": critical["severity"],
        "score": critical["score"],
        "verdict": critical["verdict"],
        "verdict_global": verdict_global,
        "steps_total": n_steps,
        "steps_valid": len(per_step),
        "steps_invalid": invalid_steps,
        "steps_non_ok": steps_non_ok,
        "node_non_conformity": node_non_conformity,
        "node_velocity_non_conformity": node_velocity_non_conformity,
        "velocity_low_nodes": critical.get("velocity_low", []),
        "velocity_high_nodes": critical.get("velocity_high", []),
        "velocity_steps_non_ok": velocity_steps_non_ok,
        "seuil_vitesse_min": float(seuil_vitesse_min),
        "seuil_vitesse_max": float(seuil_vitesse_max),
        "withdrawal_peaks": withdrawal_peaks,
    }


def consigne_vitesse_depuis_pression(
    analysis,
    current_speed: float,
    speed_min: float,
    speed_max: float,
    step: float,
):
    """
    Traduit le diagnostic pression en contre-proposition de vitesse.
    Règle simple:
    - surpression dominante: ralentir
    - sous-pression dominante: accélérer
    """
    n_under = len(analysis["under"])
    n_over = len(analysis["over"])
    if n_under == 0 and n_over == 0:
        return current_speed, "Conserver la consigne: réseau dans la plage."

    if n_over >= n_under:
        target = max(speed_min, current_speed - step)
        reason = "Surpression dominante: réduction de vitesse proposée."
    else:
        target = min(speed_max, current_speed + step)
        reason = "Sous-pression dominante: augmentation de vitesse proposée."

    return target, reason


def consigne_onoff_depuis_pression(analysis, current_state: int):
    """
    Traduit le diagnostic pression en proposition MARCHE/ARRÊT.
    Règle simple exploitation:
    - sous-pression présente: MARCHE
    - surpression sans sous-pression: ARRÊT
    - sinon: conserver
    """
    state = 1 if int(current_state) >= 1 else 0
    n_under = len(analysis["under"])
    n_over = len(analysis["over"])

    if n_under > 0:
        return 1, "Sous-pression détectée: proposition MARCHE."
    if n_over > 0 and n_under == 0:
        return 0, "Surpression sans déficit: proposition ARRÊT."
    if n_under == 0 and n_over == 0:
        return state, "Réseau dans la plage: conservation de l'état."
    return state, "Conflit hydraulique: état conservé, action structurelle requise."


def diagnostiquer_persistance_pression(rounds, seuil_recurrence=0.20):
    if not rounds:
        return {
            "recurrence": False,
            "recurrence_ratio": 0.0,
            "persistent_under_nodes": [],
            "persistent_over_nodes": [],
        }

    total_valid = 0
    total_non_ok = 0
    node_stats = {}
    for entry in rounds:
        analysis = entry["analysis"]
        steps_valid = int(analysis.get("steps_valid", analysis.get("steps_total", 0)) or 0)
        steps_non_ok = int(analysis.get("steps_non_ok", 0) or 0)
        total_valid += max(0, steps_valid)
        total_non_ok += max(0, steps_non_ok)

        for item in analysis.get("node_non_conformity", []):
            node = item["node"]
            agg = node_stats.setdefault(
                node,
                {"steps": 0, "non_ok": 0, "under": 0, "over": 0},
            )
            agg["steps"] += int(item.get("steps", 0) or 0)
            agg["non_ok"] += int(item.get("non_ok_count", 0) or 0)
            agg["under"] += int(item.get("under_count", 0) or 0)
            agg["over"] += int(item.get("over_count", 0) or 0)

    recurrence_ratio = (total_non_ok / total_valid) if total_valid > 0 else 0.0
    persistent_under_nodes = []
    persistent_over_nodes = []
    for node, agg in node_stats.items():
        if agg["steps"] <= 0:
            continue
        under_ratio = agg["under"] / agg["steps"]
        over_ratio = agg["over"] / agg["steps"]
        if under_ratio >= seuil_recurrence:
            persistent_under_nodes.append((node, under_ratio))
        if over_ratio >= seuil_recurrence:
            persistent_over_nodes.append((node, over_ratio))

    persistent_under_nodes.sort(key=lambda x: x[1], reverse=True)
    persistent_over_nodes.sort(key=lambda x: x[1], reverse=True)
    return {
        "recurrence": recurrence_ratio >= seuil_recurrence,
        "recurrence_ratio": recurrence_ratio,
        "persistent_under_nodes": persistent_under_nodes,
        "persistent_over_nodes": persistent_over_nodes,
    }


def generate_pressure_proposals(
    final_analysis, pressure_diag, has_pump=False, mode_pompe="speed"
):
    """
    Génère des propositions de modification liées à la pression et au pompage.

    Analyse le diagnostic pression et propose des ajustements de pompe,
    des horaires de pompage, ou l'ajout de surpresseurs.
    """
    from core.modification_proposal import (
        create_proposal,
        CAT_PUMP_SPEED,
        CAT_PUMP_SCHEDULE,
        CAT_BOOSTER_ADD,
        COST_LOW,
        COST_MEDIUM,
        COST_HIGH,
        PRIORITY_URGENT,
        PRIORITY_IMPORTANT,
        PRIORITY_SUGGESTED,
    )

    proposals = []
    persistent_under = list((pressure_diag or {}).get("persistent_under_nodes", []) or [])
    persistent_over = list((pressure_diag or {}).get("persistent_over_nodes", []) or [])
    recurrence_ratio = float((pressure_diag or {}).get("recurrence_ratio", 0.0) or 0.0)

    under_count = len(persistent_under)
    over_count = len(persistent_over)

    # --- Proposition 1 : Ajustement vitesse pompe ---
    if has_pump and mode_pompe == "speed":
        if under_count > 0 and over_count == 0:
            # Sous-pression uniquement -> accélérer
            delta = min(0.12, 0.04 * max(1, under_count // 10))
            gain_p = min(under_count * 1.5, 20.0)
            proposals.append(create_proposal(
                agent="pression",
                category=CAT_PUMP_SPEED,
                target_elements=["__pump__"],
                params={"speed_delta": delta, "direction": "increase"},
                expected_effect=f"Augmenter vitesse pompe de +{delta:.2f} pour compenser {under_count} nœuds en sous-pression",
                expected_pressure_gain=round(gain_p, 1),
                expected_velocity_gain=round(gain_p * 0.3, 1),
                cost_level=COST_LOW,
                priority=PRIORITY_IMPORTANT if under_count > 5 else PRIORITY_SUGGESTED,
            ))
        elif over_count > 0 and under_count == 0:
            # Surpression uniquement -> ralentir
            delta = min(0.12, 0.04 * max(1, over_count // 10))
            gain_v = min(over_count * 1.5, 20.0)
            proposals.append(create_proposal(
                agent="pression",
                category=CAT_PUMP_SPEED,
                target_elements=["__pump__"],
                params={"speed_delta": -delta, "direction": "decrease"},
                expected_effect=f"Réduire vitesse pompe de -{delta:.2f} pour résoudre {over_count} nœuds en surpression",
                expected_pressure_gain=0.0,
                expected_velocity_gain=round(gain_v, 1),
                cost_level=COST_LOW,
                priority=PRIORITY_IMPORTANT if over_count > 5 else PRIORITY_SUGGESTED,
            ))
        elif under_count > 0 and over_count > 0:
            # Mixte -> proposer augmentation (priorité sous-pression)
            delta = min(0.08, 0.04 * max(1, under_count // 15))
            gain_p = min(under_count * 1.0, 15.0)
            proposals.append(create_proposal(
                agent="pression",
                category=CAT_PUMP_SPEED,
                target_elements=["__pump__"],
                params={"speed_delta": delta, "direction": "increase", "conflict_note": "surpression coexistante"},
                expected_effect=(
                    f"Augmenter vitesse pompe +{delta:.2f} (priorité sous-pression {under_count} nœuds, "
                    f"attention {over_count} nœuds surpression)"
                ),
                expected_pressure_gain=round(gain_p, 1),
                expected_velocity_gain=-round(gain_p * 0.2, 1),
                cost_level=COST_LOW,
                priority=PRIORITY_IMPORTANT,
            ))

    # --- Proposition 2 : Horaires de pompage ---
    if has_pump and recurrence_ratio > 0.15:
        if under_count > over_count:
            proposals.append(create_proposal(
                agent="pression",
                category=CAT_PUMP_SCHEDULE,
                target_elements=["__pump__"],
                params={"action": "extend_hours", "extra_hours": 4},
                expected_effect=f"Prolonger les heures de pompage (+4h) pour réduire la récurrence ({recurrence_ratio:.0%})",
                expected_pressure_gain=round(recurrence_ratio * 15.0, 1),
                expected_velocity_gain=0.0,
                cost_level=COST_LOW,
                priority=PRIORITY_SUGGESTED,
            ))
        elif over_count > under_count:
            proposals.append(create_proposal(
                agent="pression",
                category=CAT_PUMP_SCHEDULE,
                target_elements=["__pump__"],
                params={"action": "reduce_peak_hours", "reduce_hours": 3},
                expected_effect=f"Réduire le pompage en heures de pointe (-3h) pour limiter la surpression",
                expected_pressure_gain=0.0,
                expected_velocity_gain=round(recurrence_ratio * 10.0, 1),
                cost_level=COST_LOW,
                priority=PRIORITY_SUGGESTED,
            ))

    # --- Proposition 3 : Ajout surpresseur (si pas de pompe) ---
    if not has_pump and under_count > 3:
        gain_p = min(under_count * 2.0, 25.0)
        top_nodes = [str(n[0]) for n in persistent_under[:5]]
        proposals.append(create_proposal(
            agent="pression",
            category=CAT_BOOSTER_ADD,
            target_elements=top_nodes,
            params={"booster_count": min(3, (under_count + 9) // 10)},
            expected_effect=(
                f"Ajout surpresseur(s) sur {len(top_nodes)} nœuds critiques "
                f"({', '.join(top_nodes[:3])}...) — réseau sans pompe existante"
            ),
            expected_pressure_gain=round(gain_p, 1),
            expected_velocity_gain=0.0,
            cost_level=COST_HIGH,
            priority=PRIORITY_URGENT if under_count > 10 else PRIORITY_IMPORTANT,
        ))

    return proposals
