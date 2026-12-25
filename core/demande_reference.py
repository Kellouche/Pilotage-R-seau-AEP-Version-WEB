"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Demande de référence d'un projet, heure par heure, telle que le calcul la prend sans profil choisi (ADR 0031) :
        courbes du fichier EPANET ou profil mesuré, gros consommateurs mesurés à part puisqu'aucun multiplicateur ne les
        change. Sert à montrer dans l'atelier ce que chaque profil de demande change. Lecture seule, sans calcul EPANET.
"""

from pathlib import Path

from core.donnees_terrain import lire, types_elements
from core.modele_inp import demande_du_modele, inp_avec_consommateurs, inp_avec_pattern_horaire


def demande_de_reference(projet, inp) -> dict:
    """{nom, base_m3h, courbe, fixe_m3h, motifs, calage} : demande(h) = base × courbe(h) × multiplicateur + fixe(h)."""
    donnees = lire(projet, types_elements(inp))
    fixes = {c['noeud'] for c in donnees['consommateurs']}
    variable, fixe, mesure = demande_du_modele(inp, sauf=fixes), [0.0] * 24, donnees['profil']
    if fixes:   # même modèle que le calcul : le profil mesuré puis les gros consommateurs
        temporaires, chemin = [], inp
        try:
            if mesure:
                chemin = inp_avec_pattern_horaire(chemin, mesure)
                temporaires.append(chemin)
            chemin = inp_avec_consommateurs(chemin, donnees['consommateurs'])
            temporaires.append(chemin)
            gros = demande_du_modele(chemin, seulement=fixes)
            fixe = [gros['base_m3h'] * v for v in gros['valeurs']]
        finally:
            for temporaire in temporaires:
                Path(temporaire).unlink(missing_ok=True)
    return {
        'nom': 'Mesuré (données terrain)' if mesure else 'Celui du modèle',
        'base_m3h': variable['base_m3h'],
        'courbe': list(mesure or variable['valeurs']),
        'fixe_m3h': fixe,
        'motifs': 1 if mesure else len(variable['motifs']),
        'calage': bool(donnees['caler']),
    }
