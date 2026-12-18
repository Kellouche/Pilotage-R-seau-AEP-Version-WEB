"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-18
Objet : Superposition des profils de pression sur les cartes réseau (profils de chute de pression).
        Les cartes pression/distance et chemin critique biaxial ont été supprimées (phase 6c).
"""
import logging

logging.basicConfig(
    level=logging.WARNING,
    format='%(asctime)s %(levelname)s %(message)s',
    handlers=[
        logging.FileHandler('debug_simulation.log'),
    ]
)
logger = logging.getLogger(__name__)

from pathlib import Path
from typing import List, Optional

# Configuration matplotlib pour environnement web
import matplotlib
matplotlib.use('Agg')

import matplotlib.pyplot as plt
import matplotlib as mpl
from matplotlib.patches import FancyArrowPatch
from matplotlib.cm import ScalarMappable
from matplotlib.colors import Normalize, LinearSegmentedColormap

from core.branding import add_branding_header
from core.plot_layout import apply_dual_layout, tighten_axes, add_slim_colorbar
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
    
    # Créer la colormap pour le gradient de pression
    cmap = create_pressure_gradient_colormap()
    norm = Normalize(vmin=pressure_min, vmax=pressure_max)
    
    # Tracer les chemins depuis la source vers chaque terminal
    source_coords = geometry['node_coords'].get(source_node)
    if not source_coords:
        raise ValueError(f"Nœud source {source_node} introuvable dans la géométrie")
    
    source_pressure = data['profiles'].get(source_node, {}).get('mean_pressure', pressure_max)
    
    # Calculer toutes les chutes de pression d'abord pour échelle dynamique
    all_drops = []
    for target_id in target_nodes:
        if target_id not in geometry['node_coords']:
            continue
        target_data = data['profiles'].get(target_id, {})
        target_pressure = target_data.get('mean_pressure', pressure_min)
        pressure_drop = abs(source_pressure - target_pressure)
        all_drops.append((target_id, pressure_drop, target_pressure))
    
    if not all_drops:
        raise ValueError("Aucun noeud cible trouvé")
    
    max_drop = max(d[1] for d in all_drops)
    min_drop = min(d[1] for d in all_drops)
    drop_range = max_drop - min_drop if max_drop != min_drop else 1
    
    # Fonction pour obtenir couleur basée sur le rang relatif
    def get_color_from_rank(drop_value):
        # Normaliser entre 0 et 1
        normalized = (drop_value - min_drop) / drop_range
        # Rouge pour les plus élevées, vert pour les plus basses
        if normalized > 0.66:
            return '#dc2626'  # rouge
        elif normalized > 0.33:
            return '#f59e0b'  # orange
        else:
            return '#10b981'  # vert
    
    # Récupérer les données de simulation pour calculer PDC par segment
    wn_sim = charger_reseau(inp_path)
    sim_results = None
    try:
        sim_results = lancer_simulation(wn_sim)
    except:
        pass
    
    # Extraire les pressions par nœud (utiliser la dernière valeur de la série temporelle)
    node_pressure = {}
    if sim_results and 'node' in sim_results:
        node_pressure_ts = sim_results.get('node', {}).get('pressure_ts', {})
        for node_id, pressures in node_pressure_ts.items():
            if pressures:
                node_pressure[node_id] = pressures[-1]  # Dernière valeur
    
    # Calculer les PDC de segments basées sur les pressions des nœuds
    # Pour chaque lien, approximer la PDC par la différence de pression entre ses nœuds
    link_pdc = {}
    if node_pressure and 'link' in sim_results:
        link_nodes = {}
        try:
            for link_id in wn_sim.getLinkNameID():
                link_obj = wn_sim.getLink(link_id)
                link_nodes[link_id] = (link_obj.start_node, link_obj.end_node)
        except:
            pass
        
        for link_id, (node1, node2) in link_nodes.items():
            p1 = node_pressure.get(str(node1), 0)
            p2 = node_pressure.get(str(node2), 0)
            # PDC = différence de pression (valeur absolue)
            link_pdc[link_id] = abs(p1 - p2)
    
    # Décharger le réseau de simulation
    if wn_sim:
        wn_sim.unload()
    
    # Calculer toutes les PDC de segments pour échelle dynamique
    all_segment_drops = list(link_pdc.values())
    if all_segment_drops:
        max_seg_drop = max(all_segment_drops)
        min_seg_drop = min(all_segment_drops)
        seg_drop_range = max_seg_drop - min_seg_drop if max_seg_drop != min_seg_drop else 1
    else:
        max_seg_drop = min_seg_drop = seg_drop_range = 1
    
    def get_seg_color(pdc_value):
        normalized = (pdc_value - min_seg_drop) / seg_drop_range if seg_drop_range > 0 else 0
        if normalized > 0.66:
            return '#dc2626'
        elif normalized > 0.33:
            return '#f59e0b'
        else:
            return '#10b981'
    
    for target_id, pressure_drop, target_pressure in all_drops:
        target_coords = geometry['node_coords'].get(target_id)
        if not target_coords:
            continue
        
        target_data = data['profiles'].get(target_id, {})
        
        # Trouver le chemin réel avec les infos de liens
        from core.performance_curves import _build_topology_with_lengths, _shortest_path
        wn = charger_reseau(inp_path)
        try:
            topo_adj, link_meta = _build_topology_with_lengths(wn)
            path_data = _shortest_path(topo_adj, source_node, target_id)
        finally:
            wn.unload()
        
        path_coords = _get_path_coordinates(geometry, [item['node'] for item in path_data])
        
        if len(path_coords) < 2:
            continue
        
        # Trouver le segment le plus défavorable (max PDC)
        max_seg_pdc = 0
        worst_segment = ""
        for item in path_data:
            link_id = item.get('link_in', '')
            if link_id and link_id in link_pdc:
                pdc = link_pdc[link_id]
                if pdc > max_seg_pdc:
                    max_seg_pdc = pdc
                    worst_segment = link_id
        
        # Couleur basée sur le rang relatif de la chute de pression
        path_color = get_color_from_rank(pressure_drop)
        
        # Extraire x et y pour le tracé
        x_coords = [coord[0] for coord in path_coords]
        y_coords = [coord[1] for coord in path_coords]
        
        # Ligne épaisse suivant le chemin réel
        ax.plot(
            x_coords,
            y_coords,
            color=path_color,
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
                color=path_color,
                alpha=0.6,
                zorder=3,
            )
            ax.add_patch(arrow)
        
        # Annotation sur le nœud terminal avec le segment le plus défavorable
        conformity = target_data.get('conformity_rate', 0)
        if worst_segment and max_seg_pdc > 0:
            annotation_text = (
                f"{target_id}\n"
                f"ΔP: {pressure_drop:.1f}m\n"
                f"Max seg: {worst_segment} ({max_seg_pdc:.2f}m)"
            )
        else:
            annotation_text = (
                f"{target_id}\n"
                f"ΔP: {pressure_drop:.1f}m"
            )
        
        # Couleur basée sur le rang relatif (même logique que le chemin)
        if get_color_from_rank(pressure_drop) == '#dc2626':
            bbox_color = '#fee2e2'
            edge_color = '#dc2626'
        elif get_color_from_rank(pressure_drop) == '#f59e0b':
            bbox_color = '#fef3c7'
            edge_color = '#f59e0b'
        else:
            bbox_color = '#d1fae5'
            edge_color = '#10b981'
        
        ax.annotate(
            annotation_text,
            xy=target_coords,
            xytext=(15, 15),
            textcoords='offset points',
            fontsize=9,
            fontweight='bold',
            color='#1f2937',
            bbox=dict(
                boxstyle='round,pad=0.6',
                facecolor=bbox_color,
                edgecolor=edge_color,
                linewidth=2,
                alpha=0.95,
            ),
            arrowprops=dict(
                arrowstyle='->',
                color=edge_color,
                lw=1.5,
            ),
            zorder=10,
            annotation_clip=False,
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
    
    ax.annotate(
        f"{source_node}\nP: {source_pressure:.1f}m",
        xy=source_coords,
        xytext=(-15, -25),
        textcoords='offset points',
        fontsize=10,
        fontweight='bold',
        color='#1e40af',
        bbox=dict(
            boxstyle='round,pad=0.5',
            facecolor='#dbeafe',
            edgecolor='#2563eb',
            linewidth=2,
            alpha=0.95,
        ),
        arrowprops=dict(
            arrowstyle='->',
            color='#2563eb',
            lw=1.5,
        ),
        zorder=10,
    )
    
    # Gestion du Header
    if ax_head:
        ax_head.text(0.5, 0.5, f"{title.upper()}" if title else "PRESSURE DROP PROFILES", 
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
            'Mean Pressure (m)',
            width="2.5%",
            pad=0.02,
            ticksize=8,
        )
        cbar.ax.axhline(y=pressure_min, color='red', linestyle='--', linewidth=2, alpha=0.8)
        cbar.ax.text(1.15, pressure_min, f'{pressure_min}m (min)', va='center', fontsize=8, color='red', fontweight='bold')
    else:
        cbar = add_slim_colorbar(
            ax,
            sm,
            'Pression moyenne (m)',
            width="2.0%",
            pad=0.35,
            ticksize=8,
        )
        cbar.ax.axhline(y=pressure_min, color='red', linestyle='--', linewidth=2, alpha=0.8)
        cbar.ax.text(1.15, pressure_min, f'{pressure_min}m (min)', va='center', fontsize=8, color='red', fontweight='bold')
    
    # Titre (only if no header to avoid duplication)
    if add_title and not ax_head:
        if title:
            ax.set_title(title, fontsize=14, fontweight='bold', pad=15)
        else:
            title_text = f"Pressure Drop Profiles: {source_node} → Terminals"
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
