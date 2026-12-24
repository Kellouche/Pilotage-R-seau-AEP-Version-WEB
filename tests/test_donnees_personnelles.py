"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Droits sur les données personnelles (phase 7) : export sans secret (GET /profile/export) ; la
        suppression du compte efface aussi les fichiers de l'organisation dont la personne était le seul
        membre (stockage et dossiers locaux), jamais ceux d'une organisation partagée ; la suppression
        d'un projet efface aussi sa copie locale ; une démonstration n'est jamais effacée.
"""

import json
import shutil
import uuid
from pathlib import Path

import pytest

from app import app
from core.database import get_db_session
from core.donnees_personnelles import effacer_dossier_projet
from core.models import Membership, Organization, Project, User
from core.storage import get_storage

COURRIEL, MOT_DE_PASSE = "essai0@regie-eaux.dz", "MotDePasseTest123!"


@pytest.fixture
def projet_du_client(connecter):
    """Client connecté, seul membre de son organisation, avec un projet en base, stocké et sur disque."""
    client = connecter(app)
    slug = f"_test_effacement_{uuid.uuid4().hex[:8]}"
    with get_db_session() as s:
        user = s.query(User).filter_by(email=COURRIEL).one()
        org_id = s.query(Membership).filter_by(user_id=user.id).one().org_id
        s.add(Project(org_id=org_id, slug=slug, name="Réseau du client", created_by_id=user.id))
        s.commit()
    cle = f"{org_id}/{slug}/data/modele.inp"
    get_storage().put_bytes(cle, b"[JUNCTIONS]\n")
    dossier = Path("projects") / slug
    (dossier / "data").mkdir(parents=True)
    (dossier / "data" / "modele.inp").write_text("[JUNCTIONS]\n", encoding="utf-8")
    yield client, org_id, slug, cle, dossier
    shutil.rmtree(dossier, ignore_errors=True)


def test_export_sans_secret(projet_du_client):
    client, org_id, slug, _, _ = projet_du_client
    reponse = client.get("/profile/export")
    assert reponse.status_code == 200
    assert reponse.headers["Content-Disposition"].startswith("attachment")
    texte = reponse.get_data(as_text=True)
    donnees = json.loads(texte)
    assert donnees["profil"]["courriel"] == COURRIEL
    assert [o["role"] for o in donnees["organisations"]] == ["owner"]
    assert [p["identifiant"] for p in donnees["projets_crees"]] == [slug]
    with get_db_session() as s:
        empreinte = s.query(User).filter_by(email=COURRIEL).one().password_hash
    assert empreinte not in texte and "password" not in texte and "key_hash" not in texte


def test_export_exige_une_connexion():
    client = app.test_client()
    with app.app_context():
        reponse = client.get("/profile/export")
    assert reponse.status_code in (302, 401)


def _supprimer_compte(client):
    return client.post("/profile/delete", data={"password": MOT_DE_PASSE, "confirmation_text": "SUPPRIMER"})


def test_suppression_du_compte_efface_les_fichiers(projet_du_client):
    client, org_id, slug, cle, dossier = projet_du_client
    assert _supprimer_compte(client).status_code == 302
    assert not get_storage().exists(cle)
    assert not dossier.exists()
    with get_db_session() as s:
        assert s.get(Organization, org_id) is None


def test_organisation_partagee_garde_ses_fichiers(projet_du_client):
    client, org_id, slug, cle, dossier = projet_du_client
    from core.auth import hash_password
    with get_db_session() as s:
        collegue = User(email="collegue@regie-eaux.dz", password_hash=hash_password("Autre-2026-ok!"), email_verified=True)
        s.add(collegue)
        s.flush()
        s.add(Membership(org_id=org_id, user_id=collegue.id, role="engineer"))
        s.commit()
    assert _supprimer_compte(client).status_code == 302
    assert get_storage().exists(cle) and dossier.exists()
    with get_db_session() as s:
        assert s.get(Organization, org_id) is not None
        assert s.query(User).filter_by(email=COURRIEL).first() is None


def test_suppression_d_un_projet_efface_aussi_sa_copie_locale(projet_du_client):
    client, org_id, slug, cle, dossier = projet_du_client
    reponse = client.delete(f"/delete_project/{slug}")
    assert reponse.status_code == 200, reponse.get_json()
    assert not get_storage().exists(cle)
    assert not dossier.exists()


@pytest.mark.parametrize("nom", ["SC2026-Base", "demo-model", "../projects", "a/b", ""])
def test_jamais_une_demonstration_ni_hors_du_dossier(nom):
    assert effacer_dossier_projet(nom) is False
