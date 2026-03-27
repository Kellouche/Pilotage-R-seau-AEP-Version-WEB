import json
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

# Ajouter le dossier parent au path pour importer app
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# On mock flask avant l'import si nécessaire, mais ici on va juste mocker ce que la fonction utilise.
import flask
from app import app, export_csv_data

def test_csv_export():
    project_id = "SC2026-Base"
    stem = "pressure_time_series"
    file_path = f"graphiques_300_dpi/{stem}.png"
    
    print(f"Testing CSV export for project {project_id}, file {file_path}...")
    
    # Créer un contexte de requête Flask fantôme
    with app.test_request_context(
        path=f'/export_csv/{project_id}',
        method='POST',
        json={'file_path': file_path}
    ):
        try:
            response = export_csv_data(project_id)
            
            # Vérifier si c'est une réponse de succès (Response object) ou d'erreur (tuple jsonify)
            if isinstance(response, flask.Response):
                print(f"SUCCÈS: Réponse HTTP {response.status_code}")
                content = response.get_data(as_text=True)
                print(f"Taille du CSV: {len(content)} caractères")
                
                # Vérification du contenu
                lines = content.strip().split("\n")
                if len(lines) > 1:
                    header = lines[0]
                    print(f"Header: {header}")
                    if "Heure (h)" in header:
                        print("OK: Header contient 'Heure (h)'")
                    else:
                        print("ÉCHEC: Header incorrect")
                    
                    print(f"Première ligne de données: {lines[1]}")
                else:
                    print("ÉCHEC: Pas assez de lignes dans le CSV")
            else:
                # C'est probablement un tuple (jsonify_response, status_code)
                resp_json, status = response
                print(f"ÉCHEC: Reçu erreur {status}")
                print(f"Détails: {resp_json}")
                
        except Exception as e:
            print(f"EXCEPTION: {e}")
            import traceback
            traceback.print_exc()

if __name__ == "__main__":
    test_csv_export()
