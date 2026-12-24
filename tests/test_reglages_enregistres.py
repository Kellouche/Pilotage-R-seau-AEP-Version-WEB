"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Réglages enregistrés de l'atelier : aucun paramètre du calcul perdu entre l'enregistrement et le chargement
        (static/js/hp-reglages.js et web_core/web_routes_projects.py).
"""

import re
import shutil
import uuid
from pathlib import Path

from app import app
from web_core.web_routes_projects import CLES_REGLAGES

RACINE = Path(__file__).resolve().parents[1]


def champs():
    """[(clé enregistrée, identifiant du champ, nature)] lus dans la table du script."""
    source = (RACINE / 'static/js/hp-reglages.js').read_text(encoding='utf-8')
    table = source[source.index('var CHAMPS = ['):source.index('];')]
    return re.findall(r"\['(\w+)', '(\w+)', '(\w+)'\]", table)


def test_le_serveur_accepte_chaque_reglage_de_l_atelier():
    assert len(champs()) == 25
    assert [cle for cle, _, _ in champs() if cle not in CLES_REGLAGES] == []


def test_chaque_parametre_du_calcul_est_enregistrable():
    """Tout champ lu pour lancer un calcul figure dans la table, sauf la modification de débit (roadmap)."""
    source = (RACINE / 'templates/simulation_v2/_scripts.html').read_text(encoding='utf-8')
    debut = source.index('function getSimulationConfig()')
    lus = set(re.findall(r"getElementById\('(\w+)'\)", source[debut:source.index('};', debut)]))
    assert lus and lus - {identifiant for _, identifiant, _ in champs()} == set()


def test_aller_retour_sans_perte(connecter):
    projet, nom = f'_test_reglages_{uuid.uuid4().hex[:8]}', 'Pointe été'
    dossier = Path('projects') / projet
    (dossier / 'data').mkdir(parents=True)
    try:
        client = connecter(app)
        verifier_aller_retour(client, projet, nom)
    finally:
        shutil.rmtree(dossier)


def verifier_aller_retour(client, projet, nom):
    envoyes = {cle: {'case': True, 'nombre': 0, 'facultatif': '', 'liste': '0.25'}[nature] for cle, _, nature in champs()}
    reponse = client.post(f'/save_scenario/{projet}', json={'name': nom, 'inconnu': 1, **envoyes})
    assert reponse.get_json()['success'] is True
    recu = next(x for x in client.get(f'/list_scenarios/{projet}').get_json() if x['name'] == nom)
    assert recu['config'] == envoyes      # le zéro et la valeur vide sont conservés, la clé inconnue écartée
