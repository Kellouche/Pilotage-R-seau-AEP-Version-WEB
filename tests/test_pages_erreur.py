"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Pages d'erreur (hydropilot/pages_erreur.py) : en français, code HTTP conservé, JSON pour les
        programmes, et même page pour une adresse inexistante et un projet d'une autre organisation.
"""

import re

import pytest
from flask import Flask, abort

from app import app
from hydropilot.pages_erreur import TEXTES, installer_pages_erreur


def _texte(reponse):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", reponse.get_data(as_text=True)))


def test_404_en_francais_et_identique_pour_un_projet_refuse(connecter):
    client = connecter(app)
    inconnue, refuse = client.get("/adresse-inconnue"), client.get("/simulation/projet-d-une-autre-organisation")
    assert inconnue.status_code == refuse.status_code == 404
    assert 'lang="fr"' in inconnue.get_data(as_text=True)
    assert "Page introuvable" in _texte(inconnue) and "Not Found" not in _texte(inconnue)
    assert inconnue.get_data() == refuse.get_data()
    assert "Ravi de vous revoir" in client.get("/projects").get_data(as_text=True)   # message non consommé


def test_404_en_json_pour_un_programme(connecter):
    reponse = connecter(app).get("/adresse-inconnue", headers={"Accept": "application/json"})
    assert reponse.status_code == 404 and reponse.get_json() == {"success": False, "error": TEXTES[404][1]}


def test_methode_refusee_garde_son_en_tete(connecter):
    reponse = connecter(app).get("/upload")
    assert reponse.status_code == 405 and "POST" in reponse.headers["Allow"]


def test_fichier_statique_absent_sans_page_complete(connecter):
    assert "hp-auth-card" not in connecter(app).get("/static/js/absent.js").get_data(as_text=True)


@pytest.mark.parametrize("code", [500, 503])
def test_page_impossible_a_dessiner_garde_la_phrase(code):
    """Sans gabarit disponible, l'erreur reste lisible et garde son code."""
    minimale = Flask("essai")
    installer_pages_erreur(minimale)
    minimale.add_url_rule("/x", view_func=lambda: abort(code))
    reponse = minimale.test_client().get("/x")
    assert reponse.status_code == code and TEXTES[code][0] in reponse.get_data(as_text=True)
