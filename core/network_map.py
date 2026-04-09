from pathlib import Path
import warnings

# Configuration matplotlib pour environnement web (backend non-GUI)
import matplotlib
matplotlib.use('Agg')

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.cm import ScalarMappable
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter

from core.branding import AUTHOR_NAME, PROGRAM_NAME, add_branding_header
from core.plot_layout import create_standard_figure, apply_standard_layout, add_slim_colorbar, tighten_axes
from matplotlib.gridspec import GridSpecFromSubplotSpec
from core.epanet_interface import charger_reseau
from core.network_inventory import as_list

DEFAULT_NETWORK_MAP_PATH = "reports/cartes/non_conformite_pression_actuelle.png"
DEFAULT_NETWORK_MAP_FUTURE_PATH = "reports/cartes/non_conformite_pression_futur.png"
REPORT_FIGSIZE = (14.8, 6.6)

# Force a Unicode-capable font so accents render correctly on all maps.
mpl.rcParams["font.family"] = "DejaVu Sans"
mpl.rcParams["axes.unicode_minus"] = False


def _libelle_mode_pompe(mode):
    m = str(mode).strip().lower()
    if m == "onoff":
        return "On/Off"
    if m == "speed":
        return "Variable speed"
    return str(mode)


def _node_coordinates(wn, node_ids):
    coords = wn.getNodeCoordinates()
    x_by_idx = coords.get("x", {})
    y_by_idx = coords.get("y", {})
    out = {}
    for node_id in node_ids:
        idx = int(wn.getNodeIndex(node_id))
        out[node_id] = (float(x_by_idx[idx]), float(y_by_idx[idx]))
    return out


def _link_segments(wn, node_coords):
    link_ids = as_list(wn.getLinkNameID())
    link_nodes_idx = wn.getLinkNodesIndex()
    node_ids = as_list(wn.getNodeNameID())

    pipes = set(as_list(wn.getLinkPipeNameID()))
    pumps = set(as_list(wn.getLinkPumpNameID()))
    valves = set(as_list(wn.getLinkValveNameID()))

    segments = []
    for i, link_id in enumerate(link_ids):
        from_idx, to_idx = int(link_nodes_idx[i][0]), int(link_nodes_idx[i][1])
        from_node = node_ids[from_idx - 1]
        to_node = node_ids[to_idx - 1]
        x1, y1 = node_coords[from_node]
        x2, y2 = node_coords[to_node]
        if link_id in pumps:
            kind = "pump"
        elif link_id in valves:
            kind = "valve"
        elif link_id in pipes:
            kind = "pipe"
        else:
            kind = "link"
        segments.append(
            {
                "kind": kind,
                "x1": x1,
                "y1": y1,
                "x2": x2,
                "y2": y2,
            }
        )
    return segments


def _build_network_geometry(inp_path):
    print(f"[DEBUG] _build_network_geometry: loading {inp_path}")
    wn = charger_reseau(inp_path)
    try:
        node_ids = as_list(wn.getNodeNameID())
        junctions = set(as_list(wn.getNodeJunctionNameID()))
        reservoirs = set(as_list(wn.getNodeReservoirNameID()))
        tanks = set(as_list(wn.getNodeTankNameID()))
        node_coords = _node_coordinates(wn, node_ids)
        segments = _link_segments(wn, node_coords)
    finally:
        wn.unload()
    return {
        "node_ids": node_ids,
        "junctions": junctions,
        "reservoirs": reservoirs,
        "tanks": tanks,
        "node_coords": node_coords,
        "segments": segments,
    }


def _plot_base_network(ax, geometry):
    style_by_link = {
        "pipe": {"color": "#94a3b8", "lw": 1.2, "ls": "-"},
        "pump": {"color": "#b91c1c", "lw": 2.0, "ls": "--"},
        "valve": {"color": "#9333ea", "lw": 1.8, "ls": "-."},
        "link": {"color": "#cbd5e1", "lw": 1.0, "ls": "-"},
    }
    for seg in geometry["segments"]:
        st = style_by_link.get(seg["kind"], style_by_link["link"])
        ax.plot([seg["x1"], seg["x2"]], [seg["y1"], seg["y2"]], **st, zorder=1)


def _plot_nodes_with_rates(ax, geometry, rate_by_node, uniform_junction_color=None):
    bounds = [0, 2, 5, 10, 20, 100]
    colors = ["#1a9850", "#91cf60", "#fee08b", "#f46d43", "#d73027"]
    cmap = ListedColormap(colors)
    norm = BoundaryNorm(bounds, cmap.N)

    jx, jy, jc = [], [], []
    for node in geometry["node_ids"]:
        if node in geometry["junctions"]:
            x, y = geometry["node_coords"][node]
            jx.append(x)
            jy.append(y)
            jc.append(rate_by_node.get(node, 0.0))
    if uniform_junction_color:
        ax.scatter(
            jx,
            jy,
            c=uniform_junction_color,
            s=30,
            marker="o",
            edgecolors="#10151c",
            linewidths=1.0,
            zorder=3,
        )
        legend_junction_color = uniform_junction_color
    else:
        ax.scatter(
            jx,
            jy,
            c=jc,
            cmap=cmap,
            norm=norm,
            s=30,
            marker="o",
            edgecolors="#10151c",
            linewidths=1.0,
            zorder=3,
        )
        legend_junction_color = cmap(norm(70))

    rx, ry = [], []
    tx, ty = [], []
    for node in geometry["node_ids"]:
        x, y = geometry["node_coords"][node]
        if node in geometry["reservoirs"]:
            rx.append(x)
            ry.append(y)
        elif node in geometry["tanks"]:
            tx.append(x)
            ty.append(y)
    if rx:
        ax.scatter(rx, ry, s=64, marker="^", c="#2f6fa6", edgecolors="#1e2430", linewidths=0.8, zorder=4)
    if tx:
        ax.scatter(tx, ty, s=64, marker="s", c="#8f97a8", edgecolors="#1e2430", linewidths=0.8, zorder=4)

    # Dense-map mode: keep only symbols, no node labels/callouts.
    return norm, cmap, legend_junction_color

    # Callouts relatifs au noeud: offsets candidats locaux + anti-chevauchement.
    items = []
    for node in geometry["node_ids"]:
        x, y = geometry["node_coords"][node]
        if node in geometry["junctions"] and node in rate_by_node:
            label = f"{node} {rate_by_node[node]:.1f}%"
        else:
            label = node
        items.append((node, x, y, label))

    x_vals = [x for _, x, _, _ in items]
    y_vals = [y for _, _, y, _ in items]
    x_span = max(1.0, max(x_vals) - min(x_vals))
    y_span = max(1.0, max(y_vals) - min(y_vals))

    # Offsets relatifs (en data units) autour de chaque objet.
    dx_base = 0.045 * x_span
    dy_base = 0.045 * y_span
    candidate_offsets = [
        (0.0, -1.0),
        (0.9, -0.8),
        (-0.9, -0.8),
        (1.1, 0.0),
        (-1.1, 0.0),
        (0.9, 0.8),
        (-0.9, 0.8),
        (0.0, 1.0),
        (1.4, -1.1),
        (-1.4, -1.1),
    ]

    # On traite d'abord les jonctions les plus "importantes" (taux plus élevé).
    items.sort(key=lambda t: rate_by_node.get(t[0], -1.0), reverse=True)
    placed = []
    for _, x, y, label in items:
        txt_len = max(4, len(label))
        est_w = min(0.12 * x_span, max(0.045 * x_span, txt_len * 0.0042 * x_span))
        est_h = max(0.038 * y_span, 0.038 * y_span)
        chosen = None

        for ox, oy in candidate_offsets:
            cx = x + ox * dx_base
            cy = y + oy * dy_base
            overlap = any(
                abs(cx - px) < (est_w + pw) * 0.56 and abs(cy - py) < (est_h + ph) * 0.68
                for px, py, pw, ph in placed
            )
            if not overlap:
                chosen = (cx, cy, ox, oy)
                break

        if chosen is None:
            # fallback: décale verticalement en relatif à l'objet.
            cy = y - 1.6 * dy_base - 0.8 * len(placed) * (0.12 * dy_base)
            chosen = (x, cy, 0.0, -1.6)

        lx, ly, ox, oy = chosen
        placed.append((lx, ly, est_w, est_h))
        ha = "left" if ox > 0.35 else ("right" if ox < -0.35 else "center")

        ax.annotate(
            label,
            xy=(x, y),
            xycoords="data",
            xytext=(lx, ly),
            textcoords="data",
            ha=ha,
            va="center",
            fontsize=8.0,
            color="#1d2430",
            bbox={"facecolor": "white", "edgecolor": "#d1d5db", "alpha": 0.9, "pad": 0.2},
            arrowprops={"arrowstyle": "-", "color": "#6b7280", "lw": 0.7, "alpha": 0.85},
            zorder=5,
        )

    return norm, cmap, legend_junction_color


def _default_legend(cmap, norm, geometry, junction_color=None):
    if junction_color is None:
        junction_color = cmap(norm(70))
    handles = []
    kinds = {seg.get("kind") for seg in geometry.get("segments", [])}
    if "pipe" in kinds:
        handles.append(Line2D([0], [0], color="#97a3b6", lw=2.0, ls="-", label="Pipe"))
    if "pump" in kinds:
        handles.append(Line2D([0], [0], color="#1f77b4", lw=2.8, ls="--", label="Pump"))
    if "valve" in kinds:
        handles.append(Line2D([0], [0], color="#ff8c42", lw=2.4, ls="-.", label="Valve"))
    if geometry.get("junctions"):
        handles.append(
            Line2D(
                [0],
                [0],
                marker="o",
                markersize=8,
                markerfacecolor=junction_color,
                markeredgecolor="#1e2430",
                linestyle="None",
                label="Junction",
            )
        )
    if geometry.get("reservoirs"):
        handles.append(
            Line2D(
                [0],
                [0],
                marker="^",
                markersize=9,
                markerfacecolor="#2f6fa6",
                markeredgecolor="#1e2430",
                linestyle="None",
                label="Reservoir",
            )
        )
    if geometry.get("tanks"):
        handles.append(
            Line2D(
                [0],
                [0],
                marker="s",
                markersize=9,
                markerfacecolor="#8f97a8",
                markeredgecolor="#1e2430",
                linestyle="None",
                label="Tank",
            )
        )
    return handles


def _apply_clear_layout_x(ax):
    ax.set_xscale("linear")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, p: f"{int(v):d}"))


def _apply_fixed_extent(ax, geometry, pad_ratio=0.01):
    xs = [xy[0] for xy in geometry.get("node_coords", {}).values()]
    ys = [xy[1] for xy in geometry.get("node_coords", {}).values()]
    if not xs or not ys:
        return
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)
    xspan = max(1.0, xmax - xmin)
    yspan = max(1.0, ymax - ymin)
    px = xspan * float(pad_ratio)
    py = yspan * float(pad_ratio)
    ax.set_xlim(xmin - px, xmax + px)
    ax.set_ylim(ymin - py, ymax + py)


def _add_simulation_cartouche(ax, meta):
    if not meta:
        return
    lines = []
    dt = meta.get("datetime")
    if dt:
        lines.append(f"Simulation: {dt}")
    if meta.get("scenario"):
        lines.append(f"Scenario: {meta.get('scenario')}")
    if meta.get("mode_pompe"):
        lines.append(f"Pump mode: {_libelle_mode_pompe(meta['mode_pompe'])}")
    if meta.get("consigne") is not None:
        lines.append(f"Setpoint: {meta['consigne']}")
    if meta.get("seuil_min") is not None and meta.get("seuil_max") is not None:
        lines.append(f"Pressure limits: [{meta['seuil_min']}, {meta['seuil_max']}] m")
    if meta.get("steps_valid") is not None and meta.get("steps_total") is not None:
        lines.append(
            f"Valid steps: {meta['steps_valid']}/{meta['steps_total']}"
        )
    if meta.get("seuil_recurrence_pression") is not None and meta.get("seuil_recurrence_energie") is not None:
        lines.append(
            f"Recurrence trigger: P>={meta['seuil_recurrence_pression']}, "
            f"E>={meta['seuil_recurrence_energie']}"
        )
    if not lines:
        return
    ax.text(
        0.99,
        0.01,
        "\n".join(lines),
        transform=ax.transAxes,
        ha="right",
        va="bottom",
        fontsize=8.2,
        color="#111827",
        bbox={"facecolor": "white", "edgecolor": "#9ca3af", "alpha": 0.9, "boxstyle": "round,pad=0.3"},
        zorder=10,
    )


def _add_branding(fig, title_text=None):
    """Ajoute le branding programme/auteur en bas-gauche de la figure."""
    fig.text(
        0.988,
        0.014,
        f"{PROGRAM_NAME} | {AUTHOR_NAME}",
        ha="right",
        va="bottom",
        fontsize=8,
        color="#6b7280",
        fontweight="normal",
    )


def _save_figure(fig, output_path, add_branding=True, add_title=True, add_cartouche=True):
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    apply_standard_layout(fig)
    fig.savefig(out, dpi=300)
    plt.close(fig)
    return str(out)


def export_non_conformity_map(
    inp_path,
    node_non_conformity,
    output_path=DEFAULT_NETWORK_MAP_PATH,
    title="Pressure non-compliance map",
    metadata=None,
    show_non_conformity_scale=True,
    uniform_junction_color=None,
    export_profile="STANDARD",
):
    print(f"[DEBUG] export_non_conformity_map: starting for {output_path}")
    from core.plot_layout import create_flexible_figure
    
    rate_by_node = {item["node"]: float(item["rate_pct"]) for item in node_non_conformity}
    geometry = _build_network_geometry(inp_path)
    
    axes_dict = create_flexible_figure(profile=export_profile)
    fig = axes_dict["fig"]
    ax = axes_dict["map"]
    ax_leg = axes_dict.get("legend")
    ax_head = axes_dict.get("header")
    ax_foot = axes_dict.get("footer")

    _plot_base_network(ax, geometry)
    norm, cmap, junction_legend_color = _plot_nodes_with_rates(
        ax, geometry, rate_by_node, uniform_junction_color=uniform_junction_color
    )
    
    # Gestion du Header
    if ax_head:
        ax_head.text(0.5, 0.5, f"{title.upper()}", ha='center', va='center', 
                     fontsize=12, fontweight='bold', transform=ax_head.transAxes)
    elif "header" not in axes_dict and export_profile == "STANDARD":
        ax.set_title(title)

    # Gestion de la Légende
    if ax_leg is not None:
        ax_leg.legend(
            handles=_default_legend(cmap, norm, geometry, junction_color=junction_legend_color),
            loc="center",
            ncol=4,
            frameon=True,
            framealpha=0.9,
            fontsize=9,
        )
        if show_non_conformity_scale:
            add_slim_colorbar(
                ax,
                ScalarMappable(norm=norm, cmap=cmap),
                "Pressure non-compliance rate (%)",
                width="2.5%",
                pad=0.2,
                ticksize=8,
            )
    else:
        # Si pas d'axe dédié, on tente de mettre la légende sur la carte si ce n'est pas minimal
        if export_profile != "MINIMAL":
            ax.legend(
                handles=_default_legend(cmap, norm, geometry, junction_color=junction_legend_color),
                loc="upper right",
                fontsize=8.5,
            )

    # Gestion du Footer & Branding
    if ax_foot:
        add_branding_header(fig, ax=ax_foot)
        if metadata and metadata.get("datetime"):
            ax_foot.text(0.01, 0.5, f"Sim: {metadata['datetime']}", ha='left', va='center', 
                         fontsize=8, color="#6b7280", transform=ax_foot.transAxes)
    else:
        # Fallback branding discret si pas d'axe footer (sauf minimal)
        if export_profile != "MINIMAL":
            add_branding_header(fig)
    _apply_clear_layout_x(ax)
    _apply_fixed_extent(ax, geometry, pad_ratio=0.005)
    tighten_axes(ax, x_pad=0.0, y_pad=0.0)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("X (m)")
    ax.set_ylabel("Y (plan)")
    ax.grid(True, alpha=0.15, linestyle="--")
    if metadata and metadata.get('show_cartouche'):
        _add_simulation_cartouche(ax, metadata)
    return _save_figure(fig, output_path)


def export_recommended_map(
    inp_path,
    node_non_conformity,
    pressure_diag,
    asset_info,
    agent_recommendations=None,
    output_path=DEFAULT_NETWORK_MAP_FUTURE_PATH,
    title="Target map with recommendations",
    metadata=None,
    export_profile="STANDARD",
):
    from core.plot_layout import create_flexible_figure

    rate_by_node = {item["node"]: float(item["rate_pct"]) for item in node_non_conformity}
    geometry = _build_network_geometry(inp_path)
    
    # Création du layout flexible
    axes_dict = create_flexible_figure(profile=export_profile)
    fig = axes_dict["fig"]
    ax = axes_dict["map"]
    ax_leg = axes_dict.get("legend")
    ax_head = axes_dict.get("header")
    ax_foot = axes_dict.get("footer")

    _plot_base_network(ax, geometry)
    norm, cmap, junction_legend_color = _plot_nodes_with_rates(ax, geometry, rate_by_node)

    proposed_handles = []
    style_by_kind = {
        "pump_vsd": {"marker": "D", "size": 96, "color": "#1565c0", "label": "Recommended booster/VSD"},
        "prv_psv": {"marker": "P", "size": 104, "color": "#d32f2f", "label": "Recommended PRV/PSV"},
        "surge_control": {"marker": "X", "size": 92, "color": "#7c3aed", "label": "Recommended surge protection"},
        "flush": {"marker": "v", "size": 88, "color": "#d97706", "label": "Recommended flushing"},
    }

    plotted_kinds = set()
    plotted_nodes = set()
    recs = list(agent_recommendations or [])
    if not recs:
        under_nodes = [n for n, _ in pressure_diag.get("persistent_under_nodes", [])]
        over_nodes = [n for n, _ in pressure_diag.get("persistent_over_nodes", [])]
        for node in under_nodes[:4]:
            recs.append({"node": node, "kind": "pump_vsd", "label": "Booster/VSD"})
        for node in over_nodes[:4]:
            recs.append({"node": node, "kind": "prv_psv", "label": "PRV/PSV"})

    # Prepare annotation layout
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    placed_bboxes = []
    offset_candidates = [(12, 12), (14, -10), (-70, 12), (-70, -10), (12, 0), (-80, 0), (0, -14), (0, 16)]

    def _place_annotation(xy, text, color):
        for dx, dy in offset_candidates:
            ann = ax.annotate(
                text,
                xy=xy,
                xytext=(dx, dy),
                textcoords='offset points',
                fontsize=8,
                fontweight='bold',
                color='#1f2937',
                bbox=dict(
                    boxstyle='round,pad=0.35',
                    facecolor='white',
                    edgecolor=color,
                    linewidth=1.2,
                    alpha=0.96,
                ),
                arrowprops=dict(
                    arrowstyle='->',
                    color=color,
                    lw=1.1,
                ),
                zorder=7,
            )
            bb = ann.get_window_extent(renderer=renderer).expanded(1.02, 1.08)
            if not any(bb.overlaps(prev) for prev in placed_bboxes):
                placed_bboxes.append(bb)
                return
            ann.remove()
        ann = ax.annotate(
            text,
            xy=xy,
            xytext=offset_candidates[-1],
            textcoords='offset points',
            fontsize=8,
            fontweight='bold',
            color='#1f2937',
            bbox=dict(
                boxstyle='round,pad=0.35',
                facecolor='white',
                edgecolor=color,
                linewidth=1.2,
                alpha=0.96,
            ),
            arrowprops=dict(
                arrowstyle='->',
                color=color,
                lw=1.1,
            ),
            zorder=7,
        )
        placed_bboxes.append(ann.get_window_extent(renderer=renderer))

    from collections import Counter
    kind_counts = Counter()

    for rec in recs:
        node = str(rec.get("node", "")).strip()
        kind = str(rec.get("kind", "")).strip().lower()
        if not node or node not in geometry["node_coords"]:
            continue
        if (node, kind) in plotted_nodes:
            continue
        st = style_by_kind.get(kind)
        if not st:
            continue
        plotted_nodes.add((node, kind))
        plotted_kinds.add(kind)
        kind_counts[kind] += 1
        x, y = geometry["node_coords"][node]
        ax.scatter([x], [y], s=st["size"], marker=st["marker"], c=st["color"], edgecolors="white", linewidths=1.2, zorder=6)
        label = str(rec.get("label") or st["label"]).strip()
        _place_annotation((x, y), f"{node}\n{label}", st["color"])

    for kind in sorted(plotted_kinds):
        st = style_by_kind[kind]
        proposed_handles.append(
            Line2D(
                [0],
                [0],
                marker=st["marker"],
                markersize=8,
                markerfacecolor=st["color"],
                markeredgecolor="white",
                linestyle="None",
                label=st["label"],
            )
        )

    handles = _default_legend(cmap, norm, geometry, junction_color=junction_legend_color) + proposed_handles
    
    # Gestion du Header
    if ax_head:
        ax_head.text(0.5, 0.5, title.upper(), ha='center', va='center', fontsize=12, fontweight='bold', transform=ax_head.transAxes)
    elif "header" not in axes_dict and export_profile == "STANDARD":
        ax.set_title(title)

    if ax_leg is not None:
        ax_leg.legend(
            handles=handles,
            loc="center",
            ncol=5,
            frameon=True,
            framealpha=0.92,
            fontsize=8.5,
        )
        add_slim_colorbar(
            ax,
            ScalarMappable(norm=norm, cmap=cmap),
            "Pressure non-compliance rate (%)",
            width="2.5%",
            pad=0.2,
            ticksize=8,
        )
    else:
        if export_profile != "MINIMAL":
            ax.legend(handles=handles, loc="upper right", fontsize=8.2)

    # Summary box for recommendations
    if kind_counts:
        summary_lines = ["Recommended actions:"]
        for kind in sorted(kind_counts.keys()):
            summary_lines.append(f"- {style_by_kind[kind]['label']}: {kind_counts[kind]}")
        ax.text(
            0.02,
            0.98,
            "\n".join(summary_lines),
            transform=ax.transAxes,
            ha="left",
            va="top",
            fontsize=8.5,
            color="#111827",
            bbox=dict(
                boxstyle="round,pad=0.4",
                facecolor="white",
                edgecolor="#cbd5f5",
                alpha=0.92,
            ),
            zorder=9,
        )

    # Footer & Branding
    if ax_foot:
        add_branding_header(fig, ax=ax_foot)
    elif export_profile != "MINIMAL":
        add_branding_header(fig)
    _apply_clear_layout_x(ax)
    _apply_fixed_extent(ax, geometry, pad_ratio=0.005)
    tighten_axes(ax, x_pad=0.0, y_pad=0.0)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("X (m)")
    ax.set_ylabel("Y (plan)")
    ax.grid(True, alpha=0.15, linestyle="--")
    if metadata and metadata.get('show_cartouche'):
        _add_simulation_cartouche(ax, metadata)
    return _save_figure(fig, output_path)
