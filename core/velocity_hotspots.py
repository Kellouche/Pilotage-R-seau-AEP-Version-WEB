import math

from agents.agent_energie import agent_energie
from core.epanet_interface import charger_reseau, lancer_simulation
from core.network_inventory import as_list, demand_junction_ids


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


def _group_ranges(indices, hours):
    if not indices:
        return []
    sorted_idx = sorted(set(int(i) for i in indices))
    groups = []
    start = sorted_idx[0]
    prev = sorted_idx[0]
    for idx in sorted_idx[1:]:
        if idx == prev + 1:
            prev = idx
            continue
        groups.append((start, prev))
        start = idx
        prev = idx
    groups.append((start, prev))
    out = []
    for a, b in groups:
        ha = float(hours[a]) if a < len(hours) else float(a)
        hb = float(hours[b]) if b < len(hours) else float(b)
        out.append(f"H+{ha:.2f} -> H+{hb:.2f}")
    return out


def velocity_hotspots(inp_path, pump_id, mode_pompe, consigne, seuil_v_min, seuil_v_max, top_n=5, time_step_s=0):
    wn = charger_reseau(inp_path)
    try:
        if float(time_step_s or 0) > 0:
            wn.setTimeHydraulicStep(int(float(time_step_s)))
        agent_energie(wn, pump_id=pump_id, mode_pompe=mode_pompe, consigne=consigne)
        results = lancer_simulation(wn)
        hours = results.get("time", {}).get("hours", [])
        velocity_ts = results.get("link", {}).get("velocity_ts", {})
        all_junction_ids = as_list(wn.getNodeJunctionNameID())
        demand_nodes = demand_junction_ids(wn)
        junction_ids = demand_nodes if demand_nodes else all_junction_ids
        node_v = _build_node_velocity_ts(wn, junction_ids, velocity_ts)

        items = []
        for node in junction_ids:
            series = node_v.get(node, [])
            valid = []
            low_idx = []
            high_idx = []
            for i, v in enumerate(series):
                fv = float(v)
                if fv != fv or not math.isfinite(fv):
                    continue
                valid.append(i)
                if fv < float(seuil_v_min):
                    low_idx.append(i)
                elif fv > float(seuil_v_max):
                    high_idx.append(i)
            steps = len(valid)
            if steps <= 0:
                continue
            non_ok = len(low_idx) + len(high_idx)
            if non_ok <= 0:
                continue
            items.append(
                {
                    "node": node,
                    "steps": steps,
                    "non_ok_count": non_ok,
                    "rate_pct": 100.0 * non_ok / steps,
                    "low_count": len(low_idx),
                    "high_count": len(high_idx),
                    "windows": _group_ranges(low_idx + high_idx, hours),
                }
            )
        items.sort(key=lambda x: (x["rate_pct"], x["non_ok_count"], x["node"]), reverse=True)
        return items[: int(top_n)]
    finally:
        wn.unload()

