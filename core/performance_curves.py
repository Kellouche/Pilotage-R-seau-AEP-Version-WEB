"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-18
Objet : Utilitaires topologiques pour les courbes et profils critiques (graphe réseau, plus court chemin,
        affectation des nœuds aux sources). Les figures et CSV synthétiques ont été supprimés (phase 6c).
"""

from __future__ import annotations

import heapq
import math
from collections import deque
from pathlib import Path
from typing import Dict


DEFAULT_PRESSURE_VELOCITY_DIR = str(Path("outputs") / "courbes" / "pression_vitesse")


def _build_topology_with_lengths(wn):
    node_ids = [str(x) for x in (wn.getNodeNameID() or [])]
    topo_adj = {nid: [] for nid in node_ids}
    link_meta = {}

    link_ids = [str(x) for x in (wn.getLinkNameID() or [])]
    for idx, link_id in enumerate(link_ids, start=1):
        n1 = None
        n2 = None

        try:
            pair = wn.getLinkNodesIndex(idx)
            if len(pair) >= 2:
                i1 = int(pair[0]) - 1
                i2 = int(pair[1]) - 1
                if 0 <= i1 < len(node_ids) and 0 <= i2 < len(node_ids):
                    n1 = node_ids[i1]
                    n2 = node_ids[i2]
        except Exception:
            n1 = None
            n2 = None

        if not n1 or not n2:
            try:
                pair_id = wn.getNodesConnectingLinksID(idx)
                if pair_id is not None:
                    flat = []
                    if hasattr(pair_id, "flatten"):
                        flat = [str(x) for x in pair_id.flatten().tolist()]
                    else:
                        for item in pair_id:
                            if isinstance(item, (list, tuple)):
                                flat.extend(str(x) for x in item)
                            else:
                                flat.append(str(item))
                    if len(flat) >= 2:
                        n1, n2 = flat[0], flat[1]
            except Exception:
                n1 = None
                n2 = None

        if not n1 or not n2:
            continue

        length = 0.0
        try:
            length = float(wn.getLinkLength(idx))
            if not math.isfinite(length):
                length = 0.0
        except Exception:
            length = 0.0

        link_meta[link_id] = {"n1": n1, "n2": n2, "length": length}
        topo_adj.setdefault(n1, []).append({"node": n2, "link_id": link_id, "length": length})
        topo_adj.setdefault(n2, []).append({"node": n1, "link_id": link_id, "length": length})

    return topo_adj, link_meta


def _shortest_path(topo_adj, start_node, end_node):
    start = str(start_node)
    end = str(end_node)
    if start not in topo_adj or end not in topo_adj:
        return []
    if start == end:
        return [{"node": start, "link_in": None}]

    best_dist = {start: 0.0}
    prev = {}
    heap = [(0.0, start)]

    while heap:
        dist, node = heapq.heappop(heap)
        if node == end:
            break
        if dist > best_dist.get(node, float("inf")):
            continue
        for edge in topo_adj.get(node, []):
            nxt = str(edge.get("node"))
            w = float(edge.get("length", 0.0) or 0.0)
            if w < 0 or not math.isfinite(w):
                w = 0.0
            nd = dist + w
            if nd < best_dist.get(nxt, float("inf")):
                best_dist[nxt] = nd
                prev[nxt] = (node, str(edge.get("link_id", "")))
                heapq.heappush(heap, (nd, nxt))

    if end not in best_dist:
        return []

    node_chain = [end]
    while node_chain[-1] != start:
        parent = prev.get(node_chain[-1])
        if not parent:
            return []
        node_chain.append(parent[0])
    node_chain.reverse()

    path = [{"node": node_chain[0], "link_in": None}]
    for i in range(1, len(node_chain)):
        curr = node_chain[i]
        parent = node_chain[i - 1]
        link_in = ""
        p = prev.get(curr)
        if p and p[0] == parent:
            link_in = p[1]
        path.append({"node": curr, "link_in": link_in})
    return path


def _assign_nodes_to_sources(topo_adj, reservoirs):
    sources = [str(x) for x in (reservoirs or []) if str(x) in topo_adj]
    if not sources:
        return {}
    sources = sorted(sources)

    owner = {}
    distance = {}
    q = deque()
    for s in sources:
        owner[s] = s
        distance[s] = 0
        q.append(s)

    while q:
        node = q.popleft()
        base_dist = distance.get(node, 0)
        src = owner.get(node)
        for edge in topo_adj.get(node, []):
            nxt = str(edge.get("node"))
            if nxt not in owner:
                owner[nxt] = src
                distance[nxt] = base_dist + 1
                q.append(nxt)
            elif distance.get(nxt, 10**9) == base_dist + 1 and str(src) < str(owner.get(nxt)):
                owner[nxt] = src

    return owner


def _distribution_active_indices_by_source(
    reservoirs,
    topo_adj,
    link_meta,
    flow_ts,
    time_steps,
):
    def _series_for_link(link_id):
        if link_id in flow_ts:
            return flow_ts.get(link_id) or []
        lid = str(link_id)
        if lid in flow_ts:
            return flow_ts.get(lid) or []
        try:
            lid_i = int(float(lid))
            if lid_i in flow_ts:
                return flow_ts.get(lid_i) or []
            if str(lid_i) in flow_ts:
                return flow_ts.get(str(lid_i)) or []
        except Exception:
            pass
        return []

    by_source = {}
    sources = [str(x) for x in (reservoirs or [])]
    for src in sources:
        connected_links = {str(edge.get("link_id")) for edge in topo_adj.get(src, []) if edge.get("link_id")}
        active = []
        for t in range(max(0, int(time_steps or 0))):
            is_active = False
            for lid in connected_links:
                series = _series_for_link(lid)
                if t >= len(series):
                    continue
                try:
                    v = float(series[t])
                except Exception:
                    continue
                if math.isfinite(v) and abs(v) > 1e-12:
                    is_active = True
                    break
            if is_active:
                active.append(t)
        if not active:
            active = list(range(max(0, int(time_steps or 0))))
        by_source[src] = active
    return by_source


def run_performance_analysis(simulation_results: dict, project_path: str) -> Dict[str, object]:
    """
    Minimal analysis helper.
    """
    pressures = list(simulation_results.get("pressures", []) or [])
    velocities = list(simulation_results.get("velocities", []) or [])
    return {
        "status": "ok",
        "node_count": len(pressures),
        "link_count": len(velocities),
        "pressure_avg": sum(pressures) / len(pressures) if pressures else 0.0,
        "velocity_avg": sum(velocities) / len(velocities) if velocities else 0.0,
        "project_path": str(project_path),
    }
