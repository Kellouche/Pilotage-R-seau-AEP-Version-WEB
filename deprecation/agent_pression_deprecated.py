"""
Fonctions orphelines déplacées depuis agents/agent_pression.py

Raison: agent_pression est un wrapper de compatibilité obsolète.
evaluer_reseau_pression analyse un seul pas de temps, remplacée par
evaluer_reseau_pression_temporelle (analyse temporelle complète).
Audit: 2026-03-29
"""


def agent_pression(results, node_id: str, seuil: float):
    """Compat: vérifie un nœud unique."""
    pression = results["node"]["pressure"][node_id]
    return pression >= seuil


def evaluer_reseau_pression(results, junction_ids, seuil_min: float, seuil_max: float):
    """Évalue la qualité hydraulique du réseau sur les jonctions (un seul pas de temps)."""
    pressures = results["node"]["pressure"]
    items = [(node, pressures[node]) for node in junction_ids if node in pressures]
    if not items:
        raise ValueError("Aucune pression de jonction disponible.")

    min_node, min_p = min(items, key=lambda x: x[1])
    max_node, max_p = max(items, key=lambda x: x[1])
    under = [(node, p) for node, p in items if p < seuil_min]
    over = [(node, p) for node, p in items if p > seuil_max]

    severity = len(under) + len(over)
    if under and over:
        verdict = "CRITIQUE"
    elif severity > 0:
        verdict = "ALERTE"
    else:
        verdict = "OK"

    return {
        "verdict": verdict,
        "severity": severity,
        "min_node": min_node,
        "min_p": min_p,
        "max_node": max_node,
        "max_p": max_p,
        "under": under,
        "over": over,
    }
