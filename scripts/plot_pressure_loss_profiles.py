#!/usr/bin/env python3
"""
Script standalone pour tracer les profils de pertes de charge (PDC)
le long des branches critiques.

Lit les CSV de profils de chute de pression et génère des graphiques
montrant la distribution spatiale des pertes de charge.

Usage:
    python scripts/plot_pressure_loss_profiles.py projects/AKID_LOTFI13-Base
    python scripts/plot_pressure_loss_profiles.py projects/AKID_LOTFI13-Base --source wNode_7
    python scripts/plot_pressure_loss_profiles.py projects/AKID_LOTFI13-Base --csv profils_chute_pression_ensemble.csv
    python scripts/plot_pressure_loss_profiles.py projects/AKID_LOTFI13-Base --all
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Configuration matplotlib avant les imports pyplot
import matplotlib
matplotlib.use('Agg')

from core.pressure_loss_profiles import (
    export_profiles_csv,
    generate_all_pressure_loss_profiles,
    load_profiles_from_csv,
    plot_pressure_loss_profiles,
)


def main():
    parser = argparse.ArgumentParser(
        description="Profils de pertes de charge (PDC) le long des branches critiques",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemples:
  %(prog)s projects/AKID_LOTFI13-Base
  %(prog)s projects/AKID_LOTFI13-Base --source wNode_7
  %(prog)s projects/AKID_LOTFI13-Base --all
  %(prog)s projects/AKID_LOTFI13-Base --csv profils_chute_pression_source_wNode_1.csv --max-profiles 3
        """,
    )
    parser.add_argument("project_path", help="Chemin du projet")
    parser.add_argument("--source", "-s", default=None, help="ID de la source à tracer (défaut: toutes)")
    parser.add_argument("--csv", "-c", default=None, help="Nom du fichier CSV spécifique")
    parser.add_argument("--output", "-o", default=None, help="Dossier de sortie (défaut: outputs/courbes/pression_vitesse)")
    parser.add_argument("--max-profiles", type=int, default=5, help="Nombre max de profils par source (défaut: 5)")
    parser.add_argument("--no-pressure", action="store_true", help="Masquer les courbes de pression")
    parser.add_argument("--no-segments", action="store_true", help="Masquer les annotations de segments")
    parser.add_argument("--dpi", type=int, default=300, help="Résolution de sortie (défaut: 300)")
    parser.add_argument("--all", action="store_true", help="Générer tous les profils pour tous les CSV trouvés")
    args = parser.parse_args()

    project_path = Path(args.project_path)
    if not project_path.exists():
        print(f"Erreur: projet introuvable: {project_path}")
        sys.exit(1)

    csv_dir = project_path / "outputs" / "courbes" / "pression_vitesse"
    output_dir = Path(args.output) if args.output else csv_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.all:
        # Générer tous les profils pour tous les CSV
        print(f"Génération de tous les profils PDC pour: {project_path.name}")
        generated = generate_all_pressure_loss_profiles(
            project_path,
            output_dir=output_dir,
            max_profiles=args.max_profiles,
            show_pressure=not args.no_pressure,
            show_segments=not args.no_segments,
            dpi=args.dpi,
        )
        if generated:
            print(f"\n{len(generated)} fichiers générés:")
            for f in generated:
                print(f"  - {f.name}")
        else:
            print("Aucun fichier généré. Vérifiez que les CSV de profils existent.")
        sys.exit(0)

    # Traiter un CSV spécifique ou le défaut
    if args.csv:
        csv_path = csv_dir / args.csv
    else:
        # Chercher le CSV ensemble par défaut
        csv_path = csv_dir / "profils_chute_pression_ensemble.csv"
        if not csv_path.exists():
            csv_path = csv_dir / "profils_chute_pression.csv"

    if not csv_path.exists():
        print(f"Erreur: fichier CSV introuvable: {csv_path}")
        print(f"CSV disponibles dans {csv_dir}:")
        for f in sorted(csv_dir.glob("profils_chute_pression*.csv")):
            print(f"  - {f.name}")
        sys.exit(1)

    print(f"Lecture: {csv_path.name}")
    profiles_data = load_profiles_from_csv(csv_path)
    print(f"  Scénario: {profiles_data['scenario']}")
    print(f"  Sources: {list(profiles_data['sources'].keys())}")
    print(f"  Profils: {profiles_data['profile_count']}")

    if profiles_data["profile_count"] == 0:
        print("Aucun profil trouvé dans le CSV.")
        sys.exit(1)

    generated = []

    if args.source:
        # Tracer une source spécifique
        if args.source not in profiles_data["sources"]:
            print(f"Erreur: source '{args.source}' introuvable.")
            print(f"Sources disponibles: {list(profiles_data['sources'].keys())}")
            sys.exit(1)

        safe_source = "".join(c if c.isalnum() or c in ("_", "-") else "_" for c in args.source)
        csv_stem = csv_path.stem
        png_path = output_dir / f"profil_pdc_{csv_stem}_{safe_source}.png"

        result = plot_pressure_loss_profiles(
            profiles_data,
            source_id=args.source,
            output_path=png_path,
            max_profiles=args.max_profiles,
            show_pressure=not args.no_pressure,
            show_segments=not args.no_segments,
            dpi=args.dpi,
        )
        if result:
            generated.append(result)
            print(f"  Généré: {result.name}")

        csv_out = output_dir / f"profil_pdc_{csv_stem}_{safe_source}.csv"
        csv_result = export_profiles_csv(
            profiles_data, source_id=args.source,
            output_path=csv_out, max_profiles=args.max_profiles,
        )
        if csv_result:
            generated.append(csv_result)
            print(f"  Généré: {csv_result.name}")
    else:
        # Tracer toutes les sources
        csv_stem = csv_path.stem
        for source_id in profiles_data["sources"]:
            safe_source = "".join(c if c.isalnum() or c in ("_", "-") else "_" for c in source_id)
            png_path = output_dir / f"profil_pdc_{csv_stem}_{safe_source}.png"

            result = plot_pressure_loss_profiles(
                profiles_data,
                source_id=source_id,
                output_path=png_path,
                max_profiles=args.max_profiles,
                show_pressure=not args.no_pressure,
                show_segments=not args.no_segments,
                dpi=args.dpi,
            )
            if result:
                generated.append(result)
                print(f"  Généré: {result.name}")

            csv_out = output_dir / f"profil_pdc_{csv_stem}_{safe_source}.csv"
            csv_result = export_profiles_csv(
                profiles_data, source_id=source_id,
                output_path=csv_out, max_profiles=args.max_profiles,
            )
            if csv_result:
                generated.append(csv_result)
                print(f"  Généré: {csv_result.name}")

    if generated:
        print(f"\n{len(generated)} graphique(s) généré(s) dans: {output_dir}")
    else:
        print("Aucun graphique généré.")
        sys.exit(1)


if __name__ == "__main__":
    main()
