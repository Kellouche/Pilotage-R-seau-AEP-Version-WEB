"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Simulation confiée au worker (CALCULS_PAR_WORKER) : le site la dépose, le worker la mène avec les mêmes réglages,
        l'attente n'est jamais prise pour une interruption, l'arrêt demandé avant le début est respecté.
"""

import os
import time
from pathlib import Path

import pytest
from sqlalchemy import select

import core.tasks.simulation_tasks as taches
import core.tasks.workflow_tasks as comparaisons
import core.worker as worker
from core.auth import create_user_with_org
from core.database import get_db_session, init_db
from core.etat_calcul import DELAI_INACTIVITE_S, FICHIER_ETAT, lire_etat
from core.models import Job, Project
from core.profils_demande import creer
from hydropilot import create_app
from web_core.garde_simulation import simulation_en_cours

MODELE = """[JUNCTIONS]
 J1 100 5
[RESERVOIRS]
 R1 150
[PIPES]
 P1 R1 J1 1000 100 100 0 Open
[OPTIONS]
 Units LPS
 Headloss H-W
[TIMES]
 Duration 24:00
[END]
"""


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'worker.db').as_posix()}")
    monkeypatch.setenv("FLASK_ENV", "testing")
    monkeypatch.setattr("core.app_config.BaseConfig.CALCULS_PAR_WORKER", True)
    dossier = Path("projects/reseau-a")
    (dossier / "data").mkdir(parents=True)
    (dossier / "data" / "reseau.inp").write_text(MODELE, encoding="utf-8")
    creer(dossier, {"nom": "Été", "multiplicateur": 1.4})
    app = create_app("testing")
    app.config.update(AUTH_REQUIRED=False)
    init_db()
    with get_db_session() as s:
        _, org = create_user_with_org(session=s, email="a@regie-eaux.test", password="Essai-2026!", full_name="A", org_name="Régie A")[:2]
        s.add(Project(org_id=org.id, slug="reseau-a", name="Réseau A"))
        s.commit()
    lances = []

    def calcul(nom, arguments, sur_progression, annule):
        lances.append((nom, arguments))
        sur_progression(50, "Calcul")
        (dossier / "results_core.json").write_text('{"project_info": {}, "summary": {"overall_status": "OK"}}', encoding="utf-8")

    monkeypatch.setattr(taches, "executer_suivi", calcul)
    monkeypatch.setattr(taches, "publier_resultats", lambda *_: None)
    monkeypatch.setattr(taches, "publier_annexes", lambda *_: None)
    return app.test_client(), dossier, lances


def _lancer(client):
    return client.post("/run_simulation", json={"project_id": "reseau-a", "config": {"scenario": "pointe"}})


def _statut_en_base():
    with get_db_session() as s:
        return s.query(Job).one().status


def test_le_site_depose_et_le_worker_calcule(site):
    client, dossier, lances = site
    assert _lancer(client).get_json()["success"] is True
    assert lances == [] and _statut_en_base() == "pending"
    etat = lire_etat(dossier)
    assert etat["en_attente"] is True and "proprietaire" not in etat and "attente" in etat["message"]

    assert worker.process_next_job() is True

    nom, arguments = lances[0]
    assert (nom, arguments["project_id"]) == ("simulation", "reseau-a")
    assert arguments["scenario"].lower() == "pointe" and Path(arguments["inp_path"]).name == "reseau.inp"
    assert _statut_en_base() == "completed" and lire_etat(dossier)["status"] == "completed"
    assert "en_attente" not in lire_etat(dossier)
    assert worker.process_next_job() is False


def test_une_longue_attente_n_est_pas_une_interruption(site):
    client, dossier, _ = site
    _lancer(client)
    ancien = time.time() - DELAI_INACTIVITE_S - 60
    os.utime(dossier / FICHIER_ETAT, (ancien, ancien))
    assert simulation_en_cours(dossier) is True
    assert client.get("/simulation_status/reseau-a").get_json()["status"] == "running"
    assert _lancer(client).status_code == 409   # pas de second dépôt


def test_arret_demande_avant_le_debut(site):
    client, dossier, lances = site
    _lancer(client)
    client.post("/stop_simulation/reseau-a", json={})
    assert worker.process_next_job() is False
    assert lances == [] and _statut_en_base() == "cancelled" and simulation_en_cours(dossier) is False


RESULTAT = {"workflow_auto": {"worst_scenario": "POINTE", "worst_scenarios_ex_aequo": ["POINTE"]}}


@pytest.fixture
def comparaison(site, monkeypatch):
    client, dossier, _ = site
    lances = []

    def calcul(nom, arguments, sur_progression, annule, delai_s):
        lances.append((nom, arguments))
        sur_progression(50, "Scénario 2 sur 4")
        (dossier / "results_core.json").write_text("{}", encoding="utf-8")
        return RESULTAT

    monkeypatch.setattr(comparaisons, "executer_suivi", calcul)
    monkeypatch.setattr(comparaisons, "publier_resultats", lambda *_: None)
    monkeypatch.setattr(comparaisons, "publier_annexes", lambda *_: None)
    return client, dossier, lances


def test_comparaison_puis_calcul_detaille_par_le_worker(comparaison):
    client, dossier, lances = comparaison
    assert client.post("/run_auto_workflow", json={"project_id": "reseau-a", "comparer": ["NORMAL", "P1"]}).get_json()["success"] is True
    assert lances == [] and lire_etat(dossier)["en_attente"] is True and simulation_en_cours(dossier) is True

    assert worker.process_next_job() is True
    etat = lire_etat(dossier)
    assert etat["status"] == "awaiting_confirmation" and "POINTE" in etat["message"] and etat["results"] == RESULTAT
    assert _statut_en_base() == "completed"

    attente = dossier / "workflow_auto_pending.json"
    attente.write_text('{"worst_scenario": "POINTE", "screening_summary": [{"scenario": "POINTE"}]}', encoding="utf-8")
    client.post("/run_auto_workflow_continue", json={"project_id": "reseau-a"})
    assert worker.process_next_job() is True
    etat = lire_etat(dossier)
    assert etat["status"] == "completed" and etat["message"] == "Calcul détaillé terminé. Profil de demande : POINTE."
    assert [nom for nom, _ in lances] == ["comparaison", "calcul_detaille"] and not attente.exists()


def test_comparaison_en_echec(comparaison, monkeypatch):
    client, dossier, _ = comparaison
    monkeypatch.setattr(comparaisons, "executer_suivi", lambda *_, **__: 1 / 0)
    client.post("/run_auto_workflow", json={"project_id": "reseau-a", "comparer": ["NORMAL", "P1"]})
    assert worker.process_next_job() is True
    assert lire_etat(dossier)["status"] == "error" and _statut_en_base() == "failed"
    assert not (dossier / "results_core.json").exists()


def test_comparaison_arretee_avant_le_debut(comparaison):
    client, dossier, lances = comparaison
    client.post("/run_auto_workflow", json={"project_id": "reseau-a", "comparer": ["NORMAL", "P1"]})
    client.post("/stop_simulation/reseau-a", json={})
    assert worker.process_next_job() is False
    assert lances == [] and lire_etat(dossier)["status"] == "cancelled" and _statut_en_base() == "cancelled"


def test_demonstration_sans_resultats_calculee_une_fois(site, monkeypatch):
    _, _, lances = site
    dossier = Path("projects/SC2026-Base")
    (dossier / "data").mkdir(parents=True)
    (dossier / "data" / "SC2026-Base.inp").write_text(MODELE, encoding="utf-8")
    monkeypatch.setattr(worker, "_demonstrations_tentees", set())

    def calcul(nom, arguments, sur_progression, annule):
        lances.append((nom, arguments))
        (dossier / "results_core.json").write_text('{"project_info": {}, "summary": {"overall_status": "OK"}}', encoding="utf-8")

    monkeypatch.setattr(taches, "executer_suivi", calcul)
    assert worker.preparer_demonstration() is True
    nom, arguments = lances[0]
    assert (nom, arguments["project_id"], arguments["config_overrides"]["duree_h"]) == ("simulation", "SC2026-Base", 24)
    assert lire_etat(dossier)["status"] == "completed"
    assert worker.preparer_demonstration() is False and len(lances) == 1


def test_demonstration_deja_calculee_ou_en_echec_n_est_pas_reprise(site, monkeypatch):
    dossier = Path("projects/SC2026-Base")
    (dossier / "data").mkdir(parents=True)
    (dossier / "data" / "SC2026-Base.inp").write_text(MODELE, encoding="utf-8")
    monkeypatch.setattr(worker, "_demonstrations_tentees", set())
    monkeypatch.setattr(taches, "executer_suivi", lambda *_, **__: 1 / 0)
    assert worker.preparer_demonstration() is True and lire_etat(dossier)["status"] in ("failed", "error")
    assert worker.preparer_demonstration() is False
    monkeypatch.setattr(worker, "_demonstrations_tentees", set())
    (dossier / "results_core.json").write_text("{}", encoding="utf-8")
    assert worker.preparer_demonstration() is False


def test_sans_l_option_le_site_calcule(site, monkeypatch):
    client, _, lances = site
    client.application.config["CALCULS_PAR_WORKER"] = False
    _lancer(client)
    for _ in range(100):
        if _statut_en_base() == "completed":
            break
        time.sleep(0.1)
    assert len(lances) == 1 and worker.process_next_job() is False


@pytest.mark.parametrize("route", ["/run_simulation", "/run_auto_workflow", "/run_auto_workflow_continue"])
def test_calculs_simultanes_limites_quel_que_soit_le_lancement(site, route):
    """Formule à un calcul à la fois : la comparaison et le calcul détaillé suivent la même règle que la simulation simple."""
    client, dossier, lances = site
    with get_db_session() as s:
        projet = s.execute(select(Project)).scalar_one()
        projet.organization.billing_plan = "education"
        autre = Project(org_id=projet.org_id, slug="reseau-b", name="Réseau B")
        s.add(autre)
        s.flush()
        s.add(Job(org_id=projet.org_id, project_id=autre.id, job_type="simulation", status="pending"))
        s.commit()
    (dossier / "workflow_auto_pending.json").write_text('{"screening_summary": [{"scenario": "POINTE"}]}', encoding="utf-8")
    refus = client.post(route, json={"project_id": "reseau-a", "selected_scenario": "POINTE", "comparer": ["NORMAL", "P1"]})
    assert refus.status_code == 429 and refus.get_json()["quota_exceeded"] == "concurrent_simulations"
    assert lances == [] and (dossier / "workflow_auto_pending.json").exists()
