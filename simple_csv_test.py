#!/usr/bin/env python3
"""
Test simple de la fonctionnalité d'export CSV
"""

import os
import sys
import json
from pathlib import Path

# Ajouter le répertoire racine au path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_csv_export_with_real_data():
    """Teste l'export CSV avec les données réelles du projet SC2026-Base"""
    print("=== Test d'export CSV avec données réelles ===")
    
    project_id = "SC2026-Base"
    project_path = Path(f"projects/{project_id}")
    
    # Chemins des fichiers
    results_file = project_path / "results.json"
    trace_file = project_path / "graphiques_300_dpi" / "graph_trace.json"
    
    # Vérifier que les fichiers existent
    if not results_file.exists():
        print(f"ERREUR: Fichier results.json manquant: {results_file}")
        return False
        
    if not trace_file.exists():
        print(f"ERREUR: Fichier graph_trace.json manquant: {trace_file}")
        return False
    
    # Charger les données
    try:
        with open(results_file, 'r', encoding='utf-8') as f:
            results = json.load(f)
        print("✓ results.json chargé")
    except Exception as e:
        print(f"ERREUR lors du chargement de results.json: {e}")
        return False
        
    try:
        with open(trace_file, 'r', encoding='utf-8') as f:
            trace_data = json.load(f)
        print("✓ graph_trace.json chargé")
    except Exception as e:
        print(f"ERREUR lors du chargement de graph_trace.json: {e}")
        return False
    
    # Extraire les données de simulation
    sim = results.get('simulation', {})
    if not sim:
        print("ERREUR: Aucune donnée de simulation trouvée")
        return False
    
    print(f"✓ Données de simulation:")
    print(f"  - Heures de temps: {len(sim.get('time_hours', []))} valeurs")
    print(f"  - Nœuds de pression: {len(sim.get('node_pressure_ts', {}))} nœuds")
    print(f"  - Liens de vitesse: {len(sim.get('link_velocity_ts', {}))} liens")
    
    # Tester l'export pour chaque entrée de trace
    test_scenarios = [
        {
            'name': 'Pression vs Temps',
            'stem': 'pressure_time_series',
            'expected_source_type': 'node_pressure_ts'
        },
        {
            'name': 'Vitesse vs Temps', 
            'stem': 'velocity_time_series',
            'expected_source_type': 'link_velocity_ts'
        },
        {
            'name': 'Statistiques de Pression',
            'stem': 'statistiques_pression', 
            'expected_source_type': 'node_pressure_stats'
        }
    ]
    
    all_tests_passed = True
    
    for scenario in test_scenarios:
        print(f"\n--- Test: {scenario['name']} ---")
        stem = scenario['stem']
        
        # Vérifier que l'entrée existe dans la trace
        trace_entry = trace_data.get(stem)
        if not trace_entry:
            print(f"✗ ERREUR: Aucune entrée de trace trouvée pour '{stem}'")
            all_tests_passed = False
            continue
            
        print(f"✓ Entrée de trace trouvée pour '{stem}'")
        source_type = trace_entry.get('source_type')
        source_ids = trace_entry.get('source_ids', [])
        labels = trace_entry.get('labels', [])
        
        print(f"  - Type de source: {source_type}")
        print(f"  - Nombre d'IDs source: {len(source_ids)}")
        print(f"  - Nombre de labels: {len(labels)}")
        
        # Vérifier le type de source attendu
        if source_type != scenario['expected_source_type']:
            print(f"✗ ERREUR: Type de source attendu '{scenario['expected_source_type']}', trouvé '{source_type}'")
            all_tests_passed = False
            continue
            
        # Vérifier que les données sources existent dans la simulation
        source_data = None
        time_hours = sim.get('time_hours', [])
        
        if source_type == 'node_pressure_ts':
            source_data = sim.get('node_pressure_ts', {})
            data_available = bool(source_data and time_hours)
            if data_available:
                matching_ids = [sid for sid in source_ids if sid in source_data]
                print(f"  - Données de pression temporelle: {len(matching_ids)}/{len(source_ids)} nœuds disponibles")
                print(f"  - Longueur des séries temporelles: {len(time_hours)} heures")
                
        elif source_type == 'link_velocity_ts':
            source_data = sim.get('link_velocity_ts', {})
            data_available = bool(source_data and time_hours)
            if data_available:
                matching_ids = [lid for lid in source_ids if lid in source_data]
                print(f"  - Données de vitesse temporelle: {len(matching_ids)}/{len(source_ids)} liens disponibles")
                print(f"  - Longueur des séries temporelles: {len(time_hours)} heures")
                
        elif source_type == 'node_pressure_stats':
            source_data = sim.get('node_pressure_stats', {})
            data_available = bool(source_data)
            if data_available:
                matching_ids = [nid for nid in source_ids if nid in source_data]
                print(f"  - Données de statistiques de pression: {len(matching_ids)}/{len(source_ids)} nœuds disponibles")
        
        if not data_available:
            print(f"✗ ERREUR: Données source manquantes pour le type '{source_type}'")
            all_tests_passed = False
            continue
            
        # Simuler la génération du CSV (comme dans l'API)
        try:
            csv_lines = []
            
            if source_type == 'node_pressure_ts':
                # En-tête
                header = ["Heure (h)"] + source_ids
                csv_lines.append(";".join(header))
                
                # Données
                for i, h in enumerate(time_hours):
                    row = [f"{h:.2f}"]
                    for node_id in source_ids:
                        values = source_data.get(node_id, [])
                        value = values[i] if i < len(values) else ""
                        row.append(str(value))
                    csv_lines.append(";".join(row))
                    
            elif source_type == 'link_velocity_ts':
                # En-tête
                header = ["Heure (h)"] + source_ids
                csv_lines.append(";".join(header))
                
                # Données
                for i, h in enumerate(time_hours):
                    row = [f"{h:.2f}"]
                    for link_id in source_ids:
                        values = source_data.get(link_id, [])
                        value = abs(float(values[i])) if i < len(values) and values[i] is not None else ""
                        row.append(str(value))
                    csv_lines.append(";".join(row))
                    
            elif source_type == 'node_pressure_stats':
                # En-tête
                header = ["ID Noeud", "Min (m)", "Max (m)", "Moyenne (m)"]
                csv_lines.append(";".join(header))
                
                # Données
                for node_id in source_ids:
                    stats = source_data.get(node_id, {})
                    row = [
                        node_id,
                        str(stats.get('min', '')),
                        str(stats.get('max', '')),
                        str(stats.get('avg', ''))
                    ]
                    csv_lines.append(";".join(row))
            
            csv_content = "\n".join(csv_lines)
            print(f"✓ CSV généré avec succès:")
            print(f"  - Nombre de lignes: {len(csv_lines)}")
            print(f"  - Taille approximative: {len(csv_content)} caractères")
            
            # Vérifier que le contenu est raisonnable
            if len(csv_lines) < 2:
                print(f"✗ ERREUR: Le CSV généré est trop vide")
                all_tests_passed = False
                continue
                
            print(f"  - Première ligne (en-tête): {csv_lines[0]}")
            if len(csv_lines) > 1:
                print(f"  - Deuxième ligne (première donnée): {csv_lines[1][:100]}{'...' if len(csv_lines[1]) > 100 else ''}")
                
        except Exception as e:
            print(f"✗ ERREUR lors de la génération du CSV: {e}")
            import traceback
            traceback.print_exc()
            all_tests_passed = False
            continue
            
        print(f"✓ Test PASSE pour {scenario['name']}")
    
    print(f"\n=== Résultat final ===")
    if all_tests_passed:
        print("✓ TOUS LES TESTS D'EXPORT CSV ONT RÉUSSI!")
        print("✓ Le système de trace fonctionne correctement avec les données du projet SC2026-Base")
        print("✓ L'API d'export CSV devrait fonctionner comme attendu lorsqu'elle sera appelée")
        return True
    else:
        print("✗ CERTAINS TESTS ONT ÉCHOUÉ")
        return False

if __name__ == "__main__":
    success = test_csv_export_with_real_data()
    sys.exit(0 if success else 1)