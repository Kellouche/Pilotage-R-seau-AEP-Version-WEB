"""
Fonctions orphelines déplacées depuis core/epanet_interface.py

Raison: Accesseurs simples (wrapper de dict) — tout le code accède
directement au dict results["node"]["pressure"] / results["link"]["flowrate"].
Audit: 2026-03-29
"""


def lire_pression(results, node_id: str):
    """Lit la pression au nœud spécifié."""
    return results["node"]["pressure"][node_id]


def lire_debit(results, link_id: str):
    """Lit le débit sur la liaison spécifiée."""
    return results["link"]["flowrate"][link_id]
