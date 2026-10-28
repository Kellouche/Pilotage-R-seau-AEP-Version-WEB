import json
from collections import defaultdict
from pathlib import Path

def main():
    report_path = Path("reports/audit_all_endpoints_results.json")
    if not report_path.exists():
        print("Report file not found")
        return

    with open(report_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    sections = defaultdict(list)
    for r in data["results"]:
        sections[r["section"]].append(r)

    out = []
    out.append("# Verdict du Banc de Test Réel des 104 Endpoints HydroPilot SaaS\n")
    out.append(f"**Date du test :** `{data['timestamp']}`  ")
    out.append(f"**Total audité :** `{data['summary']['total']}`  ")
    out.append(f"**Succès (PASS) :** `{data['summary']['pass']}` ({round(data['summary']['pass']/data['summary']['total']*100, 1)}%)  ")
    out.append(f"**Avertissements (WARN) :** `{data['summary']['warn']}`  ")
    out.append(f"**Échecs (FAIL) :** `{data['summary']['fail']}`  ")
    out.append(f"**Latence moyenne :** `{data['summary']['avg_latency_ms']} ms`  ")
    out.append(f"**Latence P95 :** `{data['summary']['p95_latency_ms']} ms`\n")

    for sec_name, items in sections.items():
        out.append(f"\n### {sec_name} ({len(items)} routes)\n")
        out.append("| Méthode | URL Endpoint / Rule | Acteur de Test | Code Obtenu | Latence | Verdict | Notes & Rôle |")
        out.append("|:---:|---|:---:|:---:|:---:|:---:|---|")
        for x in items:
            badge = "✅ PASS" if x["verdict"] == "PASS" else ("⚠️ WARN" if x["verdict"] == "WARN" else "❌ FAIL")
            out.append(f"| `{x['method']}` | `{x['rule']}` | `{x['actor']}` | `{x['status_code']}` | {x['elapsed_ms']} ms | {badge} | {x['notes']} |")

    dest = Path("reports/audit_verdict_table.md")
    dest.write_text("\n".join(out), encoding="utf-8")
    print(f"Rapport Markdown généré avec succès dans : {dest}")

if __name__ == "__main__":
    main()
