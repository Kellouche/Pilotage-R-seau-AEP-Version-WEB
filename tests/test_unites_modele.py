"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-18
Objet : Lecture de l'unité du modèle dans [OPTIONS] (EPANET) : unité telle qu'écrite et
        indicateur d'unités américaines, sans conversion.
"""

from core.inp_parser import unites_modele


def test_unites_lues_dans_options(tmp_path):
    inp = tmp_path / "x.inp"
    inp.write_text("[TITLE]\n Units faux\n[OPTIONS]\n Units GPM\n", encoding="utf-8")
    assert unites_modele(inp) == ("GPM", True)


def test_unites_metriques(tmp_path):
    inp = tmp_path / "x.inp"
    inp.write_text("[OPTIONS]\n UNITS CMH\n", encoding="utf-8")
    assert unites_modele(inp) == ("CMH", False)


def test_fichier_absent(tmp_path):
    assert unites_modele(tmp_path / "absent.inp") == ("", False)
