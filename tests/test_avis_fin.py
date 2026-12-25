"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Email à la fin du calcul : demande, retrait, envoi unique au seul demandeur, issues, cloisonnement, écran d'attente.
"""

import json
import socket
import threading
from pathlib import Path

import pytest

from core import avis_fin
from core.auth import create_user_with_org
from core.database import get_db_session, init_db
from core.etat_calcul import ecrire_etat, lire_etat
from core.models import Project, User
from core.processus_epanet import CalculAnnule
from core.tasks import simulation_tasks, workflow_tasks
from hydropilot import create_app

INGENIEUR, VOISIN, MOT_DE_PASSE = 'ingenieur@regie-eaux.test', 'voisin@regie-eaux.test', 'Essai-2026-solide!'
ADRESSE = '/simulation/reseau-a/avis-fin'


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv('DATABASE_URL', f"sqlite:///{tmp_path / 'avis.db'}")
    monkeypatch.setenv('FLASK_ENV', 'testing')
    monkeypatch.setenv('ADRESSE_SITE', 'https://eau.exemple.test')
    monkeypatch.setenv('MAIL_SERVER', 'smtp.exemple.test')
    monkeypatch.setenv('MAIL_USERNAME', 'site')
    application = create_app('testing')
    application.config['WTF_CSRF_ENABLED'] = False
    init_db()
    with get_db_session() as session:
        utilisateur, org, _ = create_user_with_org(session=session, email=INGENIEUR, password=MOT_DE_PASSE, full_name='Ingénieur', org_name='Régie A')
        voisin, _, _ = create_user_with_org(session=session, email=VOISIN, password=MOT_DE_PASSE, full_name='Voisin', org_name='Régie B')
        utilisateur.email_verified = voisin.email_verified = True
        session.add(Project(org_id=org.id, slug='reseau-a', name='Réseau\n<A>', created_by_id=utilisateur.id))
        session.commit()
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'projects' / 'reseau-a').mkdir(parents=True)
    return application


@pytest.fixture
def dossier(app):
    chemin = Path('projects/reseau-a')
    ecrire_etat(chemin, {'job_id': 'j1', 'status': 'running', 'progress': 5, 'message': 'Calcul'})
    return chemin


@pytest.fixture
def envois(monkeypatch):
    recus = []
    monkeypatch.setattr(avis_fin, '_envoyer_email', lambda *a: recus.append(a) or (True, 'sent'))
    return recus


def _client(app, adresse=INGENIEUR):
    client = app.test_client()
    assert client.post('/login', data={'email': adresse, 'password': MOT_DE_PASSE}).status_code == 302
    return client


def _id(adresse):
    with get_db_session() as session:
        return session.query(User).filter_by(email=adresse).one().id


def _finir(issue, job_id='j1'):
    avant = set(threading.enumerate())
    avis_fin.avertir_fin('reseau-a', job_id, issue)
    for fil in set(threading.enumerate()) - avant:
        fil.join(20)


def test_demande_envoi_unique(app, dossier, envois):
    client = _client(app)
    lu = client.get(ADRESSE).get_json()
    assert (lu['en_cours'], lu['possible'], lu['demande'], lu['adresse']) == (True, True, False, INGENIEUR)
    assert client.post(ADRESSE, json={'voulu': True}).get_json()['demande'] is True
    assert client.get(ADRESSE).get_json()['demande'] is True   # page rechargée : la demande est gardée
    _finir('termine')
    _finir('termine')
    assert len(envois) == 1
    destinataire, objet, texte, page, _, lien = envois[0]
    assert destinataire == INGENIEUR and objet == 'HydroPilot — Calcul terminé : Réseau <A>'
    assert lien == 'https://eau.exemple.test/simulation/reseau-a/resultats' and lien in texte and lien in page
    assert '<A>' not in page and '&lt;A&gt;' in page
    assert [f.name for f in dossier.iterdir()] == ['simulation_status.json']


def test_retrait_et_arret_par_l_utilisateur(app, dossier, envois):
    client = _client(app)
    client.post(ADRESSE, json={'voulu': True})
    assert client.post(ADRESSE, json={'voulu': False}).get_json()['demande'] is False
    _finir('termine')
    client.post(ADRESSE, json={'voulu': True})
    _finir(None)
    assert envois == [] and not (dossier / avis_fin.FICHIER_AVIS).exists()


def test_echec_renvoie_vers_l_atelier(app, dossier, envois):
    _client(app).post(ADRESSE, json={'voulu': True})
    _finir('echec')
    assert 'Calcul non abouti' in envois[0][1] and envois[0][5].endswith('/simulation/reseau-a')


def test_comparaison_renvoie_vers_le_classement(app, dossier, envois, monkeypatch):
    for nom in ('publier_resultats', 'publier_annexes'):
        monkeypatch.setattr(workflow_tasks, nom, lambda *_: None)
    monkeypatch.setattr(workflow_tasks, 'executer_suivi', lambda *_, **__: {})
    appels = []
    monkeypatch.setattr(workflow_tasks, 'avertir_fin', lambda *a: appels.append(a))
    workflow_tasks.executer_calcul('j1', 'comparaison', 'reseau-a', {}, lambda _: {'status': 'awaiting_confirmation', 'message': 'Fini'})
    assert appels == [('reseau-a', 'j1', 'comparaison')]
    avis_fin.demander(dossier, _id(INGENIEUR), True)
    _finir('comparaison')
    assert 'Comparaison terminée' in envois[0][1] and envois[0][5].endswith('/simulation/reseau-a')


def test_demande_d_un_autre_calcul_ignoree(app, dossier, envois):
    avis_fin.demander(dossier, _id(INGENIEUR), True)
    _finir('termine', 'j0')   # l'ancien calcul s'achève après le lancement du nouveau
    assert envois == [] and avis_fin.est_demande(dossier, _id(INGENIEUR))
    ecrire_etat(dossier, {'job_id': 'j2', 'status': 'running'})
    assert not avis_fin.est_demande(dossier, _id(INGENIEUR))


def test_compte_ferme_ou_hors_organisation_non_prevenu(app, dossier, envois):
    avis_fin.demander(dossier, _id(VOISIN), True)
    avis_fin.demander(dossier, _id(INGENIEUR), True)
    with get_db_session() as session:
        session.query(User).filter_by(email=INGENIEUR).one().is_active = False
        session.commit()
    _finir('termine')
    assert envois == []


def test_projet_seulement_sur_disque(app, dossier, envois, monkeypatch):
    with get_db_session() as session:
        session.delete(session.query(Project).one())
        session.commit()
        org = session.query(User).filter_by(email=INGENIEUR).one().memberships[0].organization.slug
    monkeypatch.setenv('ORG_PROJETS_LOCAUX', org)
    for adresse in (INGENIEUR, VOISIN):
        avis_fin.demander(dossier, _id(adresse), True)
    _finir('termine')
    assert [(e[0], e[1]) for e in envois] == [(INGENIEUR, 'HydroPilot — Calcul terminé : reseau-a')]


def test_refus(app, dossier, envois, monkeypatch):
    assert _client(app, VOISIN).post(ADRESSE, json={'voulu': True}).status_code == 404
    assert _client(app, VOISIN).get(ADRESSE).status_code == 404
    client = _client(app)
    assert client.post(ADRESSE, json={'voulu': 'oui'}).status_code == 400
    ecrire_etat(dossier, {'job_id': 'j1', 'status': 'completed'})
    assert client.post(ADRESSE, json={'voulu': True}).status_code == 409
    ecrire_etat(dossier, {'job_id': 'j1', 'status': 'running'})
    monkeypatch.delenv('MAIL_SERVER')
    monkeypatch.delenv('SMTP_HOST', raising=False)
    assert client.get(ADRESSE).get_json()['possible'] is False
    assert client.post(ADRESSE, json={'voulu': True}).status_code == 409
    assert not (dossier / avis_fin.FICHIER_AVIS).exists()


def test_panne_d_envoi_sans_effet_sur_le_calcul(app, dossier, monkeypatch):
    def panne(*_):
        raise OSError('serveur injoignable')
    monkeypatch.setattr(avis_fin, '_envoyer_email', panne)
    avis_fin.demander(dossier, _id(INGENIEUR), True)
    _finir('termine')
    monkeypatch.setattr(avis_fin, '_demandes', panne)
    _finir('termine')


def test_calcul_coupe_par_l_arret_du_serveur(app, dossier, monkeypatch):
    appels = []
    monkeypatch.setattr(avis_fin, 'avertir_fin', lambda *a: appels.append(a))
    avis_fin.demander(dossier, _id(INGENIEUR), True)
    avis_fin.avertir_interrompus()   # mené par ce processus, bien vivant
    assert appels == []
    etat = lire_etat(dossier) | {'proprietaire': {'hote': socket.gethostname(), 'pid': 2 ** 22 + 1, 'debut': 1.0}}
    (dossier / 'simulation_status.json').write_text(json.dumps(etat), encoding='utf-8')
    avis_fin.avertir_interrompus()
    assert appels == [('reseau-a', 'j1', 'interrompu')]


@pytest.mark.parametrize('erreur, issue', [(None, 'termine'), (CalculAnnule('arrêt'), None), (RuntimeError('panne'), 'echec')])
def test_chaque_fin_de_calcul_previent(app, dossier, monkeypatch, erreur, issue):
    def executer(*_, **__):
        if erreur:
            raise erreur
        return {}
    for module in (simulation_tasks, workflow_tasks):
        appels = []
        monkeypatch.setattr(module, 'avertir_fin', lambda *a, recus=appels: recus.append(a))
        monkeypatch.setattr(module, 'executer_suivi', executer)
        monkeypatch.setattr(module, 'publier_resultats', lambda *_: None)
        monkeypatch.setattr(module, 'publier_annexes', lambda *_: None)
        ecrire_etat(dossier, {'job_id': 'j1', 'status': 'running'})
        if module is workflow_tasks:
            module.executer_calcul('j1', 'comparaison', 'reseau-a', {}, lambda _: {'status': 'completed', 'message': 'Fini'})
        else:
            monkeypatch.setattr(module, 'load_results_summary', lambda *_: {})
            try:
                module.execute_simulation_task('j1', 'reseau-a', 'x.inp')
            except Exception as exc:
                assert exc is erreur
        assert appels == [('reseau-a', 'j1', issue)], module.__name__


def test_case_dans_l_ecran_d_attente(app, dossier):
    page = _client(app).get('/simulation/reseau-a').get_data(as_text=True)
    assert f'data-adresse="{ADRESSE}" hidden' in page and 'id="avisFin"' in page
    assert page.index('hp-avis-fin.js') < page.index('hp-simulation-7-demarrage.js')
