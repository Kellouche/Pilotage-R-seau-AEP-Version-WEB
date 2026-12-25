"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-25
Objet : Cartes réseau de non-conformité et de recommandations. L'habillage et la signature en pied
        passent par core.plot_layout.habiller_figure (point unique des figures du calcul).
"""
from pathlib import Path

# Configuration matplotlib pour environnement web (backend non-GUI)
import matplotlib
matplotlib.use('Agg')

import matplotlib.pyplot as plt
from matplotlib.cm import ScalarMappable
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.lines import Line2D
from matplotlib.text import Text
from matplotlib.transforms import Bbox

from core.plot_layout import (
    add_slim_colorbar,
    create_flexible_figure,
    formater_scenario,
    habiller_carte,
    habiller_figure,
    sauvegarder_figure,
    tighten_axes,
)
from core.epanet_interface import charger_reseau
from core.network_inventory import as_list

DEFAULT_NETWORK_MAP_PATH = "reports/cartes/non_conformite_pression_actuelle.png"
DEFAULT_NETWORK_MAP_FUTURE_PATH = "reports/cartes/non_conformite_pression_futur.png"
REPORT_FIGSIZE = (14.8, 6.6)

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
        try:
            length_m = float(wn.getLinkLength(i + 1))
        except Exception:
            length_m = None
        segments.append(
            {
                "kind": kind,
                "link_id": str(link_id),
                "from": from_node,
                "to": to_node,
                "length_m": length_m,
                "x1": x1,
                "y1": y1,
                "x2": x2,
                "y2": y2,
            }
        )
    return segments


def _build_network_geometry(inp_path):
    wn = charger_reseau(inp_path)
    try:
        node_ids = as_list(wn.getNodeNameID())
        junctions = set(as_list(wn.getNodeJunctionNameID()))
        reservoirs = set(as_list(wn.getNodeReservoirNameID()))
        tanks = set(as_list(wn.getNodeTankNameID()))
        # Keep original EPANET coordinates (no presentation remap) so map geometry
        # matches EPANET and the critical-profiles map.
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
        handles.append(Line2D([0], [0], color="#97a3b6", lw=2.0, ls="-", label="Conduite"))
    if "pump" in kinds:
        handles.append(Line2D([0], [0], color="#1f77b4", lw=2.8, ls="--", label="Pompe"))
    if "valve" in kinds:
        handles.append(Line2D([0], [0], color="#ff8c42", lw=2.4, ls="-.", label="Vanne"))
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
                label="Jonction",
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
                label="Bâche",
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
                label="Réservoir",
            )
        )
    return handles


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
        lines.append(f"Simulation : {dt}")
    if meta.get("scenario"):
        lines.append(f"Profil de demande : {formater_scenario(meta.get('scenario'))}")
    if meta.get("mode_pompe"):
        lines.append(f"Mode de pompe : {_libelle_mode_pompe(meta['mode_pompe'])}")
    if meta.get("consigne") is not None:
        lines.append(f"Consigne : {meta['consigne']}")
    if meta.get("seuil_min") is not None and meta.get("seuil_max") is not None:
        lines.append(f"Seuils de pression : [{meta['seuil_min']} ; {meta['seuil_max']}] m")
    if meta.get("steps_valid") is not None and meta.get("steps_total") is not None:
        lines.append(
            f"Pas de temps valides : {meta['steps_valid']}/{meta['steps_total']}"
        )
    if meta.get("seuil_recurrence_pression") is not None and meta.get("seuil_recurrence_energie") is not None:
        lines.append(
            f"Déclencheur de récurrence : P>={meta['seuil_recurrence_pression']}, "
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


def _save_figure(fig, output_path, add_branding=True, add_title=True, add_cartouche=True):
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    sauvegarder_figure(fig, out, dpi=300, bbox_inches=None)
    plt.close(fig)
    return str(out)


def export_non_conformity_map(
    inp_path,
    node_non_conformity,
    output_path=DEFAULT_NETWORK_MAP_PATH,
    title="Carte des non-conformités de pression",
    metadata=None,
    show_non_conformity_scale=True,
    uniform_junction_color=None,
    export_profile="STANDARD",
):
    
    rate_by_node = {item["node"]: float(item["rate_pct"]) for item in node_non_conformity}
    geometry = _build_network_geometry(inp_path)
    
    # Création du layout flexible
    axes_dict = create_flexible_figure(profile=export_profile)
    fig = axes_dict["fig"]
    ax = axes_dict["map"]
    ax_leg = axes_dict.get("legend")

    _plot_base_network(ax, geometry)
    norm, cmap, junction_legend_color = _plot_nodes_with_rates(
        ax, geometry, rate_by_node, uniform_junction_color=uniform_junction_color
    )
    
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
                "Taux de non-conformité de pression (%)",
                width="2.5%",
                pad=0.06,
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

    _apply_fixed_extent(ax, geometry, pad_ratio=0.005)
    tighten_axes(ax, x_pad=0.0, y_pad=0.0)
    ax.set_aspect("equal", adjustable="box")
    habiller_carte(ax, reseau=geometry)
    ax.set_xlabel("X (m)")
    ax.set_ylabel("Y (plan)")
    if metadata and metadata.get('show_cartouche'):
        _add_simulation_cartouche(ax, metadata)
    note_sim = f"Simulation : {metadata['datetime']}" if metadata and metadata.get("datetime") else None
    habiller_figure(fig, title, note_pied=note_sim)
    return _save_figure(fig, output_path)


def _nommer_lieux(fig, ax, lieux):
    """Nom de chaque lieu près de son repère ; décalé tant qu'il en recouvre un autre, avec un trait de rappel."""
    fig.canvas.draw()
    rendu, poses, demi = fig.canvas.get_renderer(), [], 5.5 * fig.dpi / 72   # demi-largeur d'un repère, en pixels
    centres = [ax.transData.transform(lieu) for lieu in lieux.values()]
    reperes = [Bbox.from_extents(x - demi, y - demi, x + demi, y + demi) for x, y in centres]
    ecarts = [(dx, dy) for dy in (7, -13, 21, -27, 35, -41, 49, -55) for dx in (9, -9)]
    for nom, (x, y) in lieux.items():
        # Sans place libre de tout, un nom peut passer sur un autre repère, jamais sur un autre nom.
        for evites, (dx, dy) in [(reperes, e) for e in ecarts] + [([], e) for e in ecarts]:
            texte = ax.annotate(
                nom, (x, y), xytext=(dx, dy), textcoords="offset points", fontsize=7.5, fontweight="bold",
                ha="left" if dx > 0 else "right", color="#10151c", zorder=7,
                bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.8, "pad": 0.8},
                arrowprops={"arrowstyle": "-", "color": "#10151c", "linewidth": 0.6} if abs(dy) > 14 else None,
            )
            # Zone du texte seul : le trait de rappel, lui, part du repère.
            texte.update_positions(rendu)
            zone = Text.get_window_extent(texte, rendu)
            dedans = not evites or (zone.y1 <= ax.bbox.y1 and zone.y0 >= ax.bbox.y0 and zone.x0 >= ax.bbox.x0 and zone.x1 <= ax.bbox.x1)
            if dedans and not any(zone.overlaps(autre) for autre in poses + evites):
                poses.append(zone)
                break
            texte.remove()


def export_recommended_map(
    inp_path,
    node_non_conformity,
    pressure_diag,
    asset_info,
    agent_recommendations=None,
    output_path=DEFAULT_NETWORK_MAP_FUTURE_PATH,
    title="Carte des interventions proposées",
    metadata=None,
    export_profile="STANDARD",
):

    rate_by_node = {item["node"]: float(item["rate_pct"]) for item in node_non_conformity}
    geometry = _build_network_geometry(inp_path)
    
    # Création du layout flexible
    axes_dict = create_flexible_figure(profile=export_profile)
    fig = axes_dict["fig"]
    ax = axes_dict["map"]
    ax_leg = axes_dict.get("legend")

    _plot_base_network(ax, geometry)
    norm, cmap, junction_legend_color = _plot_nodes_with_rates(ax, geometry, rate_by_node)

    proposed_handles = []
    style_by_kind = {
        "pump_vsd": {"marker": "D", "size": 96, "color": "#1565c0", "label": "Renforcement à étudier"},
        "prv_psv": {"marker": "P", "size": 104, "color": "#d32f2f", "label": "Régulation de pression à étudier"},
        "surge_control": {"marker": "X", "size": 92, "color": "#7c3aed", "label": "Protection anti-bélier à étudier"},
        "flush": {"marker": "v", "size": 88, "color": "#d97706", "label": "Rinçage à planifier"},
    }

    plotted_kinds = set()
    plotted_nodes = set()
    noms_poses = {}
    recs = list(agent_recommendations or [])
    if not recs:
        under_nodes = [n for n, _ in pressure_diag.get("persistent_under_nodes", [])]
        over_nodes = [n for n, _ in pressure_diag.get("persistent_over_nodes", [])]
        for node in under_nodes[:4]:
            recs.append({"node": node, "kind": "pump_vsd", "label": "Booster/VSD"})
        for node in over_nodes[:4]:
            recs.append({"node": node, "kind": "prv_psv", "label": "PRV/PSV"})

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
        x, y = geometry["node_coords"][node]
        ax.scatter([x], [y], s=st["size"], marker=st["marker"], c=st["color"], edgecolors="white", linewidths=1.2, zorder=6)
        if node not in noms_poses:
            noms_poses[node] = (x, y)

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
            "Temps hors plage avec la variante (%)",
            width="2.5%",
            pad=0.06,
            ticksize=8,
        )
    else:
        if export_profile != "MINIMAL":
            ax.legend(handles=handles, loc="upper right", fontsize=8.2)

    _apply_fixed_extent(ax, geometry, pad_ratio=0.005)
    tighten_axes(ax, x_pad=0.0, y_pad=0.0)
    ax.set_aspect("equal", adjustable="box")
    habiller_carte(ax, reseau=geometry)
    ax.set_xlabel("X (m)")
    ax.set_ylabel("Y (plan)")
    if metadata and metadata.get('show_cartouche'):
        _add_simulation_cartouche(ax, metadata)
    _nommer_lieux(fig, ax, noms_poses)
    habiller_figure(fig, title)
    return _save_figure(fig, output_path)
