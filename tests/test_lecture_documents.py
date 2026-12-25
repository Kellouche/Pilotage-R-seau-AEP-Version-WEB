"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Lecture d'un document joint (core/lecture_documents.py) et bornes de débit (core/bornes_metier.py) : seuils relevés
        et convertis, page citée, seuils appliqués seulement si l'utilisateur ne les a pas modifiés.
"""

import json

from core.bornes_metier import enregistrer_bornes, lire_bornes
from core.lecture_documents import (
    analyser_document,
    appliquer_seuils_du_document,
    dernieres_indications,
    nom_de_fichier_sur,
    texte_du_document,
)

TEXTE = "Relevé du 2026-10-05 08:00 : pression minimale 2,5 bar, débit 120 m3/h. Vitesse max 1,8 m/s."


def test_releves_avec_page_et_unites():
    lu = analyser_document(TEXTE, pages=[{"page": 3, "text": TEXTE}])
    assert lu["recommended_thresholds"] == {"velocity_max": 1.8, "pressure_min": 25.0}   # bar convertis en mètres d'eau
    assert [(x["value"], x["unit"], x["page"]) for x in lu["pressure_evidence"]] == [(2.5, "bar", 3)]
    assert [(x["value"], x["unit"]) for x in lu["flow_evidence"]] == [(120.0, "m3/h")]
    assert lu["datetime_detected"] == ["2026-10-05 08:00"]
    vide = analyser_document("")
    assert vide["recommended_thresholds"] == {} and vide["data_quality"]["decision_support"] == "indicatif"


def test_vitesse_maximale_jamais_prise_pour_une_minimale():
    seuils = lambda texte: analyser_document(texte)["recommended_thresholds"]   # noqa: E731
    assert seuils("Vitesse max 1,8 m/s") == {"velocity_max": 1.8}
    assert seuils("Vitesse minimale 0,3 m/s") == {"velocity_min": 0.3}
    assert seuils("Vitesse mesurée dans la conduite : 1,2 m/s") == {}


def test_seuils_du_document_sans_ecraser_ceux_de_l_utilisateur(tmp_path):
    assert dernieres_indications(tmp_path) == {}
    dossier = tmp_path / "inputs" / "extracted"
    dossier.mkdir(parents=True)
    (dossier / "document_insights_latest.json").write_text(
        json.dumps({"insights": {"recommended_thresholds": {"pressure_min": 25.0, "velocity_max": 1.8}}}), encoding="utf-8")
    assert appliquer_seuils_du_document({}, tmp_path, {"seuil": 20.0}) == ({"seuil": 20.0}, {})   # non demandé
    reglages, changes = appliquer_seuils_du_document({"useDocumentThresholds": True, "pressureMin": 30}, tmp_path, {"seuil": 30.0})
    assert reglages == {"seuil": 30.0, "seuil_vitesse_max": 1.8} and changes == {"seuil_vitesse_max": 1.8}


def test_texte_et_nom_de_fichier(tmp_path):
    fichier = tmp_path / "releve.csv"
    fichier.write_text("nœud;pression\nJ1;25", encoding="utf-8-sig")
    assert texte_du_document(fichier, ".CSV") == "nœud;pression\nJ1;25"
    assert nom_de_fichier_sur("../../relevé 1.pdf") == ".._.._relev_1.pdf" and nom_de_fichier_sur("") == "document"


def test_bornes_de_debit(tmp_path):
    assert lire_bornes(tmp_path)["inlet_flow_bounds"]["global"] == {"min_m3_h": 0.0, "max_m3_h": 1e6}
    enregistrer_bornes(tmp_path, {"inlet_flow_bounds": {"global": {"min_m3_h": 5, "max_m3_h": 90}}})
    assert lire_bornes(tmp_path)["inlet_flow_bounds"]["global"] == {"min_m3_h": 5, "max_m3_h": 90}
