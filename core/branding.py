"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-18
Objet : Identité du programme et signature en pied des figures produites par le calcul.
        La signature est posée dans la bande de pied réservée (ou l'axe de pied dédié)
        par core/plot_layout.py ; elle n'est jamais superposée à la zone de dessin.
"""

AUTHOR_NAME = "Dr Kellouche Abdelhakim"
PROGRAM_NAME = "HydroPilot Multi-Agents AEP"
SIGNATURE_FIGURE = f"{PROGRAM_NAME} | {AUTHOR_NAME}"


def signature_figure() -> str:
    """Texte unique de la signature en pied des figures."""
    return SIGNATURE_FIGURE


def add_branding_header(fig, ax=None, fontsize=9, color="#6b7280", y_offset=0.0):
    """Compatibilité : ajoute la signature dans le pied de la figure.

    « ax » n'est pris en compte que s'il s'agit d'un axe de pied dédié (créé par
    core.plot_layout.create_flexible_figure). Un axe de dessin est ignoré afin de ne
    jamais superposer la signature au plan ou au graphique.
    """
    from core.plot_layout import ajouter_signature_pied

    return ajouter_signature_pied(fig, ax, taille=fontsize, couleur=color, decalage=y_offset)
