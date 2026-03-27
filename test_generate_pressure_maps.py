"""
Script de test pour générer les cartes de pression superposées.
"""

from pathlib import Path
import re
from core.pressure_map_overlay import export_pressure_drop_map, export_pressure_distance_map

# Configuration
PROJECT_DIR = Path("projects/SC2026-Base_TEST")
INP_PATH = PROJECT_DIR / "data" / "SC2026-Base.inp"
OUTPUT_DIR = PROJECT_DIR / "outputs" / "cartes"
PRESSURE_MIN = 20.0
PRESSURE_MAX = 70.0
SCENARIO_NAME = "normal"

print("=" * 80)
print("GÉNÉRATION DES CARTES DE PRESSION SUPERPOSÉES")
print("=" * 80)

# Chercher les fichiers branches_critiques_*_source_*.txt
source_files = list(OUTPUT_DIR.glob("branches_critiques_*_source_*.txt"))

print(f"\n✓ Fichiers branches_critiques trouvés: {len(source_files)}")

for txt_file in source_files:
    print(f"\n{'='*80}")
    print(f"Traitement: {txt_file.name}")
    print(f"{'='*80}")
    
    try:
        # Extraire le nom de la source depuis le nom du fichier
        match = re.search(r'source_(.+)\.txt$', txt_file.name)
        if not match:
            print(f"  ⚠ Impossible d'extraire le nom de la source, skip")
            continue
        
        source_id = match.group(1)
        print(f"  Source identifiée: {source_id}")
        
        # Lire le fichier pour extraire les nœuds terminaux
        terminal_nodes = []
        with open(txt_file, 'r', encoding='utf-8') as f:
            content = f.read()
            # Chercher les lignes "Profil #N: NODE_ID"
            profile_matches = re.findall(r'Profil #\d+:\s+(\S+)', content)
            terminal_nodes = profile_matches[:10]  # Limiter à 10
        
        if not terminal_nodes:
            print(f"  ⚠ Aucun terminal trouvé pour source {source_id}, skip")
            continue
        
        print(f"  ✓ Terminaux trouvés: {len(terminal_nodes)}")
        print(f"    {', '.join(terminal_nodes[:5])}{'...' if len(terminal_nodes) > 5 else ''}")
        
        # Carte 1: Profils de chute de pression
        print(f"\n  [1/2] Génération carte profils chute pression...")
        try:
            map_path = OUTPUT_DIR / f"carte_profils_chute_pression_{source_id}.png"
            export_pressure_drop_map(
                inp_path=str(INP_PATH),
                source_node=source_id,
                target_nodes=terminal_nodes,
                output_path=str(map_path),
                pressure_min=PRESSURE_MIN,
                pressure_max=PRESSURE_MAX,
                scenario_name=SCENARIO_NAME,
            )
            print(f"  ✓ Carte générée: {map_path.name}")
        except Exception as e:
            print(f"  ✗ Erreur: {e}")
            import traceback
            traceback.print_exc()
        
        # Carte 2: Comparatif pression/distance
        print(f"\n  [2/2] Génération carte comparatif pression/distance...")
        try:
            ordered_path = [source_id] + terminal_nodes[:15]
            map_path = OUTPUT_DIR / f"carte_comparatif_pression_distance_{source_id}.png"
            export_pressure_distance_map(
                inp_path=str(INP_PATH),
                path_nodes=ordered_path,
                output_path=str(map_path),
                pressure_min=PRESSURE_MIN,
                pressure_max=PRESSURE_MAX,
                scenario_name=SCENARIO_NAME,
            )
            print(f"  ✓ Carte générée: {map_path.name}")
        except Exception as e:
            print(f"  ✗ Erreur: {e}")
            import traceback
            traceback.print_exc()
    
    except Exception as e:
        print(f"  ✗ Erreur traitement {txt_file.name}: {e}")
        import traceback
        traceback.print_exc()

print(f"\n{'='*80}")
print("TERMINÉ")
print(f"{'='*80}")

# Lister les cartes générées
print("\nCartes générées:")
for carte in sorted(OUTPUT_DIR.glob("carte_*.png")):
    print(f"  - {carte.name}")
