"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 27/03/2026
Date de modification : 10/04/2026
Descriptif        : Module d'export des cartes de non-conformité et de recommandations.
"""

from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib as mpl
from matplotlib.cm import ScalarMappable
from matplotlib.lines import Line2D

from core.branding import add_branding_header
from core.plot_layout import create_flexible_figure, add_slim_colorbar, tighten_axes
from core.map_renderer import (
    _build_network_geometry,
    _plot_base_network,
    _plot_nodes_with_rates,
    _default_legend,
    _apply_clear_layout_x,
    _apply_fixed_extent,
    _add_simulation_cartouche,
    _save_figure
)

DEFAULT_NETWORK_MAP_PATH = "reports/cartes/non_conformite_pression_actuelle.png"
DEFAULT_NETWORK_MAP_FUTURE_PATH = "reports/cartes/non_conformite_pression_futur.png"

# Force a Unicode-capable font so accents render correctly on all maps.
mpl.rcParams["font.family"] = "DejaVu Sans"
mpl.rcParams["axes.unicode_minus"] = False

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
    """Génère une carte montrant les taux de non-conformité de pression sur le réseau."""
    rate_by_node = {item["node"]: float(item["rate_pct"]) for item in node_non_conformity}
    geometry = _build_network_geometry(inp_path)
    
    axes_dict = create_flexible_figure(profile=export_profile)
    fig, ax = axes_dict["fig"], axes_dict["map"]
    ax_leg, ax_head, ax_foot = axes_dict.get("legend"), axes_dict.get("header"), axes_dict.get("footer")

    _plot_base_network(ax, geometry)
    norm, cmap, junction_legend_color = _plot_nodes_with_rates(ax, geometry, rate_by_node, uniform_junction_color=uniform_junction_color)
    
    if ax_head:
        ax_head.text(0.5, 0.5, f"{title.upper()}", ha='center', va='center', fontsize=12, fontweight='bold', transform=ax_head.transAxes)
    elif "header" not in axes_dict and export_profile == "STANDARD":
        ax.set_title(title)

    if ax_leg is not None:
        ax_leg.legend(handles=_default_legend(cmap, norm, geometry, junction_color=junction_legend_color), loc="center", ncol=4, frameon=True, framealpha=0.9, fontsize=9)
        if show_non_conformity_scale:
            add_slim_colorbar(ax, ScalarMappable(norm=norm, cmap=cmap), "Pressure non-compliance rate (%)", width="2.5%", pad=0.2, ticksize=8)
    elif export_profile != "MINIMAL":
        ax.legend(handles=_default_legend(cmap, norm, geometry, junction_color=junction_legend_color), loc="upper right", fontsize=8.5)

    if ax_foot:
        add_branding_header(fig, ax=ax_foot)
        if metadata and metadata.get("datetime"):
            ax_foot.text(0.01, 0.5, f"Sim: {metadata['datetime']}", ha='left', va='center', fontsize=8, color="#6b7280", transform=ax_foot.transAxes)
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
    """Génère une carte incluant les recommandations des agents (boosters, PRV, etc.)."""
    rate_by_node = {item["node"]: float(item["rate_pct"]) for item in node_non_conformity}
    geometry = _build_network_geometry(inp_path)
    
    axes_dict = create_flexible_figure(profile=export_profile)
    fig, ax = axes_dict["fig"], axes_dict["map"]
    ax_leg, ax_head, ax_foot = axes_dict.get("legend"), axes_dict.get("header"), axes_dict.get("footer")

    _plot_base_network(ax, geometry)
    norm, cmap, junction_legend_color = _plot_nodes_with_rates(ax, geometry, rate_by_node)

    style_by_kind = {
        "pump_vsd": {"marker": "D", "size": 96, "color": "#1565c0", "label": "Recommended booster/VSD"},
        "prv_psv": {"marker": "P", "size": 104, "color": "#d32f2f", "label": "Recommended PRV/PSV"},
        "surge_control": {"marker": "X", "size": 92, "color": "#7c3aed", "label": "Recommended surge protection"},
        "flush": {"marker": "v", "size": 88, "color": "#d97706", "label": "Recommended flushing"},
    }

    plotted_kinds, plotted_nodes, proposed_handles = set(), set(), []
    recs = list(agent_recommendations or [])
    if not recs:
        for node in [n for n, _ in pressure_diag.get("persistent_under_nodes", [])][:4]:
            recs.append({"node": node, "kind": "pump_vsd", "label": "Booster/VSD"})
        for node in [n for n, _ in pressure_diag.get("persistent_over_nodes", [])][:4]:
            recs.append({"node": node, "kind": "prv_psv", "label": "PRV/PSV"})

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    placed_bboxes, offset_candidates = [], [(12, 12), (14, -10), (-70, 12), (-70, -10), (12, 0), (-80, 0), (0, -14), (0, 16)]

    def _place_annotation(xy, text, color):
        for dx, dy in offset_candidates:
            ann = ax.annotate(text, xy=xy, xytext=(dx, dy), textcoords='offset points', fontsize=8, fontweight='bold', color='#1f2937', bbox=dict(boxstyle='round,pad=0.35', facecolor='white', edgecolor=color, linewidth=1.2, alpha=0.96), arrowprops=dict(arrowstyle='->', color=color, lw=1.1), zorder=7)
            bb = ann.get_window_extent(renderer=renderer).expanded(1.02, 1.08)
            if not any(bb.overlaps(prev) for prev in placed_bboxes):
                placed_bboxes.append(bb); return
            ann.remove()
        ann = ax.annotate(text, xy=xy, xytext=offset_candidates[-1], textcoords='offset points', fontsize=8, fontweight='bold', color='#1f2937', bbox=dict(boxstyle='round,pad=0.35', facecolor='white', edgecolor=color, linewidth=1.2, alpha=0.96), arrowprops=dict(arrowstyle='->', color=color, lw=1.1), zorder=7)
        placed_bboxes.append(ann.get_window_extent(renderer=renderer))

    from collections import Counter
    kind_counts = Counter()
    for rec in recs:
        node, kind = str(rec.get("node", "")).strip(), str(rec.get("kind", "")).strip().lower()
        if not node or node not in geometry["node_coords"] or (node, kind) in plotted_nodes: continue
        st = style_by_kind.get(kind)
        if not st: continue
        plotted_nodes.add((node, kind)); plotted_kinds.add(kind); kind_counts[kind] += 1
        x, y = geometry["node_coords"][node]
        ax.scatter([x], [y], s=st["size"], marker=st["marker"], c=st["color"], edgecolors="white", linewidths=1.2, zorder=6)
        _place_annotation((x, y), f"{node}\n{str(rec.get('label') or st['label']).strip()}", st["color"])

    for kind in sorted(plotted_kinds):
        st = style_by_kind[kind]
        proposed_handles.append(Line2D([0], [0], marker=st["marker"], markersize=8, markerfacecolor=st["color"], markeredgecolor="white", linestyle="None", label=st["label"]))

    handles = _default_legend(cmap, norm, geometry, junction_color=junction_legend_color) + proposed_handles
    if ax_head:
        ax_head.text(0.5, 0.5, title.upper(), ha='center', va='center', fontsize=12, fontweight='bold', transform=ax_head.transAxes)
    elif "header" not in axes_dict and export_profile == "STANDARD":
        ax.set_title(title)

    if ax_leg is not None:
        ax_leg.legend(handles=handles, loc="center", ncol=5, frameon=True, framealpha=0.92, fontsize=8.5)
        add_slim_colorbar(ax, ScalarMappable(norm=norm, cmap=cmap), "Pressure non-compliance rate (%)", width="2.5%", pad=0.2, ticksize=8)
    elif export_profile != "MINIMAL":
        ax.legend(handles=handles, loc="upper right", fontsize=8.2)

    if kind_counts:
        summary_lines = ["Recommended actions:"]
        for k in sorted(kind_counts.keys()): summary_lines.append(f"- {style_by_kind[k]['label']}: {kind_counts[k]}")
        ax.text(0.02, 0.98, "\n".join(summary_lines), transform=ax.transAxes, ha="left", va="top", fontsize=8.5, color="#111827", bbox=dict(boxstyle="round,pad=0.4", facecolor="white", edgecolor="#cbd5f5", alpha=0.92), zorder=9)

    if ax_foot: add_branding_header(fig, ax=ax_foot)
    elif export_profile != "MINIMAL": add_branding_header(fig)
        
    _apply_clear_layout_x(ax)
    _apply_fixed_extent(ax, geometry, pad_ratio=0.005)
    tighten_axes(ax, x_pad=0.0, y_pad=0.0)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("X (m)")
    ax.set_ylabel("Y (plan)")
    ax.grid(True, alpha=0.15, linestyle="--")
    if metadata and metadata.get('show_cartouche'): _add_simulation_cartouche(ax, metadata)
    return _save_figure(fig, output_path)
