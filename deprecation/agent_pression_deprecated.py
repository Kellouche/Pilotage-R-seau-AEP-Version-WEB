"""
Fonctions orphelines déplacées depuis agents/agent_pression.py

Raison: agent_pression est un wrapper de compatibilité obsolète.
evaluer_reseau_pression est revenue dans agents/agent_pression.py le 25/12/2026 : elle sert encore
aux résultats sans série horaire.
Audit: 2026-03-29
"""


def agent_pression(results, node_id: str, seuil: float):
    """Compat: vérifie un nœud unique."""
    pression = results["node"]["pressure"][node_id]
    return pression >= seuil
