import json
import os
import shutil
from pathlib import Path
import sys

# Ajouter le dossier parent au path pour importer core
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

try:
    from core.high_res_output import generate_high_res_outputs
except ImportError as e:
    print(f"Erreur import: {e}")
    sys.exit(1)

def verify_trace():
    project_id = "SC2026-Base"
    project_path = Path(f"projects/{project_id}")
    results_file = project_path / "results.json"
    output_dir = project_path # Le dossier de base pour la génération
    
    if not results_file.exists():
        print(f"Fichier de résultats non trouvé: {results_file}")
        return

    print(f"Chargement de {results_file}...")
    with open(results_file, "r", encoding="utf-8") as f:
        results = json.load(f)
    
    sim_snapshot = results.get("simulation", {})
    if not sim_snapshot:
        # Fallback pour certains formats de results.json
        sim_snapshot = results
    
    print("Appel de generate_high_res_outputs...")
    # On désactive la génération réelle de graphiques pour aller plus vite si possible, 
    # mais ici on veut tester la logique complète y compris le registre.
    try:
        res = generate_high_res_outputs(
            project_id=project_id,
            sim_snapshot=sim_snapshot,
            base_output_dir=str(project_path)
        )
        print(f"Génération terminée: {res.get('registry_count')} graphiques enregistrés.")
    except Exception as e:
        print(f"Erreur lors de la génération: {e}")
        import traceback
        traceback.print_exc()
        return

    trace_file = project_path / "graphiques_300_dpi" / "graph_trace.json"
    if trace_file.exists():
        print(f"SUCCÈS: Fichier de trace créé -> {trace_file}")
        with open(trace_file, "r", encoding="utf-8") as f:
            trace = json.load(f)
            print(f"Nombre d'entrées dans la trace: {len(trace)}")
            
            # Vérifier les entrées clés
            if "pressure_time_series" in trace:
                print("OK: pressure_time_series trouvé dans la trace.")
                entry = trace["pressure_time_series"]
                print(f" - Source Type: {entry.get('source_type')}")
                print(f" - Source IDs (count): {len(entry.get('source_ids', []))}")
            else:
                print("ATTENTION: pressure_time_series MANQUANT dans la trace.")
    else:
        print(f"ÉCHEC: Fichier de trace NON TROUVÉ -> {trace_file}")

if __name__ == "__main__":
    verify_trace()
