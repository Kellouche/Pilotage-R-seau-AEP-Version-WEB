"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Reprise après le redémarrage du serveur ou du worker en plein calcul : le travail est clos
        « interrompu », jamais laissé bloqué ni relancé sans l'utilisateur ; un travail vivant, ici ou
        ailleurs, n'est jamais touché ; le worker ne reprend pas un calcul mené par le site.
        Aucun calcul hydraulique : les simulations sont remplacées par des doublures.
"""

import json
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from core.etat_calcul import DELAI_INACTIVITE_S, ecrire_etat, lire_etat
from core.identite_processus import debut_processus, identite_courante, processus_disparu
from core.jobs import MESSAGE_INTERROMPU, clore_travaux_interrompus, create_job, get_job_info
from core.models import Base, Job, Organization, Project
from web_core.garde_simulation import simulation_en_cours


@pytest.fixture(scope="module")
def processus_termine():
    """Identité exacte d'un processus de cette machine qui vient de se terminer."""
    enfant = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        for _ in range(50):
            debut = debut_processus(enfant.pid)
            if debut is not None:
                break
            time.sleep(0.1)
        identite = {**identite_courante(), "pid": enfant.pid, "debut": round(debut, 2)}
        vivant = processus_disparu(identite)
    finally:
        enfant.kill()
        enfant.wait()
    assert vivant is False
    return identite


class TestIdentiteProcessus:
    def test_le_processus_courant_est_vivant(self):
        assert processus_disparu(identite_courante()) is False

    def test_un_processus_termine_est_disparu(self, processus_termine):
        assert processus_disparu(processus_termine) is True

    def test_un_numero_reattribue_est_un_autre_processus(self):
        moi = identite_courante()
        assert processus_disparu({**moi, "debut": moi["debut"] - 3600}) is True

    @pytest.mark.parametrize("identite", [None, {}, {"pid": "x"}, "texte"])
    def test_une_identite_absente_ou_illisible_ne_conclut_rien(self, identite):
        assert processus_disparu(identite) is False

    def test_une_autre_machine_ne_conclut_rien(self, processus_termine):
        assert processus_disparu({**processus_termine, "hote": "autre-machine"}) is False


class TestEtatSigne:
    def test_un_etat_en_cours_porte_le_processus_qui_calcule(self, tmp_path):
        ecrire_etat(tmp_path, {"status": "running", "progress": 10})
        assert lire_etat(tmp_path)["proprietaire"] == identite_courante()

    def test_une_signature_recopiee_est_remplacee_par_celle_du_calculateur(self, tmp_path, processus_termine):
        ecrire_etat(tmp_path, {"status": "running", "proprietaire": processus_termine})
        assert lire_etat(tmp_path)["proprietaire"] == identite_courante()

    @pytest.mark.parametrize("statut", ["completed", "failed", "cancelled", "error"])
    def test_un_etat_final_n_est_pas_signe(self, tmp_path, statut):
        ecrire_etat(tmp_path, {"status": statut})
        assert "proprietaire" not in lire_etat(tmp_path)


def _etat_brut(dossier, **etat):
    (dossier / "simulation_status.json").write_text(json.dumps(etat), encoding="utf-8")


class TestGarde:
    def test_un_calcul_dont_le_processus_a_disparu_ne_bloque_plus_aussitot(self, tmp_path, processus_termine):
        _etat_brut(tmp_path, status="running", progress=44, proprietaire=processus_termine)
        assert simulation_en_cours(tmp_path) is False

    def test_un_calcul_vivant_bloque_toujours(self, tmp_path):
        ecrire_etat(tmp_path, {"status": "running", "progress": 44})
        assert simulation_en_cours(tmp_path) is True

    def test_un_calcul_d_une_autre_machine_suit_le_delai_d_inactivite(self, tmp_path, processus_termine):
        _etat_brut(tmp_path, status="running", proprietaire={**processus_termine, "hote": "autre-machine"})
        assert simulation_en_cours(tmp_path) is True


@pytest.fixture
def base(monkeypatch, tmp_path):
    url = f"sqlite:///{tmp_path / 'reprise.db'}"
    import core.database
    moteur = create_engine(url)
    Base.metadata.create_all(moteur)
    fabrique = sessionmaker(bind=moteur, expire_on_commit=False)
    monkeypatch.setattr(core.database, "_engine", moteur)
    monkeypatch.setattr(core.database, "_session_factory", fabrique)
    with fabrique() as session:
        org = Organization(name="Org reprise", slug="org-reprise")
        session.add(org)
        session.flush()
        projet = Project(org_id=org.id, slug="reseau-reprise", name="Réseau reprise")
        session.add(projet)
        session.commit()
        yield session, org, projet


def _travail(session, org, projet, proprietaire=None, age_s=0, statut="running"):
    job = create_job(session=session, org_id=org.id, project_id=projet.id, job_type="simulation", status=statut)
    if proprietaire is not None:
        job.result_refs = {**job.result_refs, "proprietaire": proprietaire}
    job.updated_at = datetime.now(timezone.utc) - timedelta(seconds=age_s)
    session.commit()
    return job.id


class TestClotureEnBase:
    def test_le_site_cree_son_travail_en_cours_a_son_nom(self, base):
        session, org, projet = base
        info = get_job_info(_travail(session, org, projet))
        assert info["status"] == "running"
        assert info["result_refs"]["proprietaire"] == identite_courante()

    def test_un_travail_confie_au_worker_reste_en_attente_sans_proprietaire(self, base):
        session, org, projet = base
        info = get_job_info(_travail(session, org, projet, statut="pending"))
        assert info["status"] == "pending" and "proprietaire" not in info["result_refs"]

    def test_processus_disparu_clos_aussitot(self, base, processus_termine):
        session, org, projet = base
        job_id = _travail(session, org, projet, proprietaire=processus_termine)
        assert clore_travaux_interrompus() == 1
        info = get_job_info(job_id)
        assert info["status"] == "failed" and info["error_message"] == MESSAGE_INTERROMPU

    def test_sans_signe_de_vie_clos_apres_le_delai(self, base):
        session, org, projet = base
        ailleurs = {"hote": "autre-machine", "pid": 7, "debut": 1.0}
        recent = _travail(session, org, projet, proprietaire=ailleurs, age_s=30)
        muet = _travail(session, org, projet, proprietaire=ailleurs, age_s=DELAI_INACTIVITE_S + 5)
        assert clore_travaux_interrompus() == 1
        assert get_job_info(recent)["status"] == "running"
        assert get_job_info(muet)["status"] == "failed"

    def test_un_travail_vivant_ici_n_est_jamais_touche(self, base):
        session, org, projet = base
        job_id = _travail(session, org, projet, age_s=10)
        assert clore_travaux_interrompus() == 0
        assert get_job_info(job_id)["status"] == "running"

    @pytest.mark.parametrize("statut", ["pending", "completed", "cancelled"])
    def test_les_autres_etats_ne_sont_pas_touches(self, base, statut, processus_termine):
        session, org, projet = base
        job_id = _travail(session, org, projet, proprietaire=processus_termine, statut=statut,
                          age_s=DELAI_INACTIVITE_S * 10)
        assert clore_travaux_interrompus() == 0
        assert get_job_info(job_id)["status"] == statut


@pytest.fixture
def worker():
    import signal
    anciens = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
    from core import worker as module
    yield module
    for s, gestionnaire in anciens.items():
        signal.signal(s, gestionnaire)


class TestWorker:
    def test_redemarrage_clot_son_travail_coupe_sans_le_relancer(self, base, worker, processus_termine):
        session, org, projet = base
        job_id = _travail(session, org, projet, proprietaire=processus_termine)
        worker.clore_interrompus()
        with patch.object(worker, "execute_simulation_task") as execution:
            assert worker.process_next_job() is False
        execution.assert_not_called()
        assert get_job_info(job_id)["status"] == "failed"

    def test_redemarrage_ne_touche_pas_un_calcul_mene_ailleurs(self, base, worker):
        session, org, projet = base
        ailleurs = _travail(session, org, projet, proprietaire={"hote": "web-1", "pid": 9, "debut": 2.0}, age_s=5)
        ici = _travail(session, org, projet, age_s=5)
        worker.clore_interrompus()
        assert get_job_info(ailleurs)["status"] == "running"
        assert get_job_info(ici)["status"] == "running"

    def test_le_worker_ne_prend_pas_un_calcul_mene_par_le_site(self, base, worker):
        session, org, projet = base
        _travail(session, org, projet)   # créé par le site : « running » à son nom
        with patch.object(worker, "execute_simulation_task") as execution:
            assert worker.process_next_job() is False
        execution.assert_not_called()

    def test_le_worker_signe_le_travail_qu_il_prend(self, base, worker):
        session, org, projet = base
        job_id = _travail(session, org, projet, statut="pending")
        with patch.object(worker, "execute_simulation_task"):
            assert worker.process_next_job() is True
        refs = session.get(Job, job_id, populate_existing=True).result_refs
        assert refs["proprietaire"] == identite_courante()
