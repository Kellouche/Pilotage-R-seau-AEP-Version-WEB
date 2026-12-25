"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-18
Objet : Affichage des pressions négatives et casse des scénarios : deux niveaux
        (dépression et demande non satisfaite) avec leurs notes respectives,
        titre de courbe « source wNode_7 seule », encadré de note hors des courbes,
        valeur exacte de la pression conservée dans les séries tracées.
"""

from pathlib import Path

import matplotlib

matplotlib.use('Agg')

import core.pressure_loss_profiles as plp
from core.plot_layout import (
    NOTE_DEMANDE_NON_SATISFAITE,
    NOTE_DEPRESSION,
    formater_scenario,
    libelle_pression_negative,
    notes_pression_negatives,
)
from core.pression_vapeur import SEUIL_DEFAUT_M, seuil_courant


def test_formater_scenario_casse_de_phrase_et_source_seule():
    assert formater_scenario("NORMAL") == "celui du modèle"
    assert formater_scenario("normal") == "celui du modèle"
    assert formater_scenario("source_only:wNode_7") == "source wNode_7 seule"
    assert formater_scenario("ENSEMBLE") == "ensemble"
    assert formater_scenario("FUTUR_10ANS") == "futur 10 ans"
    assert formater_scenario("") == ""


def test_notes_pression_negative_exactes_et_seuil():
    assert seuil_courant() == SEUIL_DEFAUT_M == -10.0
    assert NOTE_DEPRESSION == (
        "Dépression : la demande n'est pas servie en ce nœud ; "
        "risque d'intrusion par les joints et les fuites."
    )
    assert NOTE_DEMANDE_NON_SATISFAITE == (
        "Pression impossible en réalité (sous la pression de vapeur de l'eau) : "
        "le calcul impose la demande, alors que le réseau ne peut pas la fournir dans ce scénario."
    )


def test_libelle_pression_negative_deux_niveaux():
    assert libelle_pression_negative(-4.2) == "dépression \u22124,2 m"
    assert libelle_pression_negative(-10.0) == "dépression \u221210,0 m"
    assert libelle_pression_negative(-10.1) == "demande non satisfaite"
    assert libelle_pression_negative(0.0) == ""
    assert libelle_pression_negative(14.0) == ""


def test_notes_pression_negative_selon_les_niveaux_presents():
    # Dépression seule
    assert notes_pression_negatives([14.0, -4.2]) == [NOTE_DEPRESSION]
    # Sous −10 m seul
    assert notes_pression_negatives([-48.373, -2162.148]) == [NOTE_DEMANDE_NON_SATISFAITE]
    # Mixte : les deux notes, dépression puis demande non satisfaite
    assert notes_pression_negatives([-4.2, -48.373]) == [
        NOTE_DEPRESSION, NOTE_DEMANDE_NON_SATISFAITE,
    ]
    # Sans pression négative : aucune note
    assert notes_pression_negatives([14.0, 22.5]) == []


def _rendre_courbe(monkeypatch, tmp_path, pressions, nom="profil.png"):
    donnees = {
        "scenario": "source_only:wNode_7",
        "sources": {
            "wNode_7": [{
                "cible": "BD1678",
                "max_chute": 2131.6,
                "longueur_km": 1.897,
                "rows": [
                    {"noeud": "wNode_8", "segment": "wLink_5", "distance_km": 0.042,
                     "pression_m": pressions[0], "chute_pression_m": 0.0},
                    {"noeud": "BD1678", "segment": "wLink_9", "distance_km": 1.897,
                     "pression_m": pressions[1], "chute_pression_m": 2131.6},
                ],
            }],
        },
        "profile_count": 1,
    }
    capture = {}

    def sauvegarder_sans_ecrire(fig, chemin, dpi=300, **kwargs):
        capture["axes_textes"] = [
            (ax.get_position().width, t.get_text(), t.get_position())
            for ax in fig.axes for t in ax.texts
        ]
        import matplotlib.pyplot as plt
        plt.close(fig)
        Path(chemin).write_text("", encoding="utf-8")
        return Path(chemin)

    monkeypatch.setattr(plp, "sauvegarder_figure", sauvegarder_sans_ecrire)
    plp.plot_pressure_loss_profiles(
        donnees, source_id="wNode_7", output_path=tmp_path / nom,
        show_pressure=True, show_segments=True,
    )
    textes = [texte for _, texte, _ in capture["axes_textes"]]
    positions = [(texte, pos) for _, texte, pos in capture["axes_textes"]]
    return textes, positions


def _assert_hors_courbes(positions, note):
    texte, (x, y) = next((t, pos) for t, pos in positions if note in t)
    # L'encadré est placé dans la zone vide (entre courbes de chute et de pression),
    # et non plus dans le coin bas-gauche sur les courbes.
    assert 0.1 <= x <= 0.8 and 0.2 <= y <= 0.8


def test_courbe_depression_seule(monkeypatch, tmp_path):
    textes, positions = _rendre_courbe(monkeypatch, tmp_path, [20.0, -4.2], "depression.png")
    assert any("source wNode_7 seule" in texte for texte in textes)
    assert any(NOTE_DEPRESSION in texte for texte in textes)
    assert not any(NOTE_DEMANDE_NON_SATISFAITE in texte for texte in textes)
    _assert_hors_courbes(positions, NOTE_DEPRESSION)


def test_courbe_sous_seuil_seul(monkeypatch, tmp_path):
    textes, positions = _rendre_courbe(monkeypatch, tmp_path, [-48.373, -2162.148], "sous_seuil.png")
    assert any("source wNode_7 seule" in texte for texte in textes)
    assert not any("source_only:" in texte for texte in textes)
    assert any(NOTE_DEMANDE_NON_SATISFAITE in texte for texte in textes)
    assert not any(NOTE_DEPRESSION in texte for texte in textes)
    _assert_hors_courbes(positions, NOTE_DEMANDE_NON_SATISFAITE)


def test_courbe_mixte_deux_notes(monkeypatch, tmp_path):
    textes, positions = _rendre_courbe(monkeypatch, tmp_path, [-4.2, -2162.148], "mixte.png")
    assert sum(1 for texte in textes if NOTE_DEPRESSION in texte) == 1
    assert sum(1 for texte in textes if NOTE_DEMANDE_NON_SATISFAITE in texte) == 1
    assert any(
        NOTE_DEPRESSION in texte and NOTE_DEMANDE_NON_SATISFAITE in texte
        for texte in textes
    )
    _assert_hors_courbes(positions, NOTE_DEPRESSION)


def test_courbe_sans_pression_negative_sans_note(monkeypatch, tmp_path):
    textes, _ = _rendre_courbe(monkeypatch, tmp_path, [25.0, 15.0], "aucune.png")
    assert any("source wNode_7 seule" in texte for texte in textes)
    assert not any(NOTE_DEPRESSION in texte for texte in textes)
    assert not any(NOTE_DEMANDE_NON_SATISFAITE in texte for texte in textes)
