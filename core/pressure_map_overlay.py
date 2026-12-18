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
from matplotlib.colors import Normalize, LinearSegmentedColormap, to_rgba

from core.carte_habillage import placer_etiquette
from core.plot_layout import (
    create_flexible_figure,
    formater_nombre,
    formater_scenario,
    habiller_carte,
    habiller_figure,
    libelle_pression_negative,
    notes_pression_negatives,
    sauvegarder_figure,
    tighten_axes,
)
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
    axes_dict = create_flexible_figure(profile=export_profile)
    fig = axes_dict["fig"]
    ax = axes_dict["map"]
    ax_leg = axes_dict.get("legend")
    
    # Tracer le réseau de base (gris clair)
    _plot_base_network(ax, geometry)
    
    # Créer la colormap pour le gradient de pression
    cmap = create_pressure_gradient_colormap()
    norm = Normalize(vmin=pressure_min, vmax=pressure_max, clip=True)
    
    # Tracer les chemins depuis la source vers chaque terminal
    source_coords = geometry['node_coords'].get(source_node)
    if not source_coords:
        raise ValueError(f"Nœud source {source_node} introuvable dans la géométrie")
    
    source_pressure = data['profiles'].get(source_node, {}).get('mean_pressure')
    
    # Pression terminale mesurée de chaque cible (aucune valeur par défaut)
    all_drops = []
    for target_id in target_nodes:
        if target_id not in geometry['node_coords']:
            continue
        target_pressure = data['profiles'].get(target_id, {}).get('mean_pressure')
        if target_pressure is None:
            continue
        all_drops.append((target_id, target_pressure))
    
    if not all_drops:
        raise ValueError("Aucun noeud cible trouvé")
    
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
    
    # Altitude de la source : pour un réservoir EPANET, la cote EST la charge
    source_elevation = None
    try:
        source_elevation = float(wn_sim.getNodeElevations(wn_sim.getNodeIndex(source_node)))
    except Exception:
        source_elevation = None
    
    # Décharger le réseau de simulation
    if wn_sim:
        wn_sim.unload()
    
    etiquettes_placees = []
    for target_id, target_pressure in all_drops:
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
        
        # Couleur de la pression terminale sur l'échelle du projet (rouge sous le seuil)
        path_color = cmap(norm(target_pressure))
        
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
        
        # Annotation sur le nœud terminal : dépression ou demande non satisfaite
        if target_pressure < 0:
            annotation_text = f"{target_id} · {libelle_pression_negative(target_pressure)}"
        elif worst_segment and max_seg_pdc > 0:
            annotation_text = (
                f"{target_id}\n"
                f"P : {formater_nombre(target_pressure)} m\n"
                f"Segment max : {worst_segment} ({formater_nombre(max_seg_pdc, 2)} m)"
            )
        else:
            annotation_text = (
                f"{target_id}\n"
                f"P : {formater_nombre(target_pressure)} m"
            )
        
        # Étiquette de la même couleur que le chemin
        bbox_color = to_rgba(path_color, 0.15)
        edge_color = path_color
        
        etiquette_xy = placer_etiquette(
            target_coords[0], target_coords[1], annotation_text, etiquettes_placees,
            ax.get_xlim(), ax.get_ylim(),
        )
        ax.annotate(
            annotation_text,
            xy=target_coords,
            xytext=etiquette_xy,
            textcoords='data',
            ha='left',
            va='bottom',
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
            annotation_clip=True,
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
        label=f'Source : {source_node}',
    )
    
    lignes_source = [source_node]
    if source_pressure is not None and source_elevation is not None:
        lignes_source.append(f"Charge : {formater_nombre(source_elevation + source_pressure)} m")
    xs_carte = [c[0] for c in geometry['node_coords'].values()]
    ys_carte = [c[1] for c in geometry['node_coords'].values()]
    a_droite = source_coords[0] > (min(xs_carte) + max(xs_carte)) / 2
    en_haut = source_coords[1] > (min(ys_carte) + max(ys_carte)) / 2
    ax.annotate(
        "\n".join(lignes_source),
        xy=source_coords,
        xytext=(-16 if a_droite else 16, -26 if en_haut else 14),
        textcoords='offset points',
        ha='right' if a_droite else 'left',
        va='top' if en_haut else 'bottom',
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
    
    # Barre de couleur hors du cadre, seulement si elle couvre réellement les valeurs tracées
    pressions_tracees = [pression for _, pression in all_drops]
    if pressions_tracees and any(pressure_min <= v <= pressure_max for v in pressions_tracees):
        sm = ScalarMappable(norm=norm, cmap=cmap)
        sm.set_array([])
        position = ax.get_position()
        cax = fig.add_axes([
            position.x1 + 0.008,
            position.y0 + 0.1 * position.height,
            0.008,
            0.8 * position.height,
        ])
        cbar = fig.colorbar(sm, cax=cax)
        cbar.set_label('Pression moyenne sur 24 h au terminal (m)', fontsize=8.5)
        cbar.ax.tick_params(labelsize=8)

    if ax_leg is not None:
        ax_leg.axis("off")
        handles, labels = ax.get_legend_handles_labels()
        if handles:
            ax_leg.legend(handles, labels, loc='center', ncol=3, fontsize=9, framealpha=0.95)
    
    # Configuration des axes
    _apply_fixed_extent(ax, geometry, pad_ratio=0.005)
    tighten_axes(ax, x_pad=0.0, y_pad=0.0)
    ax.set_aspect('equal', adjustable='box')
    habiller_carte(ax, reseau=geometry)
    ax.set_xlabel('X (m)', fontsize=10)
    ax.set_ylabel('Y (plan)', fontsize=10)
    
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
    
    # Habillage centralisé : titre, note de scénario et signature en pied
    titre_figure = None
    if add_title:
        if title:
            titre_figure = title
        else:
            titre_figure = f"Profils de chute de pression : {source_node} → terminaux"
            if scenario_name:
                titre_figure += f" | {formater_scenario(scenario_name)}"
    note_scenario = f"Scénario : {formater_scenario(scenario_name)}" if scenario_name else None
    notes_negatives = notes_pression_negatives(pression for _, pression in all_drops)
    note_negative = "\n".join(notes_negatives) if notes_negatives else None
    note_pied = "\n".join(x for x in (note_scenario, note_negative) if x) or None
    habiller_figure(fig, titre_figure, note_pied=note_pied)
    
    # Titre désactivable (via style overrides)
    # Sauvegarder
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    sauvegarder_figure(fig, out, dpi=600, bbox_inches='tight', pad_inches=0)
    plt.close(fig)
    
    return str(out)
