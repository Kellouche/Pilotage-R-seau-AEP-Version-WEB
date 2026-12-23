#!/usr/bin/env python3
"""
Tests unitaires et d'intégration pour le contrôle des quotas par plan (core/quotas.py).
Conforme aux règles de limitation : Découverte (150 nœuds), Pro (1 500 nœuds), Entreprise (illimité).
"""

import os
import shutil
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest

from core.database import get_db_session, init_db
from core.jobs import clore_jobs_abandonnes
from core.models import Organization, User, Project, Job
from core.auth import create_user_with_org
from core.quotas import (
    get_plan_limits,
    check_network_size_quota,
    check_projects_count_quota,
    check_concurrent_simulations_quota,
)
from hydropilot import create_app


@pytest.fixture(scope="module")
def quota_env(tmp_path_factory):
    """Prépare un environnement isolé avec base de données SQLite et deux organisations."""
    db_file = tmp_path_factory.mktemp("db") / "test_quotas.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file}"

    init_db()

    with get_db_session() as session:
        # Org Découverte
        user_dec, org_dec, _ = create_user_with_org(
            session=session,
            email="dec@test.local",
            password="Password123!",
            full_name="User Découverte",
            org_name="Commune Rurale (Découverte)",
            billing_plan="decouverte",
        )

        # Org Pro
        user_pro, org_pro, _ = create_user_with_org(
            session=session,
            email="pro@test.local",
            password="Password123!",
            full_name="Ingénieur BET Pro",
            org_name="BET Hydraulique Conseil (Pro)",
            billing_plan="pro",
        )

        # Org Entreprise
        user_ent, org_ent, _ = create_user_with_org(
            session=session,
            email="ent@test.local",
            password="Password123!",
            full_name="Directeur Régie",
            org_name="Régie Nationale des Eaux (Entreprise)",
            billing_plan="entreprise",
        )

        org_dec_id = org_dec.id
        org_pro_id = org_pro.id
        org_ent_id = org_ent.id

    yield {
        "org_dec_id": org_dec_id,
        "org_pro_id": org_pro_id,
        "org_ent_id": org_ent_id,
    }


def test_plan_limits_configuration():
    """Vérifie la cohérence des seuils par formule d'abonnement."""
    dec = get_plan_limits("decouverte")
    assert dec["max_nodes"] == 150
    assert dec["max_concurrent_simulations"] == 1
    assert dec["max_projects"] == 3

    trial = get_plan_limits("trial")
    assert trial["max_nodes"] == 1500
    assert trial["trial_days"] == 14

    pro = get_plan_limits("pro")
    assert pro["max_nodes"] == 1500
    assert pro["max_concurrent_simulations"] == 3
    assert pro["max_projects"] == 25

    ent = get_plan_limits("entreprise")
    assert ent["max_nodes"] is None  # Illimité
    assert ent["max_concurrent_simulations"] == 10
    assert ent["max_projects"] is None


def test_network_size_quota_decouverte(quota_env):
    """Vérifie le blocage des réseaux > 150 nœuds pour le plan Découverte/Académique."""
    with get_db_session() as session:
        org = session.get(Organization, quota_env["org_dec_id"])

        # 1. Réseau conforme (120 nœuds)
        allowed, msg = check_network_size_quota(org, 120)
        assert allowed is True
        assert msg is None

        # 2. Réseau limite (150 nœuds)
        allowed, msg = check_network_size_quota(org, 150)
        assert allowed is True

        # 3. Réseau excédentaire (151 nœuds) -> Rejet
        allowed, msg = check_network_size_quota(org, 151)
        assert allowed is False
        assert "Quota dépassé" in msg
        assert "150" in msg


def test_network_size_quota_pro_and_entreprise(quota_env):
    """Vérifie les quotas pour les formules Pro et Entreprise."""
    with get_db_session() as session:
        org_pro = session.get(Organization, quota_env["org_pro_id"])
        org_ent = session.get(Organization, quota_env["org_ent_id"])

        # Pro : 1200 nœuds autorisés, 1600 nœuds rejetés
        allowed, _ = check_network_size_quota(org_pro, 1200)
        assert allowed is True
        allowed, msg = check_network_size_quota(org_pro, 1600)
        assert allowed is False
        assert "1500" in msg

        # Entreprise : aucune limite de taille (ex: 20 000 nœuds)
        allowed, _ = check_network_size_quota(org_ent, 20000)
        assert allowed is True


def test_projects_count_quota(quota_env):
    """Vérifie la limite de 3 projets pour le plan Découverte."""
    with get_db_session() as session:
        org = session.get(Organization, quota_env["org_dec_id"])

        # Nettoyage préalable des projets
        session.query(Project).filter(Project.org_id == org.id).delete()
        session.commit()

        # Ajout de 3 projets
        for i in range(3):
            session.add(Project(
                id=f"proj-test-quota-{i}",
                slug=f"proj_quota_{i}",
                name=f"Projet Quota {i}",
                org_id=org.id,
            ))
        session.commit()

        # La vérification doit interdire le 4ème projet
        allowed, msg = check_projects_count_quota(session, org)
        assert allowed is False
        assert "Nombre maximum de projets atteint" in msg


def test_concurrent_simulations_quota(quota_env):
    """Vérifie la limitation du nombre de simulations actives simultanées."""
    with get_db_session() as session:
        org = session.get(Organization, quota_env["org_dec_id"])

        # Supprimer les anciens jobs
        session.query(Job).filter(Job.org_id == org.id).delete()
        session.commit()

        # Aucun job actif -> Autorisé
        allowed, _ = check_concurrent_simulations_quota(session, org)
        assert allowed is True

        # 1 job en cours d'exécution -> Découverte est à 100% de capacité
        job = Job(
            id="job-active-1",
            org_id=org.id,
            project_id="dummy",
            job_type="simulation",
            status="running",
            progress=50,
        )
        session.add(job)
        session.commit()

        # Tentative d'un second job concurrent -> Rejeté
        allowed, msg = check_concurrent_simulations_quota(session, org)
        assert allowed is False
        assert "Limite de calculs simultanés atteinte" in msg

        # Serveur coupé en plein calcul : le travail reste « running » mais ne donne plus signe de vie.
        job.updated_at = datetime.now(timezone.utc) - timedelta(minutes=10)
        session.commit()
        assert check_concurrent_simulations_quota(session, org)[0] is True
        assert clore_jobs_abandonnes(session, "dummy") == 1
        assert job.status == "failed" and "arrêt du serveur" in job.message


def test_upload_rejection_when_exceeding_nodes_quota(quota_env):
    """Test d'intégration HTTP : l'upload d'un .inp de 200 nœuds en Découverte renvoie HTTP 403."""
    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()

    # Connexion en tant qu'utilisateur Découverte
    client.post("/login", data={"email": "dec@test.local", "password": "Password123!"})

    # Génération d'un fichier .inp de 200 nœuds (dépasse 150)
    lines = ["[TITLE]\nRéseau volumineux\n", "[JUNCTIONS]\n"]
    for i in range(1, 205):
        lines.append(f" J{i} {100 + i % 10}\n")
    lines.append("[RESERVOIRS]\n R1 150.0\n")
    lines.append("[PIPES]\n")
    for i in range(1, 204):
        lines.append(f" P{i} J{i} J{i+1} 100 200 0.25 0\n")
    lines.append("[COORDINATES]\n R1 100 200\n")
    for i in range(1, 205):
        lines.append(f" J{i} {i * 10} 100\n")

    inp_content = "".join(lines)
    temp_dir = tempfile.mkdtemp()
    temp_file = Path(temp_dir) / "large_network.inp"
    temp_file.write_text(inp_content, encoding="utf-8")

    try:
        with open(temp_file, "rb") as f:
            resp = client.post(
                "/upload",
                data={"file": (f, "large_network.inp"), "project_name": "Test Large"},
                content_type="multipart/form-data",
            )

        assert resp.status_code == 403
        data = resp.get_json()
        assert data.get("quota_exceeded") == "network_size"
        assert "Quota dépassé" in data.get("error", "")
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def test_feature_access_matrix(quota_env):
    """
    Vérifie la stricte séparation métier :
    - Éducation / Découverte n'a ni chemins critiques ni Sonelgaz ni WhatsApp
    - Bureau d'Études (BET) a les chemins critiques et dimensionnement, mais PAS Sonelgaz ni WhatsApp
    - Régies & Exploitation a l'exclusivité sur Sonelgaz et alertes WhatsApp terrain
    """
    from core.quotas import check_feature_access

    with get_db_session() as session:
        org_dec = session.get(Organization, quota_env["org_dec_id"])
        org_pro = session.get(Organization, quota_env["org_pro_id"])
        org_ent = session.get(Organization, quota_env["org_ent_id"])

        # 1. Éducation / Découverte
        allowed, msg = check_feature_access(org_dec, "can_use_critical_paths")
        assert allowed is False
        assert msg == "Ressource introuvable."

        allowed, msg = check_feature_access(org_dec, "can_use_energy_sonelgaz")
        assert allowed is False
        assert msg == "Ressource introuvable."

        allowed, msg = check_feature_access(org_dec, "can_use_whatsapp_alerts")
        assert allowed is False
        assert msg == "Ressource introuvable."

        # 2. Bureau d'Études (BET / Pro)
        allowed, _ = check_feature_access(org_pro, "can_use_critical_paths")
        assert allowed is True

        allowed, msg_energy = check_feature_access(org_pro, "can_use_energy_sonelgaz")
        assert allowed is False
        assert msg_energy == "Ressource introuvable."

        allowed, msg_wa = check_feature_access(org_pro, "can_use_whatsapp_alerts")
        assert allowed is False
        assert msg_wa == "Ressource introuvable."

        # 3. Régies & Exploitation (Entreprise)
        allowed, _ = check_feature_access(org_ent, "can_use_critical_paths")
        assert allowed is True

        allowed, _ = check_feature_access(org_ent, "can_use_energy_sonelgaz")
        assert allowed is True

        allowed, _ = check_feature_access(org_ent, "can_use_whatsapp_alerts")
        assert allowed is True


def test_feature_invisibility_http_404(quota_env):
    """
    Vérifie qu'un utilisateur Éducation qui tente d'appeler l'API de chemins critiques
    reçoit un code HTTP 404 (ressource introuvable / inexistante pour son profil).
    """
    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()

    # Connexion en tant qu'utilisateur Éducation
    client.post("/login", data={"email": "dec@test.local", "password": "Password123!"})

    # Appel direct par un navigateur (HTML 404 standard)
    resp = client.get("/get_critical_paths_data/dummy_project")
    assert resp.status_code == 404

    # Appel direct par un client API (JSON 404)
    resp_api = client.get("/get_critical_paths_data/dummy_project", headers={"Accept": "application/json"})
    assert resp_api.status_code == 404
    data = resp_api.get_json()
    assert data.get("error") == "Ressource introuvable."


def test_trial_plan_limits_and_expiration():
    """Vérifie la Version Démo (14 jours) : 150 nœuds max, calcul des jours restants et blocage à expiration."""
    from datetime import datetime, timezone, timedelta
    from core.quotas import get_plan_limits, get_trial_status, check_network_size_quota, normalize_plan_name

    assert normalize_plan_name(None) == "trial"
    assert normalize_plan_name("demo") == "trial"
    assert normalize_plan_name("trial") == "trial"

    limits = get_plan_limits("trial")
    assert limits["max_nodes"] == 1500
    assert limits["max_members"] == 1
    assert limits["can_use_critical_paths"] is True
    assert limits["can_use_energy_sonelgaz"] is False

    # Création d'un mock d'organisation en période d'essai active (créée il y a 2 jours)
    active_org = Organization(
        id="org_trial_active",
        name="Cabinet Démo",
        slug="cabinet-demo",
        billing_plan="trial",
        created_at=datetime.now(timezone.utc) - timedelta(days=2)
    )

    status_active = get_trial_status(active_org)
    assert status_active["is_trial"] is True
    assert status_active["days_remaining"] == 12
    assert status_active["is_expired"] is False

    # Test quota nœuds sur démo active
    ok_1500, _ = check_network_size_quota(active_org, 1500)
    assert ok_1500 is True

    ok_1501, err_1501 = check_network_size_quota(active_org, 1501)
    assert ok_1501 is False
    assert "Version Démo" in err_1501 and "1500 nœuds" in err_1501

    # Création d'une organisation dont les 14 jours ont expiré (créée il y a 15 jours)
    expired_org = Organization(
        id="org_trial_expired",
        name="Cabinet Expiré",
        slug="cabinet-expire",
        billing_plan="trial",
        created_at=datetime.now(timezone.utc) - timedelta(days=15)
    )

    status_expired = get_trial_status(expired_org)
    assert status_expired["is_trial"] is True
    assert status_expired["days_remaining"] == 0
    assert status_expired["is_expired"] is True

    # Doit être bloqué quel que soit le nombre de nœuds
    ok_expired, err_expired = check_network_size_quota(expired_org, 50)
    assert ok_expired is False
    assert "période d'essai" in err_expired and "terminée" in err_expired



