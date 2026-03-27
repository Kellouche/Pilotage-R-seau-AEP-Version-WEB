#!/usr/bin/env python3
"""
Courbes temporelles de pression pour jonctions sélectionnées.

Ce script trace les profils de pression sur 24h pour une liste de jonctions,
avec visualisation des seuils de conformité (min/max).

Usage:
    python scripts/plot_pressure_profiles.py <fichier.inp> --junctions J1 J2 J3 --output courbes.png
    python scripts/plot_pressure_profiles.py projects/AKID_LOTFI/data/AKID_LOTFI13-Base.inp -j BD1339 BD2174 BD2481
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Ajouter le répertoire racine au path pour les imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.pressure_profiles import (
    extract_pressure_profiles,
    plot_pressure_profiles,
    export_pressure_profiles_csv,
    DEFAULT_PRESSURE_MIN,
    DEFAULT_PRESSURE_MAX,
)


def main():
    parser = argparse.ArgumentParser(
        description="Trace les profils de pression temporelle pour des jonctions sélectionnées.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemples:
  python scripts/plot_pressure_profiles.py reseau.inp -j J1 J2 J3
  python scripts/plot_pressure_profiles.py reseau.inp -j BD1339 BD2174 -o pression.png --csv pressions.csv
  python scripts/plot_pressure_profiles.py reseau.inp -j J_Z1 J_Z2 --min 25 --max 60
        """,
    )
    parser.add_argument("inp", help="Chemin vers le fichier EPANET .inp")
    parser.add_argument(
        "-j", "--junctions",
        nargs="+",
        required=True,
        help="Liste des identifiants de jonctions à analyser",
    )
    parser.add_argument(
        "-o", "--output",
        help="Chemin du fichier image de sortie (PNG)",
    )
    parser.add_argument(
        "--csv",
        help="Chemin du fichier CSV de sortie",
    )
    parser.add_argument(
        "--min",
        type=float,
        default=DEFAULT_PRESSURE_MIN,
        help=f"Seuil de pression minimale en mètres (défaut: {DEFAULT_PRESSURE_MIN})",
    )
    parser.add_argument(
        "--max",
        type=float,
        default=DEFAULT_PRESSURE_MAX,
        help=f"Seuil de pression maximale en mètres (défaut: {DEFAULT_PRESSURE_MAX})",
    )
    parser.add_argument(
        "--title",
        help="Titre personnalisé pour le graphique",
    )
    parser.add_argument(
        "--no-legend",
        action="store_true",
        help="Masquer la légende",
    )
    parser.add_argument(
        "--no-stats",
        action="store_true",
        help="Masquer les statistiques sur le graphique",
    )
    
    args = parser.parse_args()
    
    # Vérifier que le fichier INP existe
    if not Path(args.inp).exists():
        print(f"Erreur: Fichier introuvable: {args.inp}")
        sys.exit(1)
    
    print(f"Chargement du réseau: {args.inp}")
    print(f"Jonctions analysées: {', '.join(args.junctions)}")
    print(f"Seuils: min={args.min}m, max={args.max}m")
    
    # Extraire les profils
    data = extract_pressure_profiles(
        args.inp,
        args.junctions,
        pressure_min=args.min,
        pressure_max=args.max,
    )
    
    print(f"Jonctions trouvées: {', '.join(data['found_nodes'])}")
    if data['missing_nodes']:
        print(f"Jonctions non trouvées: {', '.join(data['missing_nodes'])}")
    
    # Afficher les statistiques
    print("\nStatistiques de pression:")
    for node_id, node_data in data["profiles"].items():
        print(f"  {node_id}: min={node_data['min_pressure']:.2f}m, max={node_data['max_pressure']:.2f}m, "
              f"moy={node_data['mean_pressure']:.2f}m, conformité={node_data['conformity_rate']:.1f}%")
    
    # Générer le graphique
    output_path = args.output
    if not output_path:
        # Générer un nom par défaut
        output_path = f"pressure_profiles_{'_'.join(args.junctions[:3])}.png"
    
    generated = plot_pressure_profiles(
        data,
        output_path=output_path,
        title=args.title,
        show_legend=not args.no_legend,
        show_stats=not args.no_stats,
    )
    
    if generated:
        print(f"\nGraphique généré: {generated}")
    
    # Exporter en CSV si demandé
    if args.csv:
        csv_path = export_pressure_profiles_csv(data, args.csv)
        print(f"CSV généré: {csv_path}")


if __name__ == "__main__":
    main()
