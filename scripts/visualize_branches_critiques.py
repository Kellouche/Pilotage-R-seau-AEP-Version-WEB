#!/usr/bin/env python3
"""
Profils critiques - scenarios hydrauliques reels:
1) Chaque reservoir agit seul (autres reservoirs hors service).
2) Tous reservoirs actifs ensemble.

Usage:
  python scripts/visualize_branches_critiques.py projects/AKID_LOTFI --top-per-zone 5
"""

from __future__ import annotations

import argparse
import csv
import math
import tempfile
from pathlib import Path
import shutil
import sys

# Configuration matplotlib pour environnement web (backend non-GUI)
import matplotlib
matplotlib.use('Agg')

import matplotlib.pyplot as plt
import matplotlib as mpl
import pandas as pd

from core.branding import AUTHOR_NAME, PROGRAM_NAME, add_branding_header
from core.plot_layout import create_standard_figure, apply_standard_layout, tighten_axes
from core.epanet_interface import charger_reseau, lancer_simulation
from core.network_inventory import demand_junction_ids
from core.performance_curves import (
    _assign_nodes_to_sources,
    _build_topology_with_lengths,
    _distribution_active_indices_by_source,
    _shortest_path,
)
from core.pressure_loss_profiles import (
    export_profiles_csv,
    load_profiles_from_branch_data,
    plot_pressure_loss_profiles,
)

# Configuration globale des polices pour les graphiques
# Utiliser les paramètres directs (fontsize, fontweight) au lieu de fontdict
TITLE_FONTSIZE = 13
TITLE_FONTWEIGHT = 'bold'
SUBTITLE_FONTSIZE = 11
LABEL_FONTSIZE = 10
LEGEND_FONTSIZE = 8

# Longueur max des titres avant retour à la ligne
MAX_TITLE_LENGTH = 60

# Couleurs professionnelles - palette cohérente pour présentations techniques
ZONE_COLORS = [
    "#1e40af",  # Bleu foncé professionnel
    "#0d9488",  # Teal
    "#6366f1",  # Indigo
    "#0891b2",  # Cyan
    "#8b5cf6",  # Violet
    "#14b8a6",  # Teal clair
]

# Configuration matplotlib globale - Style professionnel
mpl.rcParams['font.family'] = 'DejaVu Sans'
mpl.rcParams['axes.titleweight'] = 'bold'
mpl.rcParams['axes.labelweight'] = 'normal'
mpl.rcParams['figure.titleweight'] = 'bold'
mpl.rcParams['axes.linewidth'] = 1.2
mpl.rcParams['grid.alpha'] = 0.3
mpl.rcParams['grid.linewidth'] = 0.5

REPORT_FIGSIZE = (14.8, 8.2)


def _wrap_title(title: str, max_len: int = MAX_TITLE_LENGTH) -> str:
    """Coupe un titre long en plusieurs lignes."""
    if len(title) <= max_len:
        return title
    words = title.split()
    lines = []
    current_line = []
    current_len = 0
    for word in words:
        if current_len + len(word) + 1 > max_len and current_line:
            lines.append(" ".join(current_line))
            current_line = [word]
            current_len = len(word)
        else:
            current_line.append(word)
            current_len += len(word) + 1
    if current_line:
        lines.append(" ".join(current_line))
    return "\n".join(lines)


def _safe_name(name: str) -> str:
    out = []
    for ch in str(name):
        if ch.isalnum() or ch in ("_", "-", "."):
            out.append(ch)
        else:
            out.append("_")
    return "".join(out)


def _norm_id(value: str) -> str:
    return str(value or "").strip().lower()


def parse_inp_coordinates(inp_file: Path) -> dict[str, tuple[float, float]]:
    coordinates = {}
    reading = False
    with inp_file.open("r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            line = raw.strip()
            if line == "[COORDINATES]":
                reading = True
                continue
            if line.startswith("[") and reading:
                break
            if reading and line and not line.startswith(";"):
                parts = line.split()
                if len(parts) >= 3:
                    coordinates[parts[0]] = (float(parts[1]), float(parts[2]))
    return coordinates


def parse_section_ids(inp_file: Path, section_name: str) -> list[str]:
    ids = []
    reading = False
    with inp_file.open("r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            line = raw.strip()
            if line == section_name:
                reading = True
                continue
            if line.startswith("[") and reading:
                break
            if reading and line and not line.startswith(";"):
                ids.append(line.split()[0])
    return ids


def parse_links(inp_file: Path, section_name: str) -> list[tuple[str, str, str]]:
    links = []
    reading = False
    with inp_file.open("r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            line = raw.strip()
            if line == section_name:
                reading = True
                continue
            if line.startswith("[") and reading:
                break
            if reading and line and not line.startswith(";"):
                parts = line.split()
                if len(parts) >= 3:
                    links.append((parts[0], parts[1], parts[2]))
    return links


def _links_touching_reservoirs(inp_file: Path, reservoirs: set[str]) -> set[str]:
    links = []
    for section in ("[PIPES]", "[PUMPS]", "[VALVES]"):
        links.extend(parse_links(inp_file, section))
    to_close = set()
    for lid, n1, n2 in links:
        if n1 in reservoirs or n2 in reservoirs:
            to_close.add(lid)
    return to_close


def _write_inp_with_closed_links(
    base_inp: Path,
    output_inp: Path,
    links_to_close: set[str],
    links_to_open: set[str] | None = None,
):
    text = base_inp.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()

    status_start = None
    status_end = None
    for i, ln in enumerate(lines):
        if ln.strip().upper() == "[STATUS]":
            status_start = i
            continue
        if status_start is not None and i > status_start and ln.strip().startswith("["):
            status_end = i
            break
    if status_start is not None and status_end is None:
        status_end = len(lines)

    close_set = set(links_to_close or set())
    open_set = set(links_to_open or set()) - close_set
    close_rows = [f"{lid:>12}   Closed" for lid in sorted(close_set)]
    open_rows = [f"{lid:>12}   Open" for lid in sorted(open_set)]

    if status_start is None:
        insert_at = len(lines)
        for i, ln in enumerate(lines):
            if ln.strip().upper() == "[END]":
                insert_at = i
                break
        block = [
            "",
            "[STATUS]",
            ";------------------------------------------------------------------",
            "; link              Setting",
            "; ID",
            ";------------------------------------------------------------------",
        ] + close_rows + open_rows + [""]
        lines = lines[:insert_at] + block + lines[insert_at:]
    else:
        old_block = lines[status_start:status_end]
        keep = []
        for ln in old_block:
            s = ln.strip()
            if not s or s.startswith(";") or s.upper() == "[STATUS]":
                keep.append(ln)
                continue
            parts = s.split()
            lid = parts[0] if parts else ""
            if lid in close_set or lid in open_set:
                continue
            keep.append(ln)
        if keep and keep[-1].strip() and not keep[-1].strip().startswith(";"):
            keep.append("")
        keep.extend(close_rows + open_rows)
        lines = lines[:status_start] + keep + lines[status_end:]

    output_inp.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _simulate_profiles_for_sources(inp_path: Path, active_sources: list[str]):
    wn = charger_reseau(str(inp_path))
    try:
        results = lancer_simulation(wn)
        hours = results.get("time", {}).get("hours", [])
        pressure_ts = results.get("node", {}).get("pressure_ts", {})
        head_ts = results.get("node", {}).get("head_ts", {})
        flow_ts = results.get("link", {}).get("flowrate_ts", {})
        topo_adj, link_meta = _build_topology_with_lengths(wn)
        all_nodes = [str(x) for x in wn.getNodeNameID()]
        all_junctions = list(wn.getNodeJunctionNameID())
        demand_nodes = demand_junction_ids(wn)
        target_nodes = demand_nodes if demand_nodes else all_junctions
        elevations = [float(x) for x in wn.getNodeElevations()]
        elev_by_node = {all_nodes[i]: elevations[i] for i in range(min(len(all_nodes), len(elevations)))}
    finally:
        wn.unload()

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

    def _flow_at(link_id, idx):
        series = _series_for_link(link_id)
        if not series or idx >= len(series):
            return None
        try:
            return float(series[idx])
        except Exception:
            return None

    active_links = set()
    for lid, series in (flow_ts or {}).items():
        has_flow = False
        for v in (series or []):
            try:
                fv = float(v)
            except Exception:
                continue
            if math.isfinite(fv) and abs(fv) > 1e-9:
                has_flow = True
                break
        if has_flow:
            active_links.add(str(lid))

    topo_adj_active = {}
    if active_links:
        for node, edges in topo_adj.items():
            kept = [e for e in edges if str(e.get("link_id", "")) in active_links]
            if kept:
                topo_adj_active[node] = kept
    else:
        topo_adj_active = topo_adj

    source_owner = _assign_nodes_to_sources(topo_adj_active, active_sources)
    active_idx_by_source = _distribution_active_indices_by_source(
        reservoirs=active_sources,
        topo_adj=topo_adj_active,
        link_meta=link_meta,
        flow_ts=flow_ts,
        time_steps=len(hours),
    )

    # Filtrer les terminaux non accessibles dans la topologie active
    reachable = set()
    if topo_adj_active:
        queue = [str(s) for s in active_sources if str(s) in topo_adj_active]
        visited = set(queue)
        while queue:
            node = queue.pop(0)
            reachable.add(node)
            for edge in topo_adj_active.get(node, []):
                nxt = str(edge.get("node"))
                if nxt and nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
    if reachable:
        target_nodes = [n for n in target_nodes if str(n) in reachable]

    degree_map = {node: len(topo_adj_active.get(node, [])) for node in topo_adj_active.keys()}
    terminals = [n for n in set(target_nodes) if degree_map.get(n, 0) <= 1]

    branches = {}
    for terminal in sorted(terminals):
        src = source_owner.get(terminal)
        if not src:
            continue
        path = _shortest_path(topo_adj_active, src, terminal)
        if not path:
            continue
        p_src = pressure_ts.get(src, [])
        p_term = pressure_ts.get(terminal, [])
        m = min(len(p_src), len(p_term))
        if m <= 0:
            continue
        active_idx = [i for i in (active_idx_by_source.get(src, []) or []) if i < m]
        valid_idx = [i for i in active_idx if _valid_p(p_src[i]) and _valid_p(p_term[i])]
        if not valid_idx:
            valid_idx = [i for i in range(m) if _valid_p(p_src[i]) and _valid_p(p_term[i])]
        if not valid_idx:
            continue
        elev_src = float(elev_by_node.get(str(src), 0.0))
        elev_term = float(elev_by_node.get(str(terminal), 0.0))
        worst_i = max(
            valid_idx,
            key=lambda i: (float(p_src[i]) + elev_src) - (float(p_term[i]) + elev_term),
        )

        # Build branch profile at worst hour, then use the first downstream
        # distribution node as pressure reference (not the reservoir).
        path_rows = []
        cumulative_m = 0.0
        invalid_path = False
        for idx, step in enumerate(path):
            node = step["node"]
            link_name = None
            if idx > 0:
                lid = step["link_in"]
                link_name = lid
                flow_val = _flow_at(link_name, worst_i)
                if flow_val is None or not math.isfinite(flow_val) or abs(flow_val) <= 1e-9:
                    invalid_path = True
                    break
                cumulative_m += float(link_meta.get(lid, {}).get("length", 0.0))
            pn = float(pressure_ts.get(node, [float("nan")])[worst_i])
            if not _valid_p(pn):
                continue
            if pn < 0.0:
                pn = 0.0
            hn = float(pn) + float(elev_by_node.get(str(node), 0.0))
            if node in head_ts and worst_i < len(head_ts[node]):
                hn = float(head_ts[node][worst_i])
                pn = hn - float(elev_by_node.get(str(node), 0.0))
            path_rows.append(
                {
                    "source": src,
                    "cible": terminal,
                    "heure_h": float(hours[worst_i]) if worst_i < len(hours) else 0.0,
                    "noeud": node,
                    "segment": link_name or node,
                    "distance_km": cumulative_m / 1000.0,
                    "pression_m": pn,
                    "charge_m": hn,
                    "chute_pression_m": 0.0,
                }
            )
        if invalid_path:
            continue
        if path_rows:
            start_idx = None
            for i, r in enumerate(path_rows):
                if str(r.get("noeud")) != str(src):
                    start_idx = i
                    break
            if start_idx is None:
                continue
            rows = path_rows[start_idx:]
            h0 = float(rows[0]["charge_m"])
            for r in rows:
                r["chute_pression_m"] = max(0.0, h0 - float(r["charge_m"]))
            h_end = float(rows[-1]["charge_m"]) if rows else h0
            max_drop = max(r["chute_pression_m"] for r in rows) if rows else 0.0
            length_km = max(r["distance_km"] for r in rows) if rows else 0.0
            branches[terminal] = {
                "source": src,
                "rows": rows,
                "head_start_m": h0,
                "head_end_m": h_end,
                "delta_h_total_m": max(0.0, h0 - h_end),
                "max_drop": max_drop,
                "length_km": length_km,
            }
    return branches


def _valid_p(v):
    try:
        x = float(v)
    except Exception:
        return False
    return x == x and abs(x) < 1e6


def _select_top(branches: dict, top_per_zone: int):
    # Keep any physically non-zero drop; avoid showing 0.000 m artefacts.
    min_drop_m = 1e-3
    grouped = {}
    all_by_src = {}
    for target, b in branches.items():
        src = str(b.get("source", ""))
        if not src:
            continue
        max_drop = float(b.get("max_drop", 0.0) or 0.0)
        if not math.isfinite(max_drop):
            continue
        all_by_src.setdefault(src, []).append((target, max_drop, float(b["length_km"])))
        # Exclude anything that would print as 0.000 m.
        if max_drop < min_drop_m or round(max_drop, 3) <= 0.0:
            continue
        grouped.setdefault(src, []).append((target, max_drop, float(b["length_km"])))
    # Safety fallback: if a source has drops > 0 but all were filtered by formatting/noise,
    # keep its best strictly positive branch so the source is not hidden.
    for src, items in all_by_src.items():
        if src in grouped and grouped[src]:
            continue
        positive = [x for x in items if float(x[1]) > 0.0]
        if positive:
            best = max(positive, key=lambda x: float(x[1]))
            grouped[src] = [best]
    for src in grouped:
        grouped[src].sort(key=lambda x: x[1], reverse=True)
        grouped[src] = grouped[src][: max(1, int(top_per_zone))]
    return grouped


def _draw_map(
    output_png: Path,
    output_txt: Path,
    title: str,
    coordinates: dict[str, tuple[float, float]],
    pipes: list[tuple[str, str, str]],
    pumps: list[tuple[str, str, str]],
    valves: list[tuple[str, str, str]],
    reservoirs: list[str],
    tanks: list[str],
    branches: dict,
    selected: dict[str, list[tuple[str, float, float]]],
    scenario_name: str | None = None,
    add_title: bool = True,
    add_branding: bool = True,
):
    # Remove stale artifacts first so users never read old content.
    try:
        output_png.unlink(missing_ok=True)
    except Exception:
        pass
    try:
        output_txt.unlink(missing_ok=True)
    except Exception:
        pass

    fig, ax, ax_leg = create_standard_figure(has_legend=False)
    if add_title:
        title_txt = f"{title} | Scenario: {scenario_name}" if scenario_name else title
        ax.set_title(_wrap_title(title_txt), fontsize=TITLE_FONTSIZE, fontweight=TITLE_FONTWEIGHT, pad=12)
    fit_x = []
    fit_y = []

    for _, n1, n2 in pipes:
        if n1 in coordinates and n2 in coordinates:
            x1, y1 = coordinates[n1]
            x2, y2 = coordinates[n2]
            ax.plot([x1, x2], [y1, y2], color="#94a3b8", linewidth=1.0, alpha=0.6, zorder=1)
    ax.scatter(
        [xy[0] for xy in coordinates.values()],
        [xy[1] for xy in coordinates.values()],
        c="#64748b",
        s=12,
        alpha=0.5,
        zorder=2,
    )

    legend_handles = []
    legend_labels = []

    # Organes speciaux (seulement presents)
    if reservoirs:
        rx = [coordinates[n][0] for n in reservoirs if n in coordinates]
        ry = [coordinates[n][1] for n in reservoirs if n in coordinates]
        if rx:
            fit_x.extend(rx)
            fit_y.extend(ry)
            h = ax.scatter(rx, ry, marker="s", c="#0f766e", s=100, edgecolors="#134e4a", linewidth=1.0, zorder=7)
            legend_handles.append(h); legend_labels.append("Reservoirs")
    if tanks:
        tx = [coordinates[n][0] for n in tanks if n in coordinates]
        ty = [coordinates[n][1] for n in tanks if n in coordinates]
        if tx:
            fit_x.extend(tx)
            fit_y.extend(ty)
            h = ax.scatter(tx, ty, marker="D", c="#0369a1", s=90, edgecolors="#164e63", linewidth=1.0, zorder=7)
            legend_handles.append(h); legend_labels.append("Tanks")
    pump_x, pump_y = [], []
    for _, n1, n2 in pumps:
        if n1 in coordinates and n2 in coordinates:
            x1, y1 = coordinates[n1]; x2, y2 = coordinates[n2]
            pump_x.append((x1 + x2) * 0.5); pump_y.append((y1 + y2) * 0.5)
    if pump_x:
        h = ax.scatter(pump_x, pump_y, marker="^", c="#b91c1c", s=100, edgecolors="#7f1d1d", linewidth=1.0, zorder=7)
        legend_handles.append(h); legend_labels.append("Pumps")
    valve_x, valve_y = [], []
    for _, n1, n2 in valves:
        if n1 in coordinates and n2 in coordinates:
            x1, y1 = coordinates[n1]; x2, y2 = coordinates[n2]
            valve_x.append((x1 + x2) * 0.5); valve_y.append((y1 + y2) * 0.5)
    if valve_x:
        h = ax.scatter(valve_x, valve_y, marker="P", c="#9333ea", s=100, edgecolors="#581c87", linewidth=1.0, zorder=7)
        legend_handles.append(h); legend_labels.append("Valves")

    zone_colors = ZONE_COLORS
    prof_legend = False
    source_legend_handles = []
    source_legend_labels = []
    min_drop_m = 1e-3
    for zidx, src in enumerate(sorted(selected.keys())):
        src_profiles = [
            x
            for x in list(selected.get(src, []))
            if math.isfinite(float(x[1])) and float(x[1]) >= min_drop_m and round(float(x[1]), 3) > 0.0
        ]
        if not src_profiles:
            continue
        color = zone_colors[zidx % len(zone_colors)]
        # Entree de legende par source (utile surtout pour le cas ensemble).
        h_src = ax.plot([], [], color=color, linewidth=2.0)[0]
        source_legend_handles.append(h_src)
        source_legend_labels.append(f"Profiles from {src}")
        for pidx, (target, _md, _l) in enumerate(src_profiles, start=1):
            rows = branches[target]["rows"]
            xs = [coordinates[r["noeud"]][0] for r in rows if r["noeud"] in coordinates]
            ys = [coordinates[r["noeud"]][1] for r in rows if r["noeud"] in coordinates]
            if len(xs) < 2:
                continue
            fit_x.extend(xs)
            fit_y.extend(ys)
            label = "Critical profiles" if not prof_legend else None
            prof_legend = True
            ax.plot(xs, ys, color=color, linewidth=2.0, alpha=0.9, zorder=6, label=label)
            ex, ey = xs[-1], ys[-1]
            ax.scatter(ex, ey, c=color, s=80, marker="*", edgecolors="white", linewidth=0.8, zorder=8)
            ax.annotate(
                f"{src}-P{pidx}",
                (ex, ey),
                xytext=(5, -10),
                textcoords="offset points",
                fontsize=7,
                color=color,
                fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.15", facecolor="white", alpha=0.9, edgecolor=color),
            )

    h_full = ax.plot([], [], color="#94a3b8", linewidth=1.0, alpha=0.6)[0]
    legend_handles.insert(0, h_full); legend_labels.insert(0, "Full network")
    h_nodes = ax.scatter([], [], c="#6b7280", s=7, alpha=0.45)
    legend_handles.insert(1, h_nodes); legend_labels.insert(1, "Other junctions")
    if prof_legend:
        h_prof = ax.plot([], [], color=zone_colors[0], linewidth=2.0)[0]
        legend_handles.append(h_prof); legend_labels.append("Critical profiles")
    if source_legend_handles:
        legend_handles.extend(source_legend_handles)
        legend_labels.extend(source_legend_labels)
    ax.legend(
        legend_handles,
        legend_labels,
        loc="upper right",
        bbox_to_anchor=(0.98, 0.98),
        ncol=min(3, max(1, len(legend_labels))),
        borderaxespad=0.3,
        fontsize=LEGEND_FONTSIZE,
        framealpha=0.95,
        fancybox=False,
        edgecolor="#cccccc",
        shadow=False,
    )

    if fit_x and fit_y:
        xmin, xmax = min(fit_x), max(fit_x)
        ymin, ymax = min(fit_y), max(fit_y)
        all_x = [xy[0] for xy in coordinates.values()] if coordinates else fit_x
        all_y = [xy[1] for xy in coordinates.values()] if coordinates else fit_y
        network_xspan = max(1.0, max(all_x) - min(all_x))
        network_yspan = max(1.0, max(all_y) - min(all_y))
        xspan = max(1.0, xmax - xmin)
        yspan = max(1.0, ymax - ymin)
        pad_x = max(0.02 * network_xspan, 0.08 * xspan)
        pad_y = max(0.02 * network_yspan, 0.08 * yspan)
        ax.set_xlim(xmin - pad_x, xmax + pad_x)
        ax.set_ylim(ymin - pad_y, ymax + pad_y)
    elif coordinates:
        xs = [xy[0] for xy in coordinates.values()]
        ys = [xy[1] for xy in coordinates.values()]
        xmin, xmax = min(xs), max(xs)
        ymin, ymax = min(ys), max(ys)
        xspan = max(1.0, xmax - xmin)
        yspan = max(1.0, ymax - ymin)
        ax.set_xlim(xmin - 0.005 * xspan, xmax + 0.005 * xspan)
        ax.set_ylim(ymin - 0.005 * yspan, ymax + 0.005 * yspan)
    # If no profile was plotted, state it explicitly on the figure.
    if not prof_legend:
        ax.text(
            0.5,
            0.03,
            "Aucun profil critique significatif pour ce scenario (chute arrondie <= 0.000 m).",
            transform=ax.transAxes,
            ha="center",
            va="bottom",
            fontsize=9,
            color="#374151",
            bbox={"facecolor": "white", "edgecolor": "#9ca3af", "alpha": 0.9, "boxstyle": "round,pad=0.25"},
            zorder=20,
        )

    ax.set_aspect("equal", adjustable="box")
    tighten_axes(ax, x_pad=0.0, y_pad=0.0)
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_linewidth(1.0)
        spine.set_color("#64748b")
    # Branding standardisé au-dessus du cadre (à l'extérieur)
    if add_branding:
        add_branding_header(fig, ax)
    apply_standard_layout(fig)
    fig.savefig(output_png, dpi=300)
    plt.close(fig)

    with output_txt.open("w", encoding="utf-8", newline="") as f:
        f.write(f"{title}\n")
        f.write(f"Programme: {PROGRAM_NAME}\n")
        f.write(f"Auteur: {AUTHOR_NAME}\n")
        if scenario_name:
            f.write(f"Scenario: {scenario_name}\n")
        f.write(f"Generated at: {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("=" * 80 + "\n\n")
        if not selected:
            f.write("Aucun profil retenu.\n")
        selected_by_lower = {_norm_id(k): list(v or []) for k, v in dict(selected or {}).items()}
        for src in sorted(reservoirs):
            src_profiles_raw = selected_by_lower.get(_norm_id(src), [])
            src_profiles = [
                x
                for x in list(src_profiles_raw)
                if math.isfinite(float(x[1])) and float(x[1]) >= 1e-3 and round(float(x[1]), 3) > 0.0
            ]
            if not src_profiles:
                f.write(f"Zone source: {src}\n")
                f.write("  Aucun profil critique significatif (chute arrondie > 0.000 m).\n\n")
                continue
            f.write(f"Zone source: {src}\n")
            for idx, (target, max_drop, length) in enumerate(src_profiles, start=1):
                rate = (max_drop / length) if length > 0 else 0.0
                b = branches.get(target, {}) or {}
                h_start = float(b.get("head_start_m", 0.0) or 0.0)
                h_end = float(b.get("head_end_m", 0.0) or 0.0)
                d_h = float(b.get("delta_h_total_m", max_drop) or 0.0)
                f.write(f"  Profil #{idx}: {target}\n")
                f.write(f"    Charge amont: {h_start:.3f} m\n")
                f.write(f"    Charge aval: {h_end:.3f} m\n")
                f.write(f"    ΔH total: {d_h:.3f} m\n")
                f.write(f"    Chute max: {max_drop:.3f} m\n")
                f.write(f"    Longueur: {length:.3f} km\n")
                f.write(f"    Taux de perte: {rate:.2f} m/km\n")
            f.write("\n")


def _export_profile_csv(csv_path: Path, branches: dict, scenario_name: str):
    MAX_PROFILES_PER_SOURCE = 5

    # Construire tous les groupes (source, cible) avec leurs lignes
    from collections import defaultdict
    profile_groups = defaultdict(list)
    for target, data in branches.items():
        src = data.get("source", "")
        for r in data.get("rows", []):
            key = (src, target)
            profile_groups[key].append(
                {
                    "scenario": scenario_name,
                    "source": r["source"],
                    "cible": target,
                    "heure_h": f"{float(r['heure_h']):.2f}",
                    "noeud": r["noeud"],
                    "segment": r.get("segment", r["noeud"]),
                    "distance_km": f"{float(r['distance_km']):.3f}",
                    "pression_m": f"{float(r['pression_m']):.3f}",
                    "chute_pression_m": f"{float(r['chute_pression_m']):.3f}",
                }
            )

    # Sélectionner les top profils par source (profils complets, pas de troncature)
    filtered_rows = []
    if profile_groups:
        # Grouper par source, trier par chute max décroissante, garder les top N profils
        by_source = defaultdict(list)
        for (src, cible), rows in profile_groups.items():
            max_chute = max((float(r["chute_pression_m"]) for r in rows), default=0.0)
            by_source[src].append((max_chute, rows))

        for src, profiles in by_source.items():
            profiles.sort(key=lambda x: x[0], reverse=True)
            for _, rows in profiles[:MAX_PROFILES_PER_SOURCE]:
                filtered_rows.extend(rows)

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["scenario", "source", "cible", "heure_h", "noeud", "segment", "distance_km", "pression_m", "chute_pression_m"],
        )
        writer.writeheader()
        writer.writerows(filtered_rows)


def create_map(project_path: Path, output_dir: Path, top_per_zone: int = 5, scenario_name: str | None = None, add_title: bool = True, add_branding: bool = True) -> bool:
    """
    Procedure generique pour tout projet:
    - detecte reservoirs,
    - simule "source seule" (autres reservoirs hors service),
    - simule "ensemble",
    - genere les 3+ cartes/rapports.
    """
    project_path = Path(project_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    inp_files = list((project_path / "data").glob("*.inp"))
    if not inp_files:
        print(f"Erreur: aucun INP dans {project_path / 'data'}")
        return False
    inp_base = inp_files[0]
    profile_dir = project_path / "outputs" / "courbes" / "pression_vitesse"
    profile_dir.mkdir(parents=True, exist_ok=True)

    coordinates = parse_inp_coordinates(inp_base)
    reservoirs = sorted(parse_section_ids(inp_base, "[RESERVOIRS]"))
    tanks = sorted(parse_section_ids(inp_base, "[TANKS]"))
    pipes = parse_links(inp_base, "[PIPES]")
    pumps = parse_links(inp_base, "[PUMPS]")
    valves = parse_links(inp_base, "[VALVES]")
    if not reservoirs:
        print("Erreur: aucun reservoir detecte.")
        return False

    all_res_set = set(reservoirs)
    generated = []

    # Scenarios source seule
    for src in reservoirs:
        inactive = sorted(all_res_set - {src})
        to_close = _links_touching_reservoirs(inp_base, set(inactive))
        # Ensure active source is not accidentally isolated if its link was closed in the base INP.
        to_open = _links_touching_reservoirs(inp_base, {src})
        with tempfile.TemporaryDirectory(prefix="hydropilot_src_") as td:
            inp_case = Path(td) / f"{_safe_name(inp_base.stem)}_{_safe_name(src)}_only.inp"
            _write_inp_with_closed_links(inp_base, inp_case, to_close, links_to_open=to_open)
            branches = _simulate_profiles_for_sources(inp_case, [src])

        selected = _select_top(branches, top_per_zone=top_per_zone)
        suffix = f"source_{_safe_name(src)}"
        png = output_dir / f"branches_critiques_{project_path.name}_{suffix}.png"
        txt = output_dir / f"branches_critiques_{project_path.name}_{suffix}.txt"
        _draw_map(
            output_png=png,
            output_txt=txt,
            title=f"Critical Profiles - Source only (others off): {src} - {project_path.name}",
            coordinates=coordinates,
            pipes=pipes,
            pumps=pumps,
            valves=valves,
            reservoirs=[src],
            tanks=tanks,
            branches=branches,
            selected=selected,
            scenario_name=scenario_name,
            add_title=add_title,
            add_branding=add_branding,
        )
        _export_profile_csv(profile_dir / f"profils_chute_pression_{suffix}.csv", branches, scenario_name=f"source_only:{src}")
        generated.append(png)

        # Générer le profil PDC détaillé (chute de pression vs distance)
        try:
            pdc_data = load_profiles_from_branch_data(branches, scenario_name=f"source_only:{src}")
            pdc_png = profile_dir / f"profil_pdc_{suffix}.png"
            plot_pressure_loss_profiles(
                pdc_data,
                source_id=src,
                output_path=pdc_png,
                max_profiles=top_per_zone,
                show_pressure=True,
                show_segments=True,
            )
            generated.append(pdc_png)
            # Export CSV associé
            pdc_csv = profile_dir / f"profil_pdc_{suffix}.csv"
            export_profiles_csv(pdc_data, source_id=src, output_path=pdc_csv, max_profiles=top_per_zone)
            generated.append(pdc_csv)
        except Exception as e:
            print(f"  Avertissement: profil PDC non genere pour {src}: {e}")

    # Scenario ensemble
    branches_all = _simulate_profiles_for_sources(inp_base, reservoirs)
    selected_all = _select_top(branches_all, top_per_zone=top_per_zone)
    png_all = output_dir / f"branches_critiques_{project_path.name}_ensemble.png"
    txt_all = output_dir / f"branches_critiques_{project_path.name}_ensemble.txt"
    _draw_map(
        output_png=png_all,
        output_txt=txt_all,
        title=f"Critical Profiles - Sources together - {project_path.name}",
        coordinates=coordinates,
        pipes=pipes,
        pumps=pumps,
        valves=valves,
        reservoirs=reservoirs,
        tanks=tanks,
        branches=branches_all,
        selected=selected_all,
        scenario_name=scenario_name,
        add_title=add_title,
        add_branding=add_branding,
    )
    _export_profile_csv(profile_dir / "profils_chute_pression_ensemble.csv", branches_all, scenario_name="ensemble")
    generated.append(png_all)

    # Générer les profils PDC détaillés pour le scénario ensemble
    try:
        pdc_data_all = load_profiles_from_branch_data(branches_all, scenario_name="ensemble")
        for src in reservoirs:
            if src in pdc_data_all.get("sources", {}):
                pdc_png = profile_dir / f"profil_pdc_ensemble_{_safe_name(src)}.png"
                plot_pressure_loss_profiles(
                    pdc_data_all,
                    source_id=src,
                    output_path=pdc_png,
                    max_profiles=top_per_zone,
                    show_pressure=True,
                    show_segments=True,
                )
                generated.append(pdc_png)
                # Export CSV associé
                pdc_csv = profile_dir / f"profil_pdc_ensemble_{_safe_name(src)}.csv"
                export_profiles_csv(pdc_data_all, source_id=src, output_path=pdc_csv, max_profiles=top_per_zone)
                generated.append(pdc_csv)
    except Exception as e:
        print(f"  Avertissement: profils PDC ensemble non generes: {e}")

    # Alias standard (pour UI/pipeline): carte ensemble
    std_png = output_dir / f"branches_critiques_{project_path.name}.png"
    std_txt = output_dir / f"branches_critiques_{project_path.name}.txt"
    shutil.copyfile(png_all, std_png)
    shutil.copyfile(txt_all, std_txt)

    print("Cartes generees:")
    for p in generated:
        print(f"- {p}")
    print(f"- {std_png} (alias ensemble)")
    return True


def main():
    parser = argparse.ArgumentParser(description="Profils critiques - simulation source seule / ensemble")
    parser.add_argument("project_path", help="Chemin du projet")
    parser.add_argument("--output", "-o", default=None, help="Dossier de sortie (defaut: outputs/cartes)")
    parser.add_argument("--top-per-zone", type=int, default=5, help="Top profils par zone/source (defaut: 5)")
    args = parser.parse_args()

    project = Path(args.project_path)
    out = Path(args.output) if args.output else project / "outputs" / "cartes"
    ok = create_map(project, out, top_per_zone=args.top_per_zone)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
