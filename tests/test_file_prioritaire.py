"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : File d'attente du worker : la formule la plus élevée d'abord, puis l'ordre d'arrivée ; une longue attente l'emporte.
"""

from datetime import datetime, timedelta, timezone

import pytest

from core.database import get_db_session, init_db
from core.models import Job, Organization
from core.worker import ATTENTE_MAX_S, choisir_travail

MAINTENANT = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def file_attente(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'file.db').as_posix()}")
    init_db()

    def deposer(*travaux):
        with get_db_session() as s:
            for nom, offre, attente_s, *statut in travaux:
                org = Organization(name=nom, slug=nom, billing_plan=offre)
                s.add(org)
                s.flush()
                s.add(Job(id=nom, org_id=org.id, job_type="simulation", status=statut[0] if statut else "pending",
                          created_at=MAINTENANT - timedelta(seconds=attente_s)))
            s.commit()

    def ordre():
        sortie = []
        with get_db_session() as s:
            while (nom := choisir_travail(s, MAINTENANT)) is not None:
                sortie.append(nom)
                s.get(Job, nom).status = "running"
                s.flush()
            s.rollback()
        return sortie

    return deposer, ordre


def test_file_vide(file_attente):
    assert file_attente[1]() == []


def test_formule_puis_ordre_d_arrivee(file_attente):
    deposer, ordre = file_attente
    deposer(("essai", "trial", 500), ("bureau-2", "bet", 100), ("regie", "exploitation", 10), ("bureau-1", "pro", 200))
    assert ordre() == ["regie", "bureau-1", "bureau-2", "essai"]


def test_une_longue_attente_passe_devant(file_attente):
    deposer, ordre = file_attente
    deposer(("regie", "exploitation", 60), ("etudiant", "education", ATTENTE_MAX_S + 1))
    assert ordre() == ["etudiant", "regie"]


def test_seuls_les_travaux_en_attente_comptent(file_attente):
    deposer, ordre = file_attente
    deposer(("fini", "exploitation", 60, "completed"), ("annule", "exploitation", 60, "cancelled"), ("bureau", "bet", 5))
    assert ordre() == ["bureau"]
