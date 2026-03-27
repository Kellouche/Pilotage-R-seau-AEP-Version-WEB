import json
import os

results_path = r"d:\Pilotage-Réseau-AEP-Version-WEB-main\projects\AKID_LOTFI13-Base\results.json"
with open(results_path, 'r', encoding='utf-8') as f:
    data = json.load(f)

if isinstance(data, dict):
    print("Keys found in root dictionary:")
    for k in data.keys():
        print("-", k)
    if "final_results" in data:
        print("\nKeys in final_results:")
        for k in data["final_results"].keys():
            print("-", k)
elif isinstance(data, list):
    print("Data is a list of length:", len(data))
    if len(data) > 0 and isinstance(data[0], dict):
        print("Keys in first item:")
        for k in data[0].keys():
            print("-", k)
else:
    print("type:", type(data))
