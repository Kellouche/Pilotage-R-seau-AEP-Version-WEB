"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 27/03/2026
Date de modification : 10/04/2026
Descriptif        : Utilitaires de calcul topologique et de rendu pour les courbes de performance.
"""

import csv
import heapq
import math
from collections import deque
from pathlib import Path
from typing import Dict, List, Tuple
import numpy as np

def _build_topology_with_lengths(wn):
    """Construit l'adjacence topologique du réseau avec les longueurs de conduites."""
    node_ids = [str(x) for x in (wn.getNodeNameID() or [])]
    topo_adj = {nid: [] for nid in node_ids}
    link_meta = {}
    link_ids = [str(x) for x in (wn.getLinkNameID() or [])]
    for idx, link_id in enumerate(link_ids, start=1):
        n1, n2 = None, None
        try:
            pair = wn.getLinkNodesIndex(idx)
            if len(pair) >= 2:
                i1, i2 = int(pair[0]) - 1, int(pair[1]) - 1
                if 0 <= i1 < len(node_ids) and 0 <= i2 < len(node_ids):
                    n1, n2 = node_ids[i1], node_ids[i2]
        except: pass
        if not n1 or not n2:
            try:
                pair_id = wn.getNodesConnectingLinksID(idx)
                if pair_id is not None:
                    flat = []
                    if hasattr(pair_id, "flatten"): flat = [str(x) for x in pair_id.flatten().tolist()]
                    else:
                        for item in pair_id:
                            if isinstance(item, (list, tuple)): flat.extend(str(x) for x in item)
                            else: flat.append(str(item))
                    if len(flat) >= 2: n1, n2 = flat[0], flat[1]
            except: pass
        if not n1 or not n2: continue
        try:
            length = float(wn.getLinkLength(idx))
            if not math.isfinite(length): length = 0.0
        except: length = 0.0
        link_meta[link_id] = {"n1": n1, "n2": n2, "length": length}
        topo_adj.setdefault(n1, []).append({"node": n2, "link_id": link_id, "length": length})
        topo_adj.setdefault(n2, []).append({"node": n1, "link_id": link_id, "length": length})
    return topo_adj, link_meta

def _shortest_path(topo_adj, start_node, end_node):
    """Calcule le chemin le plus court entre deux nœuds via Dijkstra."""
    start, end = str(start_node), str(end_node)
    if start not in topo_adj or end not in topo_adj: return []
    if start == end: return [{"node": start, "link_in": None}]
    best_dist, prev, heap = {start: 0.0}, {}, [(0.0, start)]
    while heap:
        dist, node = heapq.heappop(heap)
        if node == end: break
        if dist > best_dist.get(node, float("inf")): continue
        for edge in topo_adj.get(node, []):
            nxt = str(edge.get("node"))
            w = max(0.0, float(edge.get("length", 0.0) or 0.0))
            if not math.isfinite(w): w = 0.0
            nd = dist + w
            if nd < best_dist.get(nxt, float("inf")):
                best_dist[nxt], prev[nxt] = nd, (node, str(edge.get("link_id", "")))
                heapq.heappush(heap, (nd, nxt))
    if end not in best_dist: return []
    node_chain = [end]
    while node_chain[-1] != start:
        p = prev.get(node_chain[-1])
        if not p: return []
        node_chain.append(p[0])
    node_chain.reverse()
    path = [{"node": node_chain[0], "link_in": None}]
    for i in range(1, len(node_chain)):
        curr, parent, l_in = node_chain[i], node_chain[i-1], ""
        p = prev.get(curr)
        if p and p[0] == parent: l_in = p[1]
        path.append({"node": curr, "link_in": l_in})
    return path

def _assign_nodes_to_sources(topo_adj, reservoirs):
    """Assigne chaque nœud à la source la plus proche topologiquement."""
    sources = sorted([str(x) for x in (reservoirs or []) if str(x) in topo_adj])
    if not sources: return {}
    owner, distance, q = {}, {}, deque()
    for s in sources: owner[s], distance[s] = s, 0; q.append(s)
    while q:
        node = q.popleft()
        base_dist, src = distance.get(node, 0), owner.get(node)
        for edge in topo_adj.get(node, []):
            nxt = str(edge.get("node"))
            if nxt not in owner:
                owner[nxt], distance[nxt] = src, base_dist + 1; q.append(nxt)
            elif distance.get(nxt, 10**9) == base_dist + 1 and str(src) < str(owner.get(nxt)):
                owner[nxt] = src
    return owner

def _distribution_active_indices_by_source(reservoirs, topo_adj, link_meta, flow_ts, time_steps):
    """Identifie les pas de temps où chaque source est active hydrauliquement."""
    def _series_for_link(link_id):
        if link_id in flow_ts: return flow_ts.get(link_id) or []
        lid = str(link_id)
        if lid in flow_ts: return flow_ts.get(lid) or []
        try:
            lid_i = int(float(lid))
            if lid_i in flow_ts: return flow_ts.get(lid_i) or []
            if str(lid_i) in flow_ts: return flow_ts.get(str(lid_i)) or []
        except: pass
        return []
    by_source, sources = {}, [str(x) for x in (reservoirs or [])]
    for src in sources:
        c_links, active = {str(e.get("link_id")) for e in topo_adj.get(src, []) if e.get("link_id")}, []
        for t in range(max(0, int(time_steps or 0))):
            is_active = False
            for lid in c_links:
                series = _series_for_link(lid)
                if t < len(series) and math.isfinite(float(series[t])) and abs(float(series[t])) > 1e-12:
                    is_active = True; break
            if is_active: active.append(t)
        if not active: active = list(range(max(0, int(time_steps or 0))))
        by_source[src] = active
    return by_source

def _ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True); return path

def _safe_write_csv(path: Path, rows: List[List[str]]) -> str:
    _ensure_dir(path.parent)
    with path.open("w", newline="", encoding="utf-8") as f: csv.writer(f).writerows(rows)
    return str(path)

def _try_plot_line(path: Path, title: str, x: List[float], y: List[float], ylabel: str, xlabel: str = None, segment_labels: List[str] = None) -> bool:
    """Tente de tracer une courbe de performance temporelle ou spatiale."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from scipy.interpolate import UnivariateSpline
        from core.plot_layout import create_flexible_figure
        from core.branding import add_branding_header
    except: return False
    axes_dict = create_flexible_figure(profile="STANDARD", figsize=(8, 6), dpi=100)
    fig, ax = axes_dict["fig"], axes_dict["map"]
    ax_head, ax_foot = axes_dict.get("header"), axes_dict.get("footer")
    x_arr, y_arr = np.asarray(x), np.asarray(y)
    if len(x) > 5:
        try: y_smooth = UnivariateSpline(x_arr, y_arr, s=1.0)(x_arr)
        except: y_smooth = y_arr
    else: y_smooth = y_arr
    ax.plot(x, y_smooth, color='#1f77b4', linewidth=2.2, alpha=0.9, marker='o', markersize=4, markevery=5, markeredgecolor='white', markeredgewidth=0.5)
    if segment_labels and len(segment_labels) == len(x):
        for i, (xi, yi, label) in enumerate(zip(x, y_smooth, segment_labels)):
            if i % max(1, len(x)//8) == 0 or i == len(x)-1:
                ax.annotate(label, xy=(xi, yi), xytext=(0, 10), textcoords='offset points', fontsize=7, ha='center', bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor='#1d4ed8', alpha=0.85), arrowprops=dict(arrowstyle='->', color='#1d4ed8', lw=1))
    ax.set_xlabel(xlabel or ("Cumulative Distance (km)" if "profile" in title.lower() or "drop" in title.lower() else "Time (h)"), fontsize=10, fontweight='medium', labelpad=6)
    ax.set_ylabel(ylabel, fontsize=10, fontweight='medium', labelpad=6)
    ax.grid(True, alpha=0.25, linestyle='-', linewidth=0.5)
    if ax_head: ax_head.text(0.5, 0.5, title.upper(), ha='center', va='center', fontsize=11, fontweight='bold', transform=ax_head.transAxes)
    else: ax.set_title(title)
    if ax_foot: add_branding_header(fig, ax=ax_foot)
    else: add_branding_header(fig, ax)
    fig.savefig(path, dpi=300, bbox_inches='tight', pad_inches=0.02, facecolor='white'); plt.close(fig); return True

def _try_plot_scatter(path: Path, title: str, x: List[float], y: List[float], xlabel: str, ylabel: str, labels: List[str] = None, pressure_min: float = None, pressure_max: float = None, velocity_min: float = None, velocity_max: float = None) -> bool:
    """Tente de tracer un graphe de dispersion (crossing) des résultats."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import matplotlib.patches as mpatches
        from core.plot_layout import create_flexible_figure
        from core.branding import add_branding_header
    except: return False
    axes_dict = create_flexible_figure(profile="STANDARD", figsize=(10, 8), dpi=100)
    fig, ax = axes_dict["fig"], axes_dict["map"]
    ax_head, ax_foot, colors = axes_dict.get("header"), axes_dict.get("footer"), []
    for px, vy in zip(x, y):
        if (pressure_min is not None and px < pressure_min) or (pressure_max is not None and px > pressure_max): colors.append('#dc2626')
        elif (velocity_min is not None and vy < velocity_min) or (velocity_max is not None and vy > velocity_max): colors.append('#f59e0b')
        else: colors.append('#1d4ed8')
    ax.scatter(x, y, s=60, alpha=0.75, c=colors, edgecolors='white', linewidth=1)
    if labels and len(labels) == len(x):
        for i, (xi, yi, label) in enumerate(zip(x, y, labels)):
            if i % max(1, len(x)//10) == 0 or i == len(x)-1:
                ax.annotate(label, xy=(xi, yi), xytext=(8, 8), textcoords='offset points', fontsize=7, ha='left', bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor='#1d4ed8', alpha=0.85), arrowprops=dict(arrowstyle='->', color='#1d4ed8', lw=1))
    for v, c, lb in [(pressure_min, '#dc2626', 'Pmin'), (pressure_max, '#dc2626', 'Pmax')]:
        if v is not None: ax.axvline(x=v, color=c, linestyle='--', linewidth=1.5, alpha=0.7, label=f'{lb} ({v}m)')
    for v, c, lb in [(velocity_min, '#f59e0b', 'Vmin'), (velocity_max, '#f59e0b', 'Vmax')]:
        if v is not None: ax.axhline(y=v, color=c, linestyle='--', linewidth=1.5, alpha=0.7, label=f'{lb} ({v}m/s)')
    ax.set_xlabel(xlabel, fontsize=10, fontweight='medium', labelpad=6)
    ax.set_ylabel(ylabel, fontsize=10, fontweight='medium', labelpad=6)
    ax.grid(True, alpha=0.25, linestyle='-', linewidth=0.5)
    blue_c, red_c, ora_c = colors.count('#1d4ed8'), colors.count('#dc2626'), colors.count('#f59e0b')
    leg = []
    if blue_c: leg.append(mpatches.Patch(facecolor='#1d4ed8', alpha=0.75, label=f'Compliant (n={blue_c})'))
    if red_c: leg.append(mpatches.Patch(facecolor='#dc2626', alpha=0.75, label=f'Pressure non-compliant (n={red_c})'))
    if ora_c: leg.append(mpatches.Patch(facecolor='#f59e0b', alpha=0.75, label=f'Velocity non-compliant (n={ora_c})'))
    if leg: ax.legend(handles=leg, loc='upper right', fontsize=8, framealpha=0.95)
    t = "PRESSURE/VELOCITY IMBALANCE" if "desequilibre" in title.lower() else title.upper()
    if ax_head: ax_head.text(0.5, 0.5, t, ha='center', va='center', fontsize=11, fontweight='bold', transform=ax_head.transAxes)
    else: ax.set_title(title)
    if ax_foot: add_branding_header(fig, ax=ax_foot)
    else: add_branding_header(fig, ax)
    fig.savefig(path, dpi=300, bbox_inches='tight', pad_inches=0.02, facecolor='white'); plt.close(fig); return True
