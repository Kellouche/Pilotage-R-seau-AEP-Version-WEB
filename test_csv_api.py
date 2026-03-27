import requests
import json
import sys

def test_export():
    project_id = "SC2026-Base"
    url = f"http://127.0.0.1:5000/export_csv/{project_id}"
    # Le chemin doit correspondre à un fichier existant ou un stem reconnu
    payload = {"file_path": "courbes/pression_vitesse/pressure_time_series.png"}

    try:
        print(f"Testing {url}...")
        response = requests.post(url, json=payload, timeout=10)
        print(f"Status: {response.status_code}")
        if response.status_code == 200:
            print("DONE: CSV export working!")
            print("Content snippet:")
            print(response.text[:300])
        else:
            try:
                print(f"FAILED: {response.json()}")
            except:
                print(f"FAILED: {response.text}")
    except Exception as e:
        print(f"ERROR: Could not connect to app. Is it running? {e}")

if __name__ == "__main__":
    test_export()
