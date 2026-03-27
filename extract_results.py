import json
import os

results_path = r"d:\Pilotage-Réseau-AEP-Version-WEB-main\projects\AKID_LOTFI13-Base\results.json"
with open(results_path, 'r', encoding='utf-8') as f:
    data = json.load(f)

summary = data.get("summary", {})
print("=== RESUME DE LA SIMULATION ===")
print("Noeuds:", summary.get("nodes_count"))
print("Conduites:", summary.get("links_count"))
print("\n=== VERDICT HYDRAULIQUE ===")
ana = data.get("analysis", {})
print("Statut:", ana.get("verdict_global"))

di = data.get("decision_intelligence", {})
print("\n=== DECISION DU COORDINATEUR ===")
print(di.get("coordinator_decision", "N/A"))

print("\n=== RECOMMANDATIONS TECHNIQUES ET EXPLOITATION ===")
tech = di.get("technical_actions", [])
if not tech:
    tech = summary.get("technical_actions", [])
ops = di.get("operations_actions", [])
if not ops:
    ops = summary.get("operations_actions", [])

print("Techniques:")
for t in tech[:3]:
    print(" - " + t)

print("Exploitation:")
for o in ops[:3]:
    print(" - " + o)
