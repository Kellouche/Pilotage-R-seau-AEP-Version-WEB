"""
Fonctions orphelines déplacées depuis core/decision_readiness.py

Raison: readiness_summary_lines était un formateur de texte jamais appelé.
missing_inputs_user_lines (conservée dans le module original) couvre le même besoin
avec un format plus adapté à l'interface web.
Audit: 2026-03-29
"""


def readiness_summary_lines(readiness):
    r = dict(readiness or {})
    lines = [f"Statut decision: {r.get('status', 'indicatif_uniquement')}"]
    missing = list(r.get("missing_inputs", []) or [])
    if missing:
        lines.append("Données minimales manquantes:")
        for key in missing:
            from core.decision_readiness import INPUT_REQUIREMENTS
            meta = INPUT_REQUIREMENTS.get(key, {})
            label = meta.get("label", key)
            definition = meta.get("definition", "Définition non disponible.")
            expected = meta.get("expected_file", "Fichier non défini.")
            lines.append(f"- {label}")
            lines.append(f"  Définition: {definition}")
            lines.append(f"  Fichier attendu: {expected}")
        lines.append("Gabarits disponibles: config/scenario_template.json, config/rules_minimum_decision.json")
    checks = dict(r.get("checks", {}) or {})
    for k in sorted(checks.keys()):
        c = checks[k]
        lines.append(f"- {k}: {'OK' if c.get('ok') else 'NON'} ({c.get('detail', 'N/A')})")
    for note in list(r.get("notes", []) or []):
        lines.append(f"Note: {note}")
    return lines
