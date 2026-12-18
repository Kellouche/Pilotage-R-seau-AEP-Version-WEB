"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-18
Objet : Habillage des cartes de publication : coordonnées complètes en français,
        échelle et flèche du nord seulement si l'unité est métrique, note de pied
        sinon, et coin de l'échelle choisi hors du réseau.
"""

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from core.carte_habillage import (
    habiller_carte,
    formater_coordonnee,
    formater_valeur,
    pas_rond,
    unite_reseau,
)

COORDONNEES = {
    "N1": (717500.0, 3955400.0),
    "N2": (717600.0, 3955400.0),
    "N3": (717600.0, 3955500.0),
}
SEGMENTS = [
    {"link_id": "L1", "from": "N1", "to": "N2", "length_m": 100.0},
    {"link_id": "L2", "from": "N2", "to": "N3", "length_m": 100.0},
]
RESEAU_METRIQUE = {"node_coords": COORDONNEES, "segments": SEGMENTS}
RESEAU_SANS_UNITE = {
    "node_coords": COORDONNEES,
    "segments": [
        {"link_id": "L1", "from": "N1", "to": "N2", "length_m": 10000.0},
        {"link_id": "L2", "from": "N2", "to": "N3", "length_m": 10000.0},
    ],
}


def _axes():
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.set_xlim(717450, 717650)
    ax.set_ylim(3955350, 3955550)
    return fig, ax


def _textes(ax):
    return [texte.get_text() for texte in ax.texts]


def test_coordonnees_completes_en_francais():
    assert formater_coordonnee(3956200.0) == "3\u202f956\u202f200"
    assert formater_coordonnee(-12.6) == "\u221213"
    assert formater_valeur(1234.5, 1) == "1\u202f234,5"
    assert formater_valeur(-12.4, 1) == "\u221212,4"


def test_pas_rond():
    assert pas_rond(180) == 200
    assert pas_rond(320) == 200
    assert pas_rond(0.04) == 0.05


def test_unite_du_reseau():
    assert unite_reseau(RESEAU_METRIQUE) == "m"
    assert unite_reseau(RESEAU_SANS_UNITE) == ""
    assert unite_reseau(None) == ""


def test_carte_metrique_echelle_et_nord():
    fig, ax = _axes()
    resultat = habiller_carte(ax, reseau=RESEAU_METRIQUE)
    assert resultat["unite"] == "m"
    assert resultat["echelle"] is True and resultat["nord"] is True
    textes = _textes(ax)
    assert "N" in textes
    assert any(texte.endswith(" m") for texte in textes)
    # Grille en coordonnées complètes : plus de décalage « 1e6 ».
    formateur = ax.xaxis.get_major_formatter()
    assert formateur(3956200.0) == "3\u202f956\u202f200"
    plt.close(fig)


def test_carte_sans_unite_pas_d_echelle_ni_de_nord_avec_note():
    fig, ax = _axes()
    resultat = habiller_carte(ax, reseau=RESEAU_SANS_UNITE)
    assert resultat["unite"] == ""
    assert resultat["echelle"] is False and resultat["nord"] is False
    textes = _textes(ax)
    assert not any(texte.endswith(" m") for texte in textes)
    assert any("sans unité vérifiée" in texte for texte in textes)
    plt.close(fig)


def test_echelle_dans_le_coin_sans_reseau():
    fig, ax = _axes()
    # Tout le réseau est en bas à gauche : l'échelle doit aller ailleurs.
    ax.set_xlim(717450, 718650)
    ax.set_ylim(3955350, 3956550)
    resultat = habiller_carte(ax, reseau=RESEAU_METRIQUE)
    assert resultat["coin_echelle"] != "bas-gauche"
    plt.close(fig)
