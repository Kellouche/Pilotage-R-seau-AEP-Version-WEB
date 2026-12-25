from agents.agent_energie import agent_energie, consigne_du_modele, proposer_consigne_energie
from agents.agent_pression import (
    consigne_onoff_depuis_pression,
    consigne_vitesse_depuis_pression,
    evaluer_reseau_pression_temporelle,
)
from core.epanet_interface import ErreurCalculEpanet, charger_reseau, lancer_simulation
from core.network_inventory import as_list, demand_junction_ids
import math


def _build_node_velocity_ts(wn, junction_ids, velocity_ts):
    node_ids = as_list(wn.getNodeNameID())
    link_ids = as_list(wn.getLinkNameID())
    link_nodes_idx = wn.getLinkNodesIndex()
    pipe_ids = set(as_list(wn.getLinkPipeNameID()))

    adjacency = {node: [] for node in junction_ids}
    for i, link_id in enumerate(link_ids):
        from_idx = int(link_nodes_idx[i][0]) - 1
        to_idx = int(link_nodes_idx[i][1]) - 1
        if from_idx < 0 or to_idx < 0 or from_idx >= len(node_ids) or to_idx >= len(node_ids):
            continue
        n1 = node_ids[from_idx]
        n2 = node_ids[to_idx]
        if n1 in adjacency:
            adjacency[n1].append(link_id)
        if n2 in adjacency:
            adjacency[n2].append(link_id)

    out = {}
    for node in junction_ids:
        links = adjacency.get(node, [])
        pipe_links = [lid for lid in links if lid in pipe_ids]
        candidates = pipe_links if pipe_links else links
        best_link = None
        best_mean = -1.0
        for lid in candidates:
            series = velocity_ts.get(lid, [])
            vals = [abs(float(v)) for v in series if float(v) == float(v) and math.isfinite(float(v))]
            if not vals:
                continue
            mean_v = sum(vals) / len(vals)
            if mean_v > best_mean:
                best_mean = mean_v
                best_link = lid
        if best_link is None:
            out[node] = []
            continue
        out[node] = [
            abs(float(v)) if float(v) == float(v) and math.isfinite(float(v)) else float("nan")
            for v in velocity_ts.get(best_link, [])
        ]
    return out


def run_dialogue(
    inp_path,
    pump_id,
    node_focus,
    mode_pompe,
    seuil_min,
    seuil_max,
    consigne_start,
    speed_min,
    speed_max,
    speed_step,
    max_rounds,
    seuil_vitesse_min=0.30,
    seuil_vitesse_max=2.00,
    time_step_s=0,
    demand_multiplier=1.0,
    modele_tel_quel=False,
):
    """Essais successifs d'une consigne de pompe, chacun calculé par EPANET.

    modele_tel_quel : le premier tour calcule le modèle sans toucher à la pompe (ADR 0027) ; `consigne_start` ne sert
    plus qu'à un réseau sans pompe. Avec un seul tour, c'est l'état actuel du réseau.
    """
    wn = charger_reseau(inp_path)
    try:
        if float(time_step_s or 0) > 0:
            wn.setTimeHydraulicStep(int(float(time_step_s)))
        if demand_multiplier is not None and float(demand_multiplier) != 1.0:
            try:
                wn.setOptionsPatternDemandMultiplier(float(demand_multiplier))
            except Exception:
                pass
        all_junction_ids = as_list(wn.getNodeJunctionNameID())
        pressure_nodes = demand_junction_ids(wn)
        junction_ids = pressure_nodes if pressure_nodes else all_junction_ids
        rounds = []
        current_consigne = consigne_start
        tel_quel = modele_tel_quel and pump_id is not None
        if tel_quel:
            current_consigne = consigne_du_modele(wn, pump_id, mode_pompe)
        seen_consigne = set()

        for i in range(1, max_rounds + 1):
            if mode_pompe == "onoff":
                seen_consigne.add(int(current_consigne))
            else:
                seen_consigne.add(round(float(current_consigne), 6))

            if tel_quel and i == 1:
                applied_consigne = current_consigne
            else:
                applied_consigne = agent_energie(
                    wn, pump_id=pump_id, mode_pompe=mode_pompe, consigne=current_consigne
                )
            try:
                results = lancer_simulation(wn)
            except ErreurCalculEpanet:
                if not rounds:
                    raise
                break   # consigne qu'EPANET ne sait pas calculer : elle n'est pas retenue, les tours d'avant restent
            node_velocity_ts = _build_node_velocity_ts(
                wn,
                junction_ids=junction_ids,
                velocity_ts=results.get("link", {}).get("velocity_ts", {}),
            )
            analysis = evaluer_reseau_pression_temporelle(
                results,
                junction_ids=junction_ids,
                seuil_min=seuil_min,
                seuil_max=seuil_max,
                node_velocity_ts=node_velocity_ts,
                seuil_vitesse_min=seuil_vitesse_min,
                seuil_vitesse_max=seuil_vitesse_max,
            )
            focus_series = results["node"].get("pressure_ts", {}).get(node_focus, [])
            if focus_series and analysis.get("time_index") is not None:
                focus_pressure = float(focus_series[analysis["time_index"]])
            else:
                focus_pressure = float(results["node"]["pressure"][node_focus])
            warnings_case = results.get("warnings", [])

            if mode_pompe == "onoff":
                suggested_consigne, pressure_msg = consigne_onoff_depuis_pression(
                    analysis=analysis, current_state=int(applied_consigne)
                )
            else:
                suggested_consigne, pressure_msg = consigne_vitesse_depuis_pression(
                    analysis=analysis,
                    current_speed=float(applied_consigne),
                    speed_min=speed_min,
                    speed_max=speed_max,
                    step=speed_step,
                )
            proposed_consigne, energy_msg = proposer_consigne_energie(
                current_consigne=applied_consigne,
                target_consigne=suggested_consigne,
                mode_pompe=mode_pompe,
                seuil_min=seuil_min,
                seuil_max=seuil_max,
                has_pump=bool(pump_id),
            )

            rounds.append(
                {
                    "round": i,
                    "consigne": applied_consigne,
                    "focus_pressure": focus_pressure,
                    "analysis": analysis,
                    "warnings": warnings_case,
                    "pressure_msg": pressure_msg,
                    "energy_msg": energy_msg,
                    "next_consigne": proposed_consigne,
                }
            )

            if analysis["verdict"] == "OK":
                break
            if tel_quel and mode_pompe != "onoff" and float(applied_consigne) <= 0:
                break   # pompe fermée dans le modèle : il n'y a pas de vitesse à chercher
            if mode_pompe == "onoff":
                if int(proposed_consigne) == int(applied_consigne):
                    break
                if int(proposed_consigne) in seen_consigne:
                    break
            else:
                if abs(float(proposed_consigne) - float(applied_consigne)) < 1e-9:
                    break
                if round(float(proposed_consigne), 6) in seen_consigne:
                    break
            current_consigne = proposed_consigne

        return rounds
    finally:
        wn.unload()


def _score_round(entry, seuil_min, seuil_max):
    analysis = entry["analysis"]
    under_gap = sum(max(0.0, seuil_min - p) for _, p in analysis["under"])
    over_gap = sum(max(0.0, p - seuil_max) for _, p in analysis["over"])
    return len(analysis["under"]) + len(analysis["over"]) + under_gap + over_gap


def select_best_round(rounds, seuil_min, seuil_max):
    return min(rounds, key=lambda r: _score_round(r, seuil_min, seuil_max))
