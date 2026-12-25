"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-25
Objet : Superposition des profils de pression sur les cartes réseau (profils de chute de pression).
        Les cartes pression/distance et chemin critique biaxial ont été supprimées (phase 6c).
        Chaque trajet est celui de l'eau d'après EPANET, à l'heure la plus défavorable (ADR 0018, 0021).
"""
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
from core.inp_parser import parse_inp_file
from core.pressure_profiles import extract_pressure_profiles
from core.trajet_eau import Trajets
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
    
    # Trajet de l'eau vers chaque cible, à l'heure de sa pression la plus basse : charges et vitesses d'EPANET
    wn_sim = charger_reseau(inp_path)
    sim_results = lancer_simulation(wn_sim)
    noeuds, liens, _ = parse_inp_file(str(inp_path))
    pressions = sim_results.get('node', {}).get('pressure_ts', {})
    reseau = Trajets(noeuds, liens, {
        'time_hours': sim_results.get('time', {}).get('hours', []),
        'node_pressure_ts': pressions,
        'link_velocity_ts': sim_results.get('link', {}).get('velocity_ts', {}),
    })
    trajets = {}
    for target_id, _ in all_drops:
        serie = pressions.get(target_id) or []
        trajet = reseau.trajet(target_id, min(range(len(serie)), key=lambda k: serie[k])) if serie else None
        # Une cible que cette source n'alimente pas à cette heure n'a rien à faire sur sa carte.
        if trajet and trajet['source'] == source_node:
            trajets[target_id] = trajet['points']
    all_drops = [d for d in all_drops if d[0] in trajets]
    
    # Altitude de la source : pour un réservoir EPANET, la cote EST la charge
    source_elevation = None
    try:
        source_elevation = float(wn_sim.getNodeElevations(wn_sim.getNodeIndex(source_node)))
    except Exception:
        source_elevation = None
    
    # Décharger le réseau de simulation
    wn_sim.unload()
    if not all_drops:
        raise ValueError(f"Aucun nœud cible alimenté par {source_node} à son heure la plus défavorable")
    
    etiquettes_placees = []
    for target_id, target_pressure in all_drops:
        target_coords = geometry['node_coords'].get(target_id)
        if not target_coords:
            continue
        
        points = trajets[target_id]
        path_coords = _get_path_coordinates(geometry, [p['noeud'] for p in points])
        
        if len(path_coords) < 2:
            continue
        
        # Conduite qui perd le plus de charge ; pompes et vannes la changent par réglage, elles ne comptent pas
        max_seg_pdc, worst_segment = max(
            ((a['charge'] - b['charge'], b['lien']) for a, b in zip(points, points[1:]) if b['type_lien'] == 'pipe'),
            default=(0.0, ''),
        )
        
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
                titre_figure += f" | Profil de demande : {formater_scenario(scenario_name)}"
    note_scenario = f"Profil de demande : {formater_scenario(scenario_name)}" if scenario_name else None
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
