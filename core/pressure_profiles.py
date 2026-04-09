"""
Module de génération de profils de pression temporelle.

Ce module fournit des fonctions pour extraire et visualiser les pressions
sur 24h pour des jonctions sélectionnées, avec visualisation des seuils
de conformité.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Dict, Any

# Configuration matplotlib pour environnement web (backend non-GUI)
import matplotlib
matplotlib.use('Agg')

import matplotlib.pyplot as plt
import matplotlib as mpl
import numpy as np

from core.branding import AUTHOR_NAME, PROGRAM_NAME, add_branding_header
from core.plot_layout import create_standard_figure, apply_standard_layout, move_legend_to_axis, tighten_axes
from core.epanet_interface import charger_reseau, lancer_simulation

# Configuration matplotlib
mpl.rcParams['font.family'] = 'Times New Roman'
mpl.rcParams['axes.titleweight'] = 'bold'
mpl.rcParams['axes.labelweight'] = 'normal'

# Seuils de pression par défaut (en mètres)
DEFAULT_PRESSURE_MIN = 20.0
DEFAULT_PRESSURE_MAX = 70.0

# Style des graphiques
FIGSIZE = (12, 6)
TITLE_FONTSIZE = 13
LABEL_FONTSIZE = 10
LEGEND_FONTSIZE = 9


def extract_pressure_profiles(
    inp_path: str,
    junction_ids: List[str],
    pressure_min: float = DEFAULT_PRESSURE_MIN,
    pressure_max: float = DEFAULT_PRESSURE_MAX,
) -> dict:
    """
    Extrait les profils de pression temporelle pour les jonctions spécifiées.
    
    Args:
        inp_path: Chemin vers le fichier EPANET .inp
        junction_ids: Liste des identifiants de jonctions
        pressure_min: Seuil de pression minimale (m)
        pressure_max: Seuil de pression maximale (m)
    
    Returns:
        Dictionnaire avec time_hours, pressures par jonction, et métadonnées
    """
    # Charger le réseau
    wn = charger_reseau(inp_path)
    
    try:
        # Lancer la simulation hydraulique
        results = lancer_simulation(wn)
        
        time_hours = results["time"]["hours"]
        pressure_ts = results["node"]["pressure_ts"]
        head_ts = results.get("node", {}).get("head_ts", {}) or {}

        # Préparer les élévations pour reconstruire la charge si nécessaire
        try:
            all_nodes = [str(x) for x in wn.getNodeNameID()]
            elevations = [float(x) for x in wn.getNodeElevations()]
            elev_by_node = {
                all_nodes[i]: elevations[i]
                for i in range(min(len(all_nodes), len(elevations)))
            }
        except Exception:
            elev_by_node = {}
        
        # Vérifier que les jonctions existent
        available_nodes = set(pressure_ts.keys())
        requested_nodes = set(junction_ids)
        missing_nodes = requested_nodes - available_nodes
        found_nodes = requested_nodes & available_nodes
        
        # Extraire les pressions pour les jonctions trouvées
        profiles = {}
        for node_id in junction_ids:
            if node_id in pressure_ts:
                pressures = pressure_ts[node_id]
                # Calculer la charge hydraulique (Head)
                heads = []
                if head_ts and node_id in head_ts and head_ts.get(node_id):
                    try:
                        heads = [float(v) for v in head_ts.get(node_id, [])]
                    except Exception:
                        heads = []
                if not heads:
                    elev = float(elev_by_node.get(node_id, 0.0))
                    heads = [float(p) + elev for p in pressures]

                # Calculer les statistiques de conformité (pression)
                non_conform_min = sum(1 for p in pressures if p < pressure_min)
                non_conform_max = sum(1 for p in pressures if p > pressure_max)
                total_steps = len(pressures)
                
                profiles[node_id] = {
                    "pressures": pressures,
                    "min_pressure": min(pressures) if pressures else 0.0,
                    "max_pressure": max(pressures) if pressures else 0.0,
                    "mean_pressure": float(np.mean(pressures)) if pressures else 0.0,
                    "heads": heads,
                    "min_head": min(heads) if heads else 0.0,
                    "max_head": max(heads) if heads else 0.0,
                    "mean_head": float(np.mean(heads)) if heads else 0.0,
                    "non_conform_min_count": non_conform_min,
                    "non_conform_max_count": non_conform_max,
                    "conformity_rate": 100.0 * (total_steps - non_conform_min - non_conform_max) / total_steps if total_steps > 0 else 0.0,
                }
        
        return {
            "time_hours": time_hours,
            "profiles": profiles,
            "pressure_min": pressure_min,
            "pressure_max": pressure_max,
            "network_name": Path(inp_path).stem,
            "found_nodes": list(found_nodes),
            "missing_nodes": list(missing_nodes),
        }
    
    finally:
        wn.unload()


def plot_pressure_profiles(
    data: dict,
    output_path: Optional[str] = None,
    title: Optional[str] = None,
    show_legend: bool = True,
    show_stats: bool = True,
    figsize: tuple = FIGSIZE,
    export_profile: str = "STANDARD",
) -> Optional[str]:
    """
    Trace les courbes temporelles de pression avec seuils de conformité.
    Utilise le nouveau layout matriciel flexible.
    """
    from core.plot_layout import create_flexible_figure
    
    time_hours = data["time_hours"]
    profiles = data["profiles"]
    pressure_min = data["pressure_min"]
    pressure_max = data["pressure_max"]
    network_name = data["network_name"]
    
    # Création du layout flexible
    axes_dict = create_flexible_figure(profile=export_profile, figsize=figsize)
    fig = axes_dict["fig"]
    ax = axes_dict["map"] # Zone de dessin centrale
    ax_leg = axes_dict.get("legend")
    ax_head = axes_dict.get("header")
    ax_foot = axes_dict.get("footer")
    
    # Couleurs pour les différentes jonctions
    colors = plt.cm.tab10(np.linspace(0, 1, len(profiles)))
    
    # Tracer les courbes de pression pour chaque jonction
    for idx, (node_id, node_data) in enumerate(profiles.items()):
        pressures = node_data["pressures"]
        ax.plot(
            time_hours,
            pressures,
            label=f"{node_id} (min={node_data['min_pressure']:.1f}m)",
            color=colors[idx],
            linewidth=2.0,
            marker='o' if len(time_hours) <= 24 else None,
            markersize=4,
            markevery=max(1, len(time_hours)//12),
        )
    
    # Lignes horizontales pour les seuils
    ax.axhline(y=pressure_min, color='#dc2626', linestyle='--', linewidth=1.5, label=f'Min {pressure_min}m', alpha=0.7)
    ax.axhline(y=pressure_max, color='#ea580c', linestyle='--', linewidth=1.5, label=f'Max {pressure_max}m', alpha=0.7)
    ax.axhspan(pressure_min, pressure_max, alpha=0.1, color='#22c55e', label='Compliance')
    
    # Configuration des axes
    ax.set_xlabel('Time (hours)', fontsize=LABEL_FONTSIZE)
    ax.set_ylabel('Pressure (m)', fontsize=LABEL_FONTSIZE)
    ax.grid(True, alpha=0.25, linestyle='-')
    ax.set_xlim(0, max(time_hours))
    ax.set_xticks(range(0, int(max(time_hours)) + 1, 2))
    
    # Gestion du Header
    header_str = title if title else f"PRESSURE PROFILES - {network_name.upper()}"
    if ax_head:
        ax_head.text(0.5, 0.5, header_str, ha='center', va='center', fontsize=12, fontweight='bold', transform=ax_head.transAxes)
    elif export_profile == "STANDARD":
        ax.set_title(header_str)
    
    # Gestion de la Légende
    if ax_leg and show_legend:
        ax_leg.legend(*ax.get_legend_handles_labels(), loc='center', ncol=max(1, (len(profiles)+2)//2), frameon=True, fontsize=LEGEND_FONTSIZE)
    elif show_legend and export_profile != "MINIMAL":
        ax.legend(loc='upper right', fontsize=LEGEND_FONTSIZE)
    
    # Statistiques textuelles (incrustées si besoin ou dans le footer?)
    if show_stats and profiles:
        stats_text = " | ".join([f"{nid}: {nd['conformity_rate']:.0f}%" for nid, nd in profiles.items()])
        if ax_foot:
            ax_foot.text(0.01, 0.5, f"Conf: {stats_text}", ha='left', va='center', fontsize=8, color="#4b5563", transform=ax_foot.transAxes)
        else:
            ax.text(0.02, 0.02, f"Conf: {stats_text}", transform=ax.transAxes, fontsize=8, color="#4b5563", bbox=dict(facecolor='white', alpha=0.7))

    # Branding & Footer
    if ax_foot:
        add_branding_header(fig, ax=ax_foot)
    elif export_profile != "MINIMAL":
        add_branding_header(fig)
    
    # Sauvegarder si output_path spécifié
    if output_path:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out, dpi=300, bbox_inches='tight')
        plt.close(fig)
        return str(out)
    
    plt.show()
    return None


def export_pressure_profiles_csv(
    data: dict,
    output_path: str,
) -> str:
    """
    Exporte les profils de pression en format CSV.
    
    Args:
        data: Dictionnaire retourné par extract_pressure_profiles
        output_path: Chemin du fichier CSV de sortie
    
    Returns:
        Chemin du fichier généré
    """
    import csv
    
    time_hours = data["time_hours"]
    profiles = data["profiles"]
    
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    
    # En-têtes
    headers = ["Time_h"] + list(profiles.keys())
    
    with open(out, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        
        # Données
        for i, t in enumerate(time_hours):
            row = [f"{t:.2f}"]
            for node_id in profiles.keys():
                pressures = profiles[node_id]["pressures"]
                row.append(f"{pressures[i]:.2f}" if i < len(pressures) else "")
            writer.writerow(row)
        
        # Ligne vide
        writer.writerow([])
        
        # Statistiques
        writer.writerow(["Statistiques"])
        writer.writerow(["Jonction", "Min (m)", "Max (m)", "Moyenne (m)", "Taux conformité (%)"])
        for node_id, node_data in profiles.items():
            writer.writerow([
                node_id,
                f"{node_data['min_pressure']:.2f}",
                f"{node_data['max_pressure']:.2f}",
                f"{node_data['mean_pressure']:.2f}",
                f"{node_data['conformity_rate']:.1f}",
            ])
    
    return str(out)


def generate_pressure_profiles_for_crossing(
    inp_path: str,
    source_node: str,
    target_nodes: List[str],
    output_dir: str,
    pressure_min: float = DEFAULT_PRESSURE_MIN,
    pressure_max: float = DEFAULT_PRESSURE_MAX,
    scenario_name: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Génère les profils de pression pour un croisement (source -> cibles).
    
    Cette fonction est conçue pour analyser les profils de chute de pression
    le long d'un trajet hydraulique, utile pour les analyses de branches critiques.
    
    Args:
        inp_path: Chemin vers le fichier EPANET .inp
        source_node: Identifiant du nœud source (réservoir/tank)
        target_nodes: Liste des nœuds cibles à analyser
        output_dir: Répertoire de sortie pour les fichiers générés
        pressure_min: Seuil de pression minimale (m)
        pressure_max: Seuil de pression maximale (m)
        scenario_name: Nom du scénario (optionnel)
    
    Returns:
        Dictionnaire avec les chemins des fichiers générés et les statistiques
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Tous les nœuds à analyser (source + cibles)
    all_nodes = [source_node] + target_nodes
    
    # Extraire les profils
    data = extract_pressure_profiles(
        inp_path,
        all_nodes,
        pressure_min=pressure_min,
        pressure_max=pressure_max,
    )
    
    # Générer le nom de base pour les fichiers
    base_name = f"pressure_profile_{source_node}_to_{'_'.join(target_nodes[:3])}"
    if scenario_name:
        base_name = f"{base_name}_{scenario_name}"
    
    # Generate the chart
    title = f"Pressure profiles: {source_node} → {', '.join(target_nodes)}"
    if scenario_name:
        title = f"{title} | {scenario_name}"
    
    png_path = output_dir / f"{base_name}.png"
    plot_pressure_profiles(
        data,
        output_path=str(png_path),
        title=title,
    )
    
    # Exporter en CSV
    csv_path = output_dir / f"{base_name}.csv"
    export_pressure_profiles_csv(data, str(csv_path))
    
    # Calculer les chutes de pression depuis la source
    pressure_drops = {}
    source_data = data["profiles"].get(source_node)
    if source_data:
        source_pressures = source_data["pressures"]
        for target_id in target_nodes:
            if target_id in data["profiles"]:
                target_pressures = data["profiles"][target_id]["pressures"]
                drops = [s - t for s, t in zip(source_pressures, target_pressures)]
                pressure_drops[target_id] = {
                    "drops": drops,
                    "max_drop": max(drops) if drops else 0.0,
                    "mean_drop": float(np.mean(drops)) if drops else 0.0,
                }
    
    return {
        "png_path": str(png_path),
        "csv_path": str(csv_path),
        "profiles": data["profiles"],
        "pressure_drops": pressure_drops,
        "source_node": source_node,
        "target_nodes": target_nodes,
    }
