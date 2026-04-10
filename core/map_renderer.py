"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 27/03/2026
Date de modification : 10/04/2026
Descriptif        : Moteur de rendu cartographique pour le réseau hydraulique (Matplotlib).
"""

from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.cm import ScalarMappable
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter
from core.branding import AUTHOR_NAME, PROGRAM_NAME, add_branding_header
from core.plot_layout import apply_standard_layout, tighten_axes
from core.epanet_interface import charger_reseau
from core.network_inventory import as_list

def _libelle_mode_pompe(mode):
    """Traduit le mode de pompe en libellé lisible."""
    m = str(mode).strip().lower()
    if m == "onoff": return "On/Off"
    if m == "speed": return "Variable speed"
    return str(mode)

def _node_coordinates(wn, node_ids):
    """Extrait les coordonnées (X, Y) des nœuds du réseau."""
    coords = wn.getNodeCoordinates()
    x_by_idx = coords.get("x", {})
    y_by_idx = coords.get("y", {})
    out = {}
    for node_id in node_ids:
        idx = int(wn.getNodeIndex(node_id))
        out[node_id] = (float(x_by_idx[idx]), float(y_by_idx[idx]))
    return out

def _link_segments(wn, node_coords):
    """Construit les segments de lignes pour chaque lien du réseau."""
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
        kind = "pump" if link_id in pumps else ("valve" if link_id in valves else ("pipe" if link_id in pipes else "link"))
        segments.append({"kind": kind, "x1": x1, "y1": y1, "x2": x2, "y2": y2})
    return segments

def _build_network_geometry(inp_path):
    """Charge le réseau et construit sa géométrie (nœuds et segments)."""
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
        "node_ids": node_ids, "junctions": junctions, "reservoirs": reservoirs,
        "tanks": tanks, "node_coords": node_coords, "segments": segments,
    }

def _plot_base_network(ax, geometry):
    """Dessine l'infrastructure de base (conduites, pompes, vannes)."""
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
    """Dessine les nœuds avec une coloration basée sur le taux de non-conformité."""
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
        ax.scatter(jx, jy, c=uniform_junction_color, s=30, marker="o", edgecolors="#10151c", linewidths=1.0, zorder=3)
        legend_junction_color = uniform_junction_color
    else:
        ax.scatter(jx, jy, c=jc, cmap=cmap, norm=norm, s=30, marker="o", edgecolors="#10151c", linewidths=1.0, zorder=3)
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
    if rx: ax.scatter(rx, ry, s=64, marker="^", c="#2f6fa6", edgecolors="#1e2430", linewidths=0.8, zorder=4)
    if tx: ax.scatter(tx, ty, s=64, marker="s", c="#8f97a8", edgecolors="#1e2430", linewidths=0.8, zorder=4)
    return norm, cmap, legend_junction_color

def _default_legend(cmap, norm, geometry, junction_color=None):
    """Génère les handles de légende standard pour la carte."""
    if junction_color is None: junction_color = cmap(norm(70))
    handles = []
    kinds = {seg.get("kind") for seg in geometry.get("segments", [])}
    if "pipe" in kinds: handles.append(Line2D([0], [0], color="#97a3b6", lw=2.0, ls="-", label="Pipe"))
    if "pump" in kinds: handles.append(Line2D([0], [0], color="#1f77b4", lw=2.8, ls="--", label="Pump"))
    if "valve" in kinds: handles.append(Line2D([0], [0], color="#ff8c42", lw=2.4, ls="-.", label="Valve"))
    if geometry.get("junctions"):
        handles.append(Line2D([0], [0], marker="o", markersize=8, markerfacecolor=junction_color, markeredgecolor="#1e2430", linestyle="None", label="Junction"))
    if geometry.get("reservoirs"):
        handles.append(Line2D([0], [0], marker="^", markersize=9, markerfacecolor="#2f6fa6", markeredgecolor="#1e2430", linestyle="None", label="Reservoir"))
    if geometry.get("tanks"):
        handles.append(Line2D([0], [0], marker="s", markersize=9, markerfacecolor="#8f97a8", markeredgecolor="#1e2430", linestyle="None", label="Tank"))
    return handles

def _apply_clear_layout_x(ax):
    """Applique un formatage propre à l'axe X."""
    ax.set_xscale("linear")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, p: f"{int(v):d}"))

def _apply_fixed_extent(ax, geometry, pad_ratio=0.01):
    """Fixe les limites de la vue sur l'étendue du réseau."""
    xs = [xy[0] for xy in geometry.get("node_coords", {}).values()]
    ys = [xy[1] for xy in geometry.get("node_coords", {}).values()]
    if not xs or not ys: return
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    xspan, yspan = max(1.0, xmax - xmin), max(1.0, ymax - ymin)
    px, py = xspan * float(pad_ratio), yspan * float(pad_ratio)
    ax.set_xlim(xmin - px, xmax + px)
    ax.set_ylim(ymin - py, ymax + py)

def _add_simulation_cartouche(ax, meta):
    """Ajoute un cartouche d'information sur la simulation dans le coin de la carte."""
    if not meta: return
    lines = []
    if meta.get("datetime"): lines.append(f"Simulation: {meta.get('datetime')}")
    if meta.get("scenario"): lines.append(f"Scenario: {meta.get('scenario')}")
    if meta.get("mode_pompe"): lines.append(f"Pump mode: {_libelle_mode_pompe(meta['mode_pompe'])}")
    if meta.get("consigne") is not None: lines.append(f"Setpoint: {meta['consigne']}")
    if meta.get("seuil_min") is not None and meta.get("seuil_max") is not None:
        lines.append(f"Pressure limits: [{meta['seuil_min']}, {meta['seuil_max']}] m")
    if meta.get("steps_valid") is not None and meta.get("steps_total") is not None:
        lines.append(f"Valid steps: {meta['steps_valid']}/{meta['steps_total']}")
    if meta.get("seuil_recurrence_pression") is not None and meta.get("seuil_recurrence_energie") is not None:
        lines.append(f"Recurrence trigger: P>={meta['seuil_recurrence_pression']}, E>={meta['seuil_recurrence_energie']}")
    if not lines: return
    ax.text(0.99, 0.01, "\n".join(lines), transform=ax.transAxes, ha="right", va="bottom", fontsize=8.2, color="#111827", bbox={"facecolor": "white", "edgecolor": "#9ca3af", "alpha": 0.9, "boxstyle": "round,pad=0.3"}, zorder=10)

def _add_branding(fig, title_text=None):
    """Ajoute le branding programme/auteur en bas-gauche de la figure."""
    fig.text(0.988, 0.014, f"{PROGRAM_NAME} | {AUTHOR_NAME}", ha="right", va="bottom", fontsize=8, color="#6b7280", fontweight="normal")

def _save_figure(fig, output_path, add_branding=True, add_title=True, add_cartouche=True):
    """Sauvegarde la figure au format PNG avec le layout standard."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    apply_standard_layout(fig)
    fig.savefig(out, dpi=300)
    plt.close(fig)
    return str(out)
