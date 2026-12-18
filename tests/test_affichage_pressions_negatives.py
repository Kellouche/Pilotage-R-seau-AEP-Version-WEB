"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-18
Objet : Affichage des pressions négatives et casse des scénarios : note de pied unique,
        titre de courbe « source wNode_7 seule », encadré de note hors des courbes,
        valeur exacte de la pression conservée dans les séries tracées.
"""

from pathlib import Path

import matplotlib
matplotlib.use('Agg')

import core.pressure_loss_profiles as plp
from core.plot_layout import NOTE_PRESSION_NEGATIVE, formater_scenario


def test_formater_scenario_casse_de_phrase_et_source_seule():
    assert formater_scenario("NORMAL") == "normal"
    assert formater_scenario("normal") == "normal"
    assert formater_scenario("source_only:wNode_7") == "source wNode_7 seule"
    assert formater_scenario("ENSEMBLE") == "ensemble"
    assert formater_scenario("FUTUR_10ANS") == "futur 10 ans"
    assert formater_scenario("") == ""


def test_note_pression_negative_exacte():
    assert NOTE_PRESSION_NEGATIVE == (
        "Valeur calculée non physique (calcul en demande imposée) : "
        "le réseau ne peut pas fournir la demande dans ce scénario"
    )


def test_courbe_pression_negative_titre_note_et_placee_hors_courbes(monkeypatch, tmp_path):
    donnees = {
        "scenario": "source_only:wNode_7",
        "sources": {
            "wNode_7": [{
                "cible": "BD1678",
                "max_chute": 2131.6,
                "longueur_km": 1.897,
                "rows": [
                    {"noeud": "wNode_8", "segment": "wLink_5", "distance_km": 0.042,
                     "pression_m": -48.373, "chute_pression_m": 0.0},
                    {"noeud": "BD1678", "segment": "wLink_9", "distance_km": 1.897,
                     "pression_m": -2162.148, "chute_pression_m": 2131.6},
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
        donnees, source_id="wNode_7", output_path=tmp_path / "profil.png",
        show_pressure=True, show_segments=True,
    )

    textes = [texte for _, texte, _ in capture["axes_textes"]]
    assert any("source wNode_7 seule" in texte for texte in textes)
    assert not any("source_only:" in texte for texte in textes)
    assert textes.count(NOTE_PRESSION_NEGATIVE) == 1
    # L'encadré est placé dans la zone vide (entre courbes de chute et de pression),
    # et non plus dans le coin bas-gauche sur les courbes.
    _, _, (x, y) = next(t for t in capture["axes_textes"] if t[1] == NOTE_PRESSION_NEGATIVE)
    assert 0.1 <= x <= 0.8 and 0.2 <= y <= 0.8
