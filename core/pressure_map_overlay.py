"""
Module pour superposer les courbes de pression sur les cartes réseau.

Ce module enrichit les cartes réseau existantes en y ajoutant:
- Profils de chute de pression le long des branches critiques
- Gradient de couleur selon la pression
- Annotations interactives avec valeurs de pression
"""

import logging
import sys

logging.basicConfig(
    level=logging.WARNING,
    format='%(asctime)s %(levelname)s %(message)s',
    handlers=[
        logging.FileHandler('debug_simulation.log'),
    ]
)
logger = logging.getLogger(__name__)

from pathlib import Path
from typing import List, Dict, Any, Optional
import math
import warnings
import numpy as np

# Configuration matplotlib pour environnement web
import matplotlib
matplotlib.use('Agg')

import matplotlib.pyplot as plt
import matplotlib as mpl
from matplotlib.patches import FancyArrowPatch
from matplotlib.cm import ScalarMappable
from matplotlib.colors import Normalize, LinearSegmentedColormap

from core.branding import add_branding_header
from core.plot_layout import create_standard_figure, create_dual_figure, apply_standard_layout, apply_dual_layout, move_legend_to_axis, tighten_axes, add_slim_colorbar
from matplotlib.gridspec import GridSpecFromSubplotSpec
from core.network_map import _build_network_geometry, _plot_base_network, _apply_fixed_extent
from core.pressure_profiles import extract_pressure_profiles
from core.performance_curves import _build_topology_with_lengths, _shortest_path
from core.epanet_interface import charger_reseau, lancer_simulation

# Configuration matplotlib
mpl.rcParams['font.family'] = 'DejaVu Sans'
mpl.rcParams['axes.unicode_minus'] = False

FIGSIZE = (16, 10)


def _get_path_coordinates(geometry, path_nodes):
    """
    Récupère les coordonnées pour un chemin de nœuds.
    
    Args:
        geometry: Géométrie du réseau
        path_nodes: Liste ordonnée de nœuds formant le chemin
    
    Returns:
        Liste de tuples (x, y) pour chaque nœud du chemin
    """
    coords = []
    for node_id in path_nodes:
        if node_id in geometry['node_coords']:
            coords.append(geometry['node_coords'][node_id])
    return coords


def _find_real_path(inp_path, source_node, target_node):
    """
    Trouve le chemin réel entre deux nœuds en suivant la topologie du réseau.
    
    Args:
        inp_path: Chemin vers le fichier EPANET .inp
        source_node: Nœud de départ
        target_node: Nœud d'arrivée
    
    Returns:
        Liste ordonnée des nœuds formant le chemin (incluant source et target)
    """
    elev_by_node = {}
    wn = charger_reseau(inp_path)
    try:
        # Construire la topologie avec longueurs
        topo_adj, _ = _build_topology_with_lengths(wn)
        
        # Trouver le plus court chemin
        path_data = _shortest_path(topo_adj, source_node, target_node)
        
        if not path_data:
            return [source_node, target_node]  # Fallback: ligne droite
        
        # Extraire les nœuds du chemin
        path_nodes = [item['node'] for item in path_data]
        return path_nodes
    finally:
        wn.unload()


def create_pressure_gradient_colormap():
    """Crée une colormap pour le gradient de pression."""
    colors = ['#d73027', '#fc8d59', '#fee08b', '#91cf60', '#1a9850']
    return LinearSegmentedColormap.from_list('pressure_gradient', colors)


def export_pressure_drop_map(
    inp_path: str,
    source_node: str,
    target_nodes: List[str],
    output_path: str,
    pressure_min: float = 20.0,
    pressure_max: float = 70.0,
    title: Optional[str] = None,
    scenario_name: Optional[str] = None,
    add_title: bool = True,
    add_branding: bool = True,
    export_profile: str = "STANDARD",
) -> str:
    """
    Génère une carte réseau avec profils de chute de pression superposés.
    
    Args:
        inp_path: Chemin vers le fichier EPANET .inp
        source_node: Nœud source (réservoir)
        target_nodes: Liste des nœuds terminaux à analyser
        output_path: Chemin de sortie pour l'image
        pressure_min: Seuil de pression minimale (m)
        pressure_max: Seuil de pression maximale (m)
        title: Titre personnalisé
        scenario_name: Nom du scénario
    
    Returns:
        Chemin du fichier généré
    """
    # Extraire les profils de pression
    all_nodes = [source_node] + target_nodes
    data = extract_pressure_profiles(
        inp_path,
        all_nodes,
        pressure_min=pressure_min,
        pressure_max=pressure_max,
    )
    
    # Construire la géométrie du réseau
    geometry = _build_network_geometry(inp_path)
    
    # Créer le layout flexible
    from core.plot_layout import create_flexible_figure
    axes_dict = create_flexible_figure(profile=export_profile)
    fig = axes_dict["fig"]
    ax = axes_dict["map"]
    ax_leg = axes_dict.get("legend")
    ax_head = axes_dict.get("header")
    ax_foot = axes_dict.get("footer")
    
    # Tracer le réseau de base (gris clair)
    _plot_base_network(ax, geometry)
    
    # Créer la colormap pour le gradient (pression ou charge)
    cmap = create_pressure_gradient_colormap()
    head_values = [
        float(p.get("mean_head"))
        for p in (data.get("profiles", {}) or {}).values()
        if p.get("mean_head") is not None
    ]
    using_head = bool(head_values)
    if using_head:
        head_min = min(head_values)
        head_max = max(head_values)
        if head_min == head_max:
            head_max = head_min + 1.0
        norm = Normalize(vmin=head_min, vmax=head_max)
    else:
        norm = Normalize(vmin=pressure_min, vmax=pressure_max)
    
    # Tracer les chemins depuis la source vers chaque terminal
    source_coords = geometry['node_coords'].get(source_node)
    if not source_coords:
        raise ValueError(f"Nœud source {source_node} introuvable dans la géométrie")
    
    source_profile = data["profiles"].get(source_node, {}) or {}
    source_pressure = source_profile.get("mean_pressure", pressure_max)
    source_head = source_profile.get("mean_head", source_pressure)
    
    # Prepare annotation placement with simple collision avoidance
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    placed_bboxes = []
    offset_candidates = [(12, 12), (14, -10), (-60, 12), (-60, -10), (12, 0), (-70, 0), (0, -14), (0, 16)]

    def _place_annotation(xy, text, bbox_style, edge_color, fontsize=8, arrow_color=None):
        nonlocal placed_bboxes
        for dx, dy in offset_candidates:
            ann = ax.annotate(
                text,
                xy=xy,
                xytext=(dx, dy),
                textcoords='offset points',
                fontsize=fontsize,
                fontweight='bold',
                color='#1f2937',
                bbox=bbox_style,
                arrowprops=dict(
                    arrowstyle='->',
                    color=arrow_color or edge_color,
                    lw=1.3,
                ),
                zorder=10,
            )
            bb = ann.get_window_extent(renderer=renderer).expanded(1.02, 1.08)
            if not any(bb.overlaps(prev) for prev in placed_bboxes):
                placed_bboxes.append(bb)
                return
            ann.remove()
        # Fallback: place anyway with the last offset
        ann = ax.annotate(
            text,
            xy=xy,
            xytext=offset_candidates[-1],
            textcoords='offset points',
            fontsize=fontsize,
            fontweight='bold',
            color='#1f2937',
            bbox=bbox_style,
            arrowprops=dict(
                arrowstyle='->',
                color=arrow_color or edge_color,
                lw=1.3,
            ),
            zorder=10,
        )
        placed_bboxes.append(ann.get_window_extent(renderer=renderer))

    for target_id in target_nodes:
        if target_id not in geometry['node_coords']:
            continue
        
        target_coords = geometry['node_coords'][target_id]
        target_data = data['profiles'].get(target_id, {})
        target_pressure = target_data.get('mean_pressure', pressure_min)
        target_head = target_data.get("mean_head", target_pressure)
        
        # Calculer la perte de charge (ΔH)
        head_drop_raw = source_head - target_head
        head_drop = max(0.0, head_drop_raw)
        
        # Trouver le chemin réel suivant la topologie
        path_nodes = _find_real_path(inp_path, source_node, target_id)
        path_coords = _get_path_coordinates(geometry, path_nodes)
        
        if len(path_coords) < 2:
            continue
        
        # Tracer le chemin avec gradient de couleur
        # Utiliser la pression moyenne pour la couleur
        avg_value = (source_head + target_head) / 2 if using_head else (source_pressure + target_pressure) / 2
        color = cmap(norm(avg_value))
        
        # Extraire x et y pour le tracé
        x_coords = [coord[0] for coord in path_coords]
        y_coords = [coord[1] for coord in path_coords]
        
        # Ligne épaisse suivant le chemin réel
        ax.plot(
            x_coords,
            y_coords,
            color=color,
            linewidth=4.5,
            alpha=0.8,
            zorder=2,
            solid_capstyle='round',
        )
        
        # Flèche à la fin du chemin pour indiquer le sens d'écoulement
        if len(path_coords) >= 2:
            arrow = FancyArrowPatch(
                path_coords[-2],
                path_coords[-1],
                arrowstyle='-|>',
                mutation_scale=20,
                linewidth=0,
                color=color,
                alpha=0.6,
                zorder=3,
            )
            ax.add_patch(arrow)
        
        # Annotation sur le nœud terminal
        conformity = target_data.get('conformity_rate', 0)
        annotation_lines = [f"{target_id}"]
        if head_drop == head_drop:
            annotation_lines.append(f"ΔH: {head_drop:.1f}m")
        if conformity == conformity:
            annotation_lines.append(f"Conf P: {conformity:.0f}%")
        annotation_text = "\n".join(annotation_lines)
        
        # Couleur de l'annotation selon conformité
        if target_pressure < pressure_min:
            bbox_color = '#fee2e2'
            edge_color = '#dc2626'
        elif conformity < 80:
            bbox_color = '#fef3c7'
            edge_color = '#f59e0b'
        else:
            bbox_color = '#d1fae5'
            edge_color = '#10b981'
        
        _place_annotation(
            target_coords,
            annotation_text,
            bbox_style=dict(
                boxstyle='round,pad=0.5',
                facecolor=bbox_color,
                edgecolor=edge_color,
                linewidth=2,
                alpha=0.95,
            ),
            edge_color=edge_color,
            fontsize=8,
        )
    
    # Marquer le nœud source
    ax.scatter(
        [source_coords[0]],
        [source_coords[1]],
        s=200,
        marker='*',
        c='#2563eb',
        edgecolors='white',
        linewidths=2,
        zorder=11,
        label=f'Source: {source_node}',
    )
    
    source_lines = [f"{source_node}"]
    if using_head and source_head == source_head and source_head > 0:
        source_lines.append(f"H: {source_head:.1f}m")
    elif source_pressure == source_pressure and source_pressure > 0:
        source_lines.append(f"P: {source_pressure:.1f}m")
    _place_annotation(
        source_coords,
        "\n".join(source_lines),
        bbox_style=dict(
            boxstyle='round,pad=0.5',
            facecolor='#dbeafe',
            edgecolor='#2563eb',
            linewidth=2,
            alpha=0.95,
        ),
        edge_color='#2563eb',
        fontsize=9,
        arrow_color='#2563eb',
    )
    
    # Gestion du Header
    if ax_head:
        ax_head.text(0.5, 0.5, f"{title.upper()}" if title else "PROFILS DE PERTE DE CHARGE", 
                     ha='center', va='center', fontsize=12, fontweight='bold', transform=ax_head.transAxes)
    elif "header" not in axes_dict and export_profile == "STANDARD":
        ax.set_title(title or "Pressure Drop Profiles")

    # Barre de couleur pour le gradient de pression
    sm = ScalarMappable(norm=norm, cmap=cmap)
    sm.set_array([])
    if ax_leg is not None:
        ax_leg.axis("off")
        handles, labels = ax.get_legend_handles_labels()
        if handles:
            ax_leg.legend(handles, labels, loc='center', ncol=3, fontsize=9, framealpha=0.95)
        
        cbar = add_slim_colorbar(
            ax,
            sm,
            'Charge moyenne (m)' if using_head else 'Pression moyenne (m)',
            width="1.8%",
            pad=-0.02,
            ticksize=8,
        )
        if not using_head:
            cbar.ax.axhline(y=pressure_min, color='red', linestyle='--', linewidth=2, alpha=0.8)
            cbar.ax.text(1.15, pressure_min, f'{pressure_min}m (min)', va='center', fontsize=8, color='red', fontweight='bold')
    else:
        cbar = add_slim_colorbar(
            ax,
            sm,
            'Charge moyenne (m)' if using_head else 'Pression moyenne (m)',
            width="1.8%",
            pad=-0.02,
            ticksize=8,
        )
        if not using_head:
            cbar.ax.axhline(y=pressure_min, color='red', linestyle='--', linewidth=2, alpha=0.8)
            cbar.ax.text(1.15, pressure_min, f'{pressure_min}m (min)', va='center', fontsize=8, color='red', fontweight='bold')
    
    # Titre
    if add_title:
        if title:
            ax.set_title(title, fontsize=14, fontweight='bold', pad=15)
        else:
            title_text = f"Profils de perte de charge: {source_node} → Terminals"
            if scenario_name:
                title_text += f" | {scenario_name}"
            ax.set_title(title_text, fontsize=14, fontweight='bold', pad=15)
    
    # Configuration des axes
    _apply_fixed_extent(ax, geometry, pad_ratio=0.005)
    tighten_axes(ax, x_pad=0.0, y_pad=0.0)
    ax.set_aspect('equal', adjustable='box')
    ax.set_xlabel('X (m)', fontsize=10)
    ax.set_ylabel('Y (plan)', fontsize=10)
    ax.grid(True, alpha=0.2, linestyle='--')
    
    # Legend - Professional style
    if ax_leg is None:
        ax.legend(
            loc='upper left',
            bbox_to_anchor=(1.04, 1),
            fontsize=8,
            framealpha=0.95,
            edgecolor='#cccccc',
            fancybox=False,
        )
    
    # Branding & Footer
    if ax_foot:
        add_branding_header(fig, ax=ax_foot)
        if scenario_name:
            ax_foot.text(0.01, 0.5, f"Scenario: {scenario_name}", ha='left', va='center', 
                         fontsize=8, color="#6b7280", transform=ax_foot.transAxes)
    elif export_profile != "MINIMAL":
        add_branding_header(fig, ax)
    
    # Titre désactivable (via style overrides)
    if not add_title and ax.get_title():
        ax.set_title("")
    
    # Sauvegarder
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    apply_dual_layout(fig)
    fig.savefig(out, dpi=600, bbox_inches='tight', pad_inches=0)
    plt.close(fig)
    
    return str(out)


def export_pressure_distance_map(
    inp_path: str,
    path_nodes: List[str],
    output_path: str,
    pressure_min: float = 20.0,
    pressure_max: float = 70.0,
    title: Optional[str] = None,
    scenario_name: Optional[str] = None,
    add_title: bool = True,
    add_branding: bool = True,
    profile_points: Optional[List[Dict[str, Any]]] = None,
    export_profile: str = "STANDARD",
) -> str:
    """
    Génère une carte réseau avec comparatif pression/distance superposé.
    
    Args:
        inp_path: Chemin vers le fichier EPANET .inp
        path_nodes: Liste ordonnée des nœuds le long du chemin (source → terminaux)
        output_path: Chemin de sortie pour l'image
        pressure_min: Seuil de pression minimale (m)
        pressure_max: Seuil de pression maximale (m)
        title: Titre personnalisé
        scenario_name: Nom du scénario
    
    Returns:
        Chemin du fichier généré
    """
    # Extraire les profils de pression (fallback si aucun profil détaillé fourni)
    data = extract_pressure_profiles(
        inp_path,
        path_nodes,
        pressure_min=pressure_min,
        pressure_max=pressure_max,
    )
    
    # Construire la géométrie du réseau
    geometry = _build_network_geometry(inp_path)
    
    # Créer la figure avec layout flexible global
    from core.plot_layout import create_flexible_dual_figure
    axes_dict = create_flexible_dual_figure(profile=export_profile)
    fig = axes_dict["fig"]
    ax_map = axes_dict["map"]
    ax_graph = axes_dict["graph"]
    ax_head = axes_dict.get("header")
    ax_leg = axes_dict.get("legend")
    ax_foot = axes_dict.get("footer")
    
    # === CARTE RÉSEAU ===
    _plot_base_network(ax_map, geometry)
    
    # Créer la colormap (pression ou charge)
    cmap = create_pressure_gradient_colormap()
    head_values = [
        float(p.get("mean_head"))
        for p in (data.get("profiles", {}) or {}).values()
        if p.get("mean_head") is not None
    ]
    using_head = bool(head_values)
    if using_head:
        head_min = min(head_values)
        head_max = max(head_values)
        if head_min == head_max:
            head_max = head_min + 1.0
        norm = Normalize(vmin=head_min, vmax=head_max)
    else:
        norm = Normalize(vmin=pressure_min, vmax=pressure_max)
    
    # Trouver le chemin réel en suivant la topologie du réseau
    wn = charger_reseau(inp_path)
    try:
        topo_adj, _ = _build_topology_with_lengths(wn)
        all_nodes = [str(x) for x in wn.getNodeNameID()]
        elevations = [float(x) for x in wn.getNodeElevations()]
        elev_by_node = {
            all_nodes[i]: elevations[i]
            for i in range(min(len(all_nodes), len(elevations)))
        }
    finally:
        wn.unload()
    
    # Calculer les distances cumulées le long du chemin réel
    # Ignorer les réservoirs et commencer au premier nœud physique
    distances = []
    coords_list = []
    pressures_list = []
    real_path_nodes = []
    
    # Pour chaque segment du chemin, trouver le tracé réel
    for i in range(len(path_nodes) - 1):
        source = path_nodes[i]
        target = path_nodes[i + 1]
        
        # Trouver le chemin réel entre ces deux nœuds
        segment_path = _find_real_path(inp_path, source, target)
        
        for j, node_id in enumerate(segment_path):
            # Éviter les doublons aux jonctions
            if real_path_nodes and node_id == real_path_nodes[-1]:
                continue
            
            if node_id not in geometry['node_coords']:
                continue
            
            # Inclure le réservoir source comme premier point (charge réelle si disponible)
            if node_id in geometry['reservoirs'] and not real_path_nodes:
                # Ajouter le point source avec pression = 0
                coords = geometry['node_coords'][node_id]
                coords_list.append(coords)
                if using_head:
                    src_profile = data['profiles'].get(node_id, {}) or {}
                    src_head = src_profile.get("mean_head")
                    if src_head is None:
                        src_head = float(elev_by_node.get(node_id, 0.0))
                    pressures_list.append(float(src_head))
                else:
                    pressures_list.append(0.0)  # Pression nulle à la source
                distances.append(0.0)
                real_path_nodes.append(node_id)
                continue
            
            # Ignorer les réservoirs dans le graphique (sauf le premier qui est déjà ajouté)
            if node_id in geometry['reservoirs']:
                continue
            
            real_path_nodes.append(node_id)
            coords = geometry['node_coords'][node_id]
            coords_list.append(coords)
            
            if using_head:
                value = data['profiles'].get(node_id, {}).get('mean_head')
                if value is None:
                    value = data['profiles'].get(node_id, {}).get('mean_pressure', pressure_min)
                    value = float(value) + float(elev_by_node.get(node_id, 0.0))
            else:
                value = data['profiles'].get(node_id, {}).get('mean_pressure', pressure_min)
            pressures_list.append(value)
            
            if len(coords_list) > 1:
                prev_coords = coords_list[-2]
                dist = np.sqrt((coords[0] - prev_coords[0])**2 + (coords[1] - prev_coords[1])**2)
                distances.append(distances[-1] + dist)
            else:
                # Premier point: distance = 0
                distances.append(0.0)
    
    # Tracer le chemin réel avec gradient de couleur
    for i in range(len(coords_list) - 1):
        x1, y1 = coords_list[i]
        x2, y2 = coords_list[i + 1]
        value = pressures_list[i]
        color = cmap(norm(value))
        
        ax_map.plot(
            [x1, x2],
            [y1, y2],
            color=color,
            linewidth=5,
            alpha=0.9,
            zorder=2,
            solid_capstyle='round',
        )
    
    # Marquer les nœuds avec numéros
    for i, (node_id, coords, value) in enumerate(zip(path_nodes, coords_list, pressures_list)):
        color = cmap(norm(value))
        
        # Cercle numéroté
        ax_map.scatter(
            [coords[0]],
            [coords[1]],
            s=150,
            c=[color],
            edgecolors='white',
            linewidths=2.5,
            zorder=10,
        )
        
        ax_map.text(
            coords[0],
            coords[1],
            str(i + 1),
            ha='center',
            va='center',
            fontsize=10,
            fontweight='bold',
            color='white',
            zorder=11,
        )
    
    # Map configuration
    ax_map.set_title('Network Map - Analyzed Path', fontsize=11, fontweight='bold', pad=6)
    if coords_list:
        xs = [c[0] for c in coords_list]
        ys = [c[1] for c in coords_list]
        xmin, xmax = min(xs), max(xs)
        ymin, ymax = min(ys), max(ys)
        xspan = max(1.0, xmax - xmin)
        yspan = max(1.0, ymax - ymin)
        pad = 0.02
        ax_map.set_xlim(xmin - pad * xspan, xmax + pad * xspan)
        ax_map.set_ylim(ymin - pad * yspan, ymax + pad * yspan)
    else:
        _apply_fixed_extent(ax_map, geometry, pad_ratio=0.0)
    tighten_axes(ax_map, x_pad=0.0, y_pad=0.0)
    ax_map.set_aspect('equal', adjustable='datalim')
    ax_map.set_anchor('C')
    ax_map.set_xlabel('X (m)', fontsize=10)
    ax_map.set_ylabel('Y (plan)', fontsize=10)
    ax_map.grid(True, alpha=0.2, linestyle='--')
    
    # === PRESSURE/DISTANCE GRAPH ===
    # Par défaut, utiliser les valeurs issues des profils (moyennes)
    graph_nodes = list(real_path_nodes)
    graph_distances_km = [d / 1000.0 for d in distances]
    graph_pressures = list(pressures_list)

    # Si un profil détaillé est fourni (CSV), s'assurer d'une courbe propre et fidèle
    if profile_points:
        cleaned = []
        for point in profile_points:
            node_id = str(point.get("node", "")).strip()
            try:
                dist_km = float(point.get("distance_km", 0.0))
                press_m = float(point.get("pressure_m", 0.0))
            except Exception:
                continue
            if not math.isfinite(dist_km) or not math.isfinite(press_m):
                continue
            if using_head:
                head_m = float(press_m) + float(elev_by_node.get(node_id, 0.0))
                cleaned.append((node_id, dist_km, head_m))
            else:
                cleaned.append((node_id, dist_km, press_m))

        if cleaned:
            cleaned.sort(key=lambda x: x[1])
            # Dédupliquer les distances identiques
            unique = []
            for node_id, dist_km, press_m in cleaned:
                if not unique or abs(dist_km - unique[-1][1]) > 1e-9:
                    unique.append((node_id, dist_km, press_m))
                else:
                    unique[-1] = (node_id, dist_km, press_m)
            graph_nodes = [n for n, _, _ in unique]
            graph_distances_km = [d for _, d, _ in unique]
            graph_pressures = [p for _, _, p in unique]
    
    # Tracer la courbe
    ax_graph.plot(
        graph_distances_km,
        graph_pressures,
        marker='o',
        markersize=8,
        linewidth=2.5,
        color='#2563eb',
        markerfacecolor='#3b82f6',
        markeredgecolor='white',
        markeredgewidth=2,
        label='Charge' if using_head else 'Pression',
    )
    
    # Annoter seulement les points importants: premier, dernier et points avec fluctuation significative
    for i, (dist, pressure, node_id) in enumerate(zip(graph_distances_km, graph_pressures, graph_nodes)):
        # Afficher si: premier point, dernier point, ou fluctuation significative de pression
        show_label = False
        if i == 0 or i == len(real_path_nodes) - 1:
            show_label = True
        elif i > 0 and i < len(graph_pressures) - 1:
            # Détecter les fluctuations significatives (changement de pression > 5m entre deux points)
            prev_pressure = graph_pressures[i - 1]
            next_pressure = graph_pressures[i + 1] if i + 1 < len(graph_pressures) else pressure
            if abs(pressure - prev_pressure) > 5 or abs(pressure - next_pressure) > 5:
                show_label = True
        
        if show_label:
            ax_graph.annotate(
                f'{i+1}',
                xy=(dist, pressure),
                xytext=(0, 10),
                textcoords='offset points',
                ha='center',
                fontsize=8,
                fontweight='bold',
                bbox=dict(
                    boxstyle='circle,pad=0.3',
                    facecolor='white',
                    edgecolor='#2563eb',
                    linewidth=1.5,
                ),
            )
    
    # Lignes de seuil (uniquement pour pression)
    if not using_head:
        ax_graph.axhline(
            y=pressure_min,
            color='#dc2626',
            linestyle='--',
            linewidth=2,
            label=f'Seuil min ({pressure_min}m)',
            alpha=0.8,
        )
        
        ax_graph.axhline(
            y=pressure_max,
            color='#f59e0b',
            linestyle='--',
            linewidth=2,
            label=f'Seuil max ({pressure_max}m)',
            alpha=0.8,
        )
    
    # Ligne de référence: élévation du réservoir source
    try:
        wn = charger_reseau(inp_path)
        source_node = path_nodes[0]
        reservoir_elevation = 0
        
        # Vérifier si c'est un réservoir
        if hasattr(wn, 'reservoir') and source_node in wn.reservoir:
            reservoir_elevation = getattr(wn.reservoir[source_node], 'elevation', 0)
        # Ou un tank
        elif hasattr(wn, 'tank') and source_node in wn.tank:
            reservoir_elevation = getattr(wn.tank[source_node], 'elevation', 0)
        # Ou un nœud normal
        elif hasattr(wn, 'node') and source_node in wn.node:
            reservoir_elevation = getattr(wn.node[source_node], 'elevation', 0)
        
        wn.unload()
        
        if reservoir_elevation > 0:
            ax_graph.axhline(
                y=reservoir_elevation,
                color='#9333ea',
                linestyle=':',
                linewidth=2,
                label=f'Élévation source ({reservoir_elevation:.1f}m)',
                alpha=0.8,
                zorder=1,
            )
    except Exception:
        pass
    
    # Zone conforme (pression uniquement)
    if not using_head:
        ax_graph.axhspan(
            pressure_min,
            pressure_max,
            alpha=0.1,
            color='#10b981',
            label='Compliance zone',
        )
    
    # Graph configuration
    ax_graph.set_title('Charge vs Distance' if using_head else 'Pressure vs Distance', fontsize=11, fontweight='bold', pad=6)
    ax_graph.set_xlabel('Distance from source (km)', fontsize=10)
    ax_graph.set_ylabel('Charge (m)' if using_head else 'Pressure (m)', fontsize=10)
    ax_graph.grid(True, alpha=0.3, linestyle='--')
    tighten_axes(ax_graph, x_pad=0.0, y_pad=0.02)
    ax_graph.set_anchor('C')
    ax_graph.legend(
        loc='upper left',
        bbox_to_anchor=(1.04, 1),
        fontsize=8,
        framealpha=0.95,
        edgecolor='#cccccc',
        fancybox=False,
    )
    
    # Gestion du Header
    if ax_head:
        ax_head.text(0.5, 0.5, title.upper() if title else ("ANALYSE CHARGE/DISTANCE" if using_head else "PRESSURE/DISTANCE ANALYSIS"), 
                     ha='center', va='center', fontsize=12, fontweight='bold', transform=ax_head.transAxes)
    elif "header" not in axes_dict and export_profile == "STANDARD":
        fig.suptitle(title or ("Charge/Distance Analysis" if using_head else "Pressure/Distance Analysis"), fontsize=14, fontweight='bold', y=0.98)

    # Gestion du Footer & Branding
    if ax_foot:
        add_branding_header(fig, ax=ax_foot)
        if scenario_name:
            ax_foot.text(0.01, 0.5, f"Scenario: {scenario_name}", ha='left', va='center', 
                         fontsize=8, color="#6b7280", transform=ax_foot.transAxes)
    elif export_profile != "MINIMAL":
        add_branding_header(fig, ax_map)
    
    # Sauvegarder
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    apply_dual_layout(fig)
    
    if not add_title and hasattr(fig, '_suptitle') and fig._suptitle:
        fig._suptitle.set_visible(False)
        
    fig.savefig(out, dpi=600, bbox_inches='tight', pad_inches=0)
    plt.close(fig)
    
    return str(out)


def export_critical_path_biaxial(
    inp_path: str,
    path_nodes: List[str],
    output_path: str,
    pressure_min: float = 20.0,
    pressure_max: float = 70.0,
    velocity_min: float = 0.3,
    velocity_max: float = 2.0,
    title: Optional[str] = None,
    scenario_name: Optional[str] = None,
    add_title: bool = True,
    add_branding: bool = True,
    zoom_out: bool = False,
    dpi: int = 300,
    clean_mode: bool = False,
    cached_sim_results: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Génère une carte réseau avec graphique bi-axial (pression + vitesse).
    
    Args:
        inp_path: Chemin vers le fichier EPANET .inp
        path_nodes: Liste ordonnée des nœuds le long du chemin (source → terminaux)
        output_path: Chemin de sortie pour l'image
        pressure_min: Seuil de pression minimale (m)
        pressure_max: Seuil de pression maximale (m)
        velocity_min: Seuil de vitesse minimale (m/s) - stagnation
        velocity_max: Seuil de vitesse maximale (m/s) - usure
        title: Titre personnalisé
        scenario_name: Nom du scénario
        add_title: Ajouter le titre
        add_branding: Ajouter le branding
        zoom_out: Si True, affiche tout le réseau au lieu du chemin seul
        dpi: Résolution de sortie (défaut 300)
        clean_mode: Si True, pas de titre/branding, zoom_out=True (pour graphiques_300_dpi)
    
    Returns:
        Chemin du fichier généré
    """
    if clean_mode:
        zoom_out = True
        add_title = False
        add_branding = False
    
    import time
    t0 = time.time()
    
    # Utiliser les résultats cached si disponibles, sinon charger le réseau
    wn = None
    sim_results = cached_sim_results or {}
    elev_by_node = {}
    
    if not sim_results:
        try:
            wn = charger_reseau(inp_path)
            sim_results = lancer_simulation(wn)
            try:
                all_nodes = [str(x) for x in wn.getNodeNameID()]
                elevations = [float(x) for x in wn.getNodeElevations()]
                elev_by_node = {
                    all_nodes[i]: elevations[i]
                    for i in range(min(len(all_nodes), len(elevations)))
                }
            except Exception:
                elev_by_node = {}
        except Exception as e:
            pass
        
        try:
            from core.network_map import _build_network_geometry
            from core.performance_curves import _build_topology_with_lengths
            wn_geom = charger_reseau(inp_path)
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    geometry = _build_network_geometry(inp_path)
            except Exception as e:
                geometry = {"node_coords": {}, "reservoirs": set(), "segments": [], "junctions": set()}
            
            try:
                from core.epanet_interface import charger_reseau as charger_reseau_fresh
                wn_topo = charger_reseau_fresh(inp_path)
                from core.performance_curves import _build_topology_with_lengths
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    topo_adj, link_meta = _build_topology_with_lengths(wn_topo)
                try:
                    all_nodes = [str(x) for x in wn_topo.getNodeNameID()]
                    elevations = [float(x) for x in wn_topo.getNodeElevations()]
                    elev_by_node = {
                        all_nodes[i]: elevations[i]
                        for i in range(min(len(all_nodes), len(elevations)))
                    }
                except Exception:
                    elev_by_node = {}
                wn_topo.unload()
            except Exception as e:
                topo_adj, link_meta = {}, {}
        except Exception as e:
            geometry = {"node_coords": {}, "reservoirs": set(), "segments": [], "junctions": set()}
            topo_adj = link_meta = {}
        
        if wn:
            try:
                wn.unload()
            except:
                pass
            wn = None
    else:
            try:
                from core.network_map import _build_network_geometry
                from core.performance_curves import _build_topology_with_lengths
                wn_tmp = charger_reseau(inp_path)
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    geometry = _build_network_geometry(inp_path)
                    topo_adj, link_meta = _build_topology_with_lengths(wn_tmp)
                try:
                    all_nodes = [str(x) for x in wn_tmp.getNodeNameID()]
                    elevations = [float(x) for x in wn_tmp.getNodeElevations()]
                    elev_by_node = {
                        all_nodes[i]: elevations[i]
                        for i in range(min(len(all_nodes), len(elevations)))
                    }
                except Exception:
                    elev_by_node = {}
                wn_tmp.unload()
            except Exception as e:
                geometry = {"node_coords": {}, "reservoirs": set(), "segments": [], "junctions": set()}
                topo_adj, link_meta = {}, {}
    
    # Sélection du profil
    export_profile = "MINIMAL" if clean_mode else "STANDARD"
    
    # Création du layout flexible dual
    from core.plot_layout import create_flexible_dual_figure
    axes_dict = create_flexible_dual_figure(profile=export_profile, dpi=dpi)
    fig = axes_dict["fig"]
    ax_map = axes_dict["map"]
    ax_graph = axes_dict["graph"]
    ax_head = axes_dict.get("header")
    ax_foot = axes_dict.get("footer")
    ax_leg = axes_dict.get("legend")
    
    _plot_base_network(ax_map, geometry)
    
    cmap = create_pressure_gradient_colormap()
    norm = Normalize(vmin=pressure_min, vmax=pressure_max)
    
    # Note: topo_adj déjà construit plus haut
    
    distances = []
    coords_list = []
    pressures_list = []
    velocities_list = []
    real_path_nodes = []
    
    pressure_ts = sim_results.get('node', {}).get('pressure_ts', {})
    head_ts = sim_results.get('node', {}).get('head_ts', {}) or {}
    using_head = bool(head_ts)
    velocity_ts = sim_results.get('link', {}).get('velocity_ts', {})
    link_ids = list(velocity_ts.keys()) if velocity_ts else []
    
    if not pressure_ts or not coords_list:
        pass
    worst_time_idx = 0
    all_pressures = []
    for node in path_nodes:
        series = head_ts.get(node) if using_head else pressure_ts.get(node)
        if series:
            all_pressures.extend(series)
    if all_pressures:
        worst_time_idx = min(range(len(all_pressures)), key=lambda i: all_pressures[i])
    
    for i in range(len(path_nodes) - 1):
        source = path_nodes[i]
        target = path_nodes[i + 1]
        
        segment_path = _find_real_path(inp_path, source, target)
        
        for j, node_id in enumerate(segment_path):
            if real_path_nodes and node_id == real_path_nodes[-1]:
                continue
            
            if node_id not in geometry['node_coords']:
                continue
            
            if node_id in geometry['reservoirs'] and not real_path_nodes:
                coords = geometry['node_coords'][node_id]
                coords_list.append(coords)
                if using_head:
                    if node_id in head_ts and worst_time_idx < len(head_ts[node_id]):
                        pressures_list.append(float(head_ts[node_id][worst_time_idx]))
                    else:
                        pressures_list.append(float(elev_by_node.get(node_id, 0.0)))
                else:
                    pressures_list.append(0.0)
                velocities_list.append(0.0)
                distances.append(0.0)
                real_path_nodes.append(node_id)
                continue
            
            if node_id in geometry['reservoirs']:
                continue
            
            real_path_nodes.append(node_id)
            coords = geometry['node_coords'][node_id]
            coords_list.append(coords)
            
            value = 0.0
            if using_head:
                if node_id in head_ts and worst_time_idx < len(head_ts[node_id]):
                    value = float(head_ts[node_id][worst_time_idx])
                else:
                    p_val = 0.0
                    if node_id in pressure_ts and worst_time_idx < len(pressure_ts[node_id]):
                        p_val = float(pressure_ts[node_id][worst_time_idx])
                    value = p_val + float(elev_by_node.get(node_id, 0.0))
            else:
                if node_id in pressure_ts and worst_time_idx < len(pressure_ts[node_id]):
                    value = float(pressure_ts[node_id][worst_time_idx])
            pressures_list.append(value)
            
            velocity = 0.0
            for lid in link_ids:
                lid_idx = link_ids.index(lid)
                if lid_idx < len(velocity_ts[lid]) and worst_time_idx < len(velocity_ts[lid]):
                    velocity = max(velocity, float(abs(velocity_ts[lid][worst_time_idx])))
            velocities_list.append(velocity)
            
            if len(coords_list) > 1:
                prev_coords = coords_list[-2]
                dist = np.sqrt((coords[0] - prev_coords[0])**2 + (coords[1] - prev_coords[1])**2)
                distances.append(distances[-1] + dist)
            else:
                distances.append(0.0)
    
    for i in range(len(coords_list) - 1):
        x1, y1 = coords_list[i]
        x2, y2 = coords_list[i + 1]
        pressure = pressures_list[i]
        color = cmap(norm(pressure))
        
        ax_map.plot(
            [x1, x2],
            [y1, y2],
            color=color,
            linewidth=5,
            alpha=0.9,
            zorder=2,
            solid_capstyle='round',
        )
    
    for i, (node_id, coords, pressure) in enumerate(zip(real_path_nodes, coords_list, pressures_list)):
        color = cmap(norm(pressure))
        
        ax_map.scatter(
            [coords[0]],
            [coords[1]],
            s=150,
            c=[color],
            edgecolors='white',
            linewidths=2.5,
            zorder=10,
        )
        
        ax_map.text(
            coords[0],
            coords[1],
            str(i + 1),
            ha='center',
            va='center',
            fontsize=10,
            fontweight='bold',
            color='white',
            zorder=11,
        )
    
    ax_map.set_title('Network Map - Critical Path', fontsize=11, fontweight='bold', pad=6)
    if coords_list:
        xs = [c[0] for c in coords_list]
        ys = [c[1] for c in coords_list]
        
        if zoom_out:
            all_xs = [c[0] for c in geometry['node_coords'].values()]
            all_ys = [c[1] for c in geometry['node_coords'].values()]
            xmin, xmax = min(all_xs), max(all_xs)
            ymin, ymax = min(all_ys), max(all_ys)
        else:
            xmin, xmax = min(xs), max(xs)
            ymin, ymax = min(ys), max(ys)
        
        xspan = max(1.0, xmax - xmin)
        yspan = max(1.0, ymax - ymin)
        pad = 0.1 if zoom_out else 0.02
        ax_map.set_xlim(xmin - pad * xspan, xmax + pad * xspan)
        ax_map.set_ylim(ymin - pad * yspan, ymax + pad * yspan)
    ax_map.set_aspect('equal', adjustable='datalim')
    ax_map.set_xlabel('X (m)', fontsize=10)
    ax_map.set_ylabel('Y (plan)', fontsize=10)
    ax_map.grid(True, alpha=0.2, linestyle='--')
    
    graph_distances_km = [d / 1000.0 for d in distances]
    graph_pressures = pressures_list
    graph_velocities = velocities_list
    
    ax_graph.plot(
        graph_distances_km,
        graph_pressures,
        marker='o',
        markersize=8,
        linewidth=2.5,
        color='#2563eb',
        markerfacecolor='#3b82f6',
        markeredgecolor='white',
        markeredgewidth=2,
        label='Charge (m)' if using_head else 'Pressure (m)',
    )
    
    if not using_head:
        ax_graph.axhline(
            y=pressure_min,
            color='#dc2626',
            linestyle='--',
            linewidth=2,
            label=f'Pmin threshold ({pressure_min}m)',
            alpha=0.8,
        )
        
        ax_graph.axhline(
            y=pressure_max,
            color='#f59e0b',
            linestyle='--',
            linewidth=2,
            label=f'Pmax threshold ({pressure_max}m)',
            alpha=0.8,
        )
        
        ax_graph.axhspan(
            pressure_min,
            pressure_max,
            alpha=0.1,
            color='#10b981',
            label='Compliance zone',
        )
    
    ax_graph.set_xlabel('Distance from source (km)', fontsize=10)
    ax_graph.set_ylabel('Charge (m)' if using_head else 'Pressure (m)', fontsize=10, color='#2563eb')
    ax_graph.tick_params(axis='y', labelcolor='#2563eb')
    ax_graph.grid(True, alpha=0.3, linestyle='--')
    
    ax2 = ax_graph.twinx()
    ax2.plot(
        graph_distances_km,
        graph_velocities,
        marker='s',
        markersize=6,
        linewidth=2,
        color='#dc2626',
        markerfacecolor='#ef4444',
        markeredgecolor='white',
        markeredgewidth=1.5,
        label='Velocity (m/s)',
    )
    
    ax2.axhline(
        y=velocity_min,
        color='#9333ea',
        linestyle=':',
        linewidth=1.5,
        label=f'Vmin stagnation ({velocity_min}m/s)',
        alpha=0.7,
    )
    
    ax2.axhline(
        y=velocity_max,
        color='#ea580c',
        linestyle=':',
        linewidth=1.5,
        label=f'Vmax wear ({velocity_max}m/s)',
        alpha=0.7,
    )
    
    ax2.set_ylabel('Velocity (m/s)', fontsize=10, color='#dc2626')
    ax2.tick_params(axis='y', labelcolor='#dc2626')
    
    lines1, labels1 = ax_graph.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    
    if clean_mode:
        ax_graph.legend(
            lines1 + lines2,
            labels1 + labels2,
            loc='upper left',
            bbox_to_anchor=(0.02, 0.98),
            fontsize=7,
            framealpha=0.9,
        )
    else:
        ax_graph.legend(
            lines1 + lines2,
            labels1 + labels2,
            loc='upper right',
            bbox_to_anchor=(1.35, 1.0),
            fontsize=7,
            framealpha=0.95,
        )
    
    if not clean_mode:
        ax_graph.set_title('Charge & Velocity Profile' if using_head else 'Pressure & Velocity Profile', fontsize=11, fontweight='bold', pad=6)
    else:
        ax_graph.set_title('')
    
    # Gestion Header
    if ax_head:
        ax_head.text(0.5, 0.5, title.upper() if title else ("CRITICAL PATH: CHARGE & VELOCITY" if using_head else "CRITICAL PATH: PRESSURE & VELOCITY"), 
                     ha='center', va='center', fontsize=12, fontweight='bold', transform=ax_head.transAxes)
        
    # Gestion Footer
    if ax_foot:
        add_branding_header(fig, ax=ax_foot)
    elif export_profile != "MINIMAL":
        add_branding_header(fig, ax_map)
    
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    
    if clean_mode:
        fig.subplots_adjust(left=0.06, right=0.95, bottom=0.10, top=0.95, wspace=0.20)
    else:
        fig.subplots_adjust(left=0.04, right=0.85, bottom=0.08, top=0.94, wspace=0.15)
    fig.savefig(out, dpi=dpi)
    plt.close(fig)
    
    return str(out)
