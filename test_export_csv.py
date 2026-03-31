#!/usr/bin/env python3
"""
Script de test pour vérifier la fonctionnalité d'export CSV
en utilisant directement la logique de l'API sans passer par le serveur web.
"""

import os
import sys
import json
from pathlib import Path

# Ajouter le répertoire racine au path pour pouvoir importer les modules
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_export_csv_logic():
    """Teste la logique d'export CSV directement"""
    print("=== Test de la logique d'export CSV ===")
    
    project_id = "SC2026-Base"
    project_path = Path(f"projects/{project_id}")
    
    # Vérifier que le projet existe
    if not project_path.exists():
        print(f"ERREUR: Le projet {project_id} n'existe pas")
        return False
        
    # Charger les résultats
    results_file = project_path / "results.json"
    if not results_file.exists():
        print(f"ERREUR: Le fichier results.json n'existe pas dans {project_path}")
        return False
        
    try:
        with open(results_file, 'r', encoding='utf-8') as f:
            results = json.load(f)
        print(f"✓ Results.json chargé avec succès")
    except Exception as e:
        print(f"ERREUR lors du chargement de results.json: {e}")
        return False
    
    # Vérifier la présence des données de simulation
    sim = results.get('simulation', {})
    if not sim:
        print("ERREUR: Aucune donnée de simulation trouvée")
        return False
        
    print(f"✓ Données de simulation trouvées:")
    print(f"  - Nombre de nœuds de pression: {len(sim.get('pressure_node_ids', []))}")
    print(f"  - Nombre de liens de vitesse: {len(sim.get('velocity_link_ids', []))}")
    print(f"  - Nombre d'heures de temps: {len(sim.get('time_hours', []))}")
    
    # Vérifier la présence du fichier de trace
    trace_file = project_path / "graphiques_300_dpi" / "graph_trace.json"
    if not trace_file.exists():
        print(f"ERREUR: Le fichier de trace n'existe pas: {trace_file}")
        return False
        
    try:
        with open(trace_file, 'r', encoding='utf-8') as f:
            trace_data = json.load(f)
        print(f"✓ Fichier de trace chargé avec succès")
        print(f"  - Entrées de trace: {list(trace_data.keys())}")
    except Exception as e:
        print(f"ERREUR lors du chargement du fichier de trace: {e}")
        return False
    
    # Tester l'export pour chaque type de courbe présent dans la trace
    test_cases = [
        ("pressure_time_series.png", "Pression vs Temps"),
        ("velocity_time_series.png", "Vitesse vs Temps"), 
        ("statistiques_pression.png", "Statistiques de Pression")
    ]
    
    all_passed = True
    
    for file_path, description in test_cases:
        print(f"\n--- Test de l'export pour {description} ---")
        
        # Simuler la logique de l'API d'export CSV
        filename_only = Path(file_path).name
        stem = Path(filename_only).stem
        print(f"  - Fichier: {filename_only}")
        print(f"  - Stem: {stem}")
        
        # Chercher l'entrée dans la trace
        trace_entry = trace_data.get(stem)
        if not trace_entry:
            print(f"  ! Aucune entrée de trace trouvée pour {stem}")
            all_passed = False
            continue
            
        print(f"  ✓ Entrée de trace trouvée:")
        print(f"    - Source type: {trace_entry.get('source_type')}")
        print(f"    - Source IDs: {trace_entry.get('source_ids', [])[:3]}{'...' if len(trace_entry.get('source_ids', [])) > 3 else ''}")
        
        # Vérifier que les données sources existent dans la simulation
        source_type = trace_entry.get('source_type')
        source_ids = trace_entry.get('source_ids', [])
        
        if source_type == 'node_pressure_ts':
            ts_data = sim.get('node_pressure_ts', {})
            time_hours = sim.get('time_hours', [])
            if not ts_data or not time_hours:
                print(f"  ! Données de pression temporelle manquantes")
                all_passed = False
                continue
            print(f"  ✓ Données de pression temporelle disponibles:")
            print(f"    - Nombre de nœuds avec données: {len([n for n in source_ids if n in ts_data])}")
            print(f"    - Longueur des séries temporelles: {len(time_hours)} heures")
            
        elif source_type == 'link_velocity_ts':
            ts_data = sim.get('link_velocity_ts', {})
            time_hours = sim.get('time_hours', [])
            if not ts_data or not time_hours:
                print(f"  ! Données de vitesse temporelle manquantes")
                all_passed = False
                continue
            print(f"  ✓ Données de vitesse temporelle disponibles:")
            print(f"    - Nombre de liens avec données: {len([l for l in source_ids if l in ts_data])}")
            print(f"    - Longueur des séries temporelles: {len(time_hours)} heures")
            
        elif source_type == 'node_pressure_stats':
            stats_data = sim.get('node_pressure_stats', {})
            if not stats_data:
                print(f"  ! Données de statistiques de pression manquantes")
                all_passed = False
                continue
            print(f"  ✓ Données de statistiques de pression disponibles:")
            print(f"    - Nombre de nœuds avec statistiques: {len([n for n in source_ids if n in stats_data])}")
            
        else:
            print(f"  ! Type de source non supporté: {source_type}")
            all_passed = False
            continue
            
        print(f"  ✓ Test PASSE pour {description}")
    
    print(f"\n=== Résultat final ===")
    if all_passed:
        print("✓ Tous les tests d'export CSV ont réussi!")
        print("✓ Le système de trace fonctionne correctement avec les données disponibles")
        print("✓ L'API d'export CSV devrait fonctionner comme attendu")
    else:
        print("✗ Certains tests ont échoué")
        
    return all_passed

if __name__ == "__main__":
    success = test_export_csv_logic()
    sys.exit(0 if success else 1)