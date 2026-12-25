"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Données brutes de data_csv/ : un identifiant du modèle ne devient jamais une formule du tableur, et les nombres,
        même négatifs, restent des nombres.
"""

import csv

import pytest

from core.csv_curve_exporter import _cellule, _write_csv_with_meta


@pytest.mark.parametrize("piege", ["=1+1", "=HYPERLINK(\"http://x.test\";\"n\")", "+A1", "-A1", "@SUM(A1)", "\t=1"])
def test_formule_neutralisee(piege):
    assert _cellule(piege) == "'" + piege


@pytest.mark.parametrize("valeur", ["-3.250", "+2", "", "BD2175", 12.5, -4, None])
def test_valeur_ordinaire_inchangee(valeur):
    assert _cellule(valeur) == valeur


def test_fichier_ecrit(tmp_path):
    chemin = _write_csv_with_meta(tmp_path / "essai.csv", "Essai", "base", ["Temps_h", "=N1"], [["0.000", "-3.250"], ["=N2", "1.000"]])
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        lignes = list(csv.reader(f, delimiter=";"))
    assert lignes[-3:] == [["Temps_h", "'=N1"], ["0.000", "-3.250"], ["'=N2", "1.000"]]
