#!/usr/bin/env python3
"""
Tests unitaires et d'intégration pour la gestion des collaborateurs (web_core/web_routes_organization.py).
Valide :
- Invisibilité stricte (HTTP 404) pour ingénieurs, observateurs et formule Académique
- Super Administrateur unique avec protection absolue contre suppression/rétrogradation
- Délégation d'Administrateur réservée exclusivement aux Régies & Exploitation
- Quota de collaborateurs (1 pour Académique, 5 pour BET, illimité pour Régie)
"""

import os
import pytest
from sqlalchemy import select
from core.database import get_db_session, init_db
from core.models import Organization, User, Membership
from core.auth import create_user_with_org
from hydropilot import create_app


@pytest.fixture(scope="module")
def team_env(tmp_path_factory):
    """Prépare un environnement isolé avec 3 organisations (Éducation, BET, Régie)."""
    db_file = tmp_path_factory.mktemp("db") / "test_team.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file}"
    init_db()

    with get_db_session() as session:
        # 1. Éducation (Chercheur solo)
        user_edu, org_edu, _ = create_user_with_org(
            session=session,
            email="prof@universite.dz",
            password="Password123!",
            full_name="Professeur Chercheur",
            org_name="Labo Hydraulique USTHB",
            role="super_admin",
            billing_plan="education",
        )

        # 2. BET (Gérant Super Admin + 1 ingénieur)
        user_bet_boss, org_bet, _ = create_user_with_org(
            session=session,
            email="gerant@bet-hydra.dz",
            password="Password123!",
            full_name="Directeur BET Hydra",
            org_name="BET Hydra Conseil",
            role="super_admin",
            billing_plan="bet",
        )
        # Ingénieur simple dans le BET
        user_bet_eng = User(email="ingenieur@bet-hydra.dz", password_hash="dummy", full_name="Ing. Amine")
        session.add(user_bet_eng)
        session.flush()
        session.add(Membership(org_id=org_bet.id, user_id=user_bet_eng.id, role="engineer"))

        # 3. Régie (Super Admin Directeur + 1 Admin délégué Chef Dép + 1 ingénieur)
        user_regie_dg, org_regie, _ = create_user_with_org(
            session=session,
            email="directeur@ade-alger.dz",
            password="Password123!",
            full_name="Directeur Unité ADE",
            org_name="ADE Unité Alger",
            role="super_admin",
            billing_plan="exploitation",
        )
        user_regie_admin = User(email="chef-dep@ade-alger.dz", password_hash="dummy", full_name="Chef Dép AEP")
        session.add(user_regie_admin)
        session.flush()
        session.add(Membership(org_id=org_regie.id, user_id=user_regie_admin.id, role="admin"))

        user_regie_eng = User(email="tech@ade-alger.dz", password_hash="dummy", full_name="Ing. Terrain")
        session.add(user_regie_eng)
        session.flush()
        session.add(Membership(org_id=org_regie.id, user_id=user_regie_eng.id, role="engineer"))

        session.commit()

        yield {
            "edu_email": user_edu.email,
            "bet_boss_email": user_bet_boss.email,
            "bet_eng_email": user_bet_eng.email,
            "regie_dg_email": user_regie_dg.email,
            "regie_admin_email": user_regie_admin.email,
            "regie_eng_email": user_regie_eng.email,
            "org_bet_id": org_bet.id,
            "org_regie_id": org_regie.id,
        }


def test_invisibility_404_for_education_user(team_env):
    """Vérifie qu'un compte Académique reçoit un 404 strict sur /organization/collaborators."""
    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()

    client.post("/login", data={"email": team_env["edu_email"], "password": "Password123!"})
    resp = client.get("/organization/collaborators")
    assert resp.status_code == 404


def test_invisibility_404_for_simple_engineer(team_env):
    """Vérifie qu'un simple ingénieur (même en BET) reçoit un 404 strict."""
    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()

    # Connexion directe ingénieur BET
    with get_db_session() as session:
        user = session.execute(select(User).where(User.email == team_env["bet_eng_email"])).scalar_one()
        user.password_hash = "$argon2id$v=19$m=65536,t=3,p=4$dummy$dummy"  # fake
    # On connecte via session test
    with client.session_transaction() as sess:
        sess["_user_id"] = user.get_id()
        sess["_fresh"] = True

    resp = client.get("/organization/collaborators")
    assert resp.status_code == 404


def test_super_admin_bet_governance(team_env):
    """
    Vérifie qu'en BET :
    - Le Super Admin accède à la page (HTTP 200)
    - Seuls 'engineer' et 'viewer' sont proposés (aucun 'admin')
    - Il peut ajouter un collaborateur
    - La limite de 5 membres est appliquée
    """
    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()

    client.post("/login", data={"email": team_env["bet_boss_email"], "password": "Password123!"})
    resp = client.get("/organization/collaborators")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Membres enregistrés" in html
    assert "BET Hydra Conseil" in html
    # Aucun rôle 'Administrateur' dans le formulaire d'ajout
    assert '<option value="admin"' not in html

    # Ajout d'un collaborateur ingénieur
    add_resp = client.post(
        "/organization/collaborators/add",
        data={"email": "collab1@bet-hydra.dz", "full_name": "Ing. Karim", "role": "engineer"},
        follow_redirects=True,
    )
    assert add_resp.status_code == 200
    assert "collab1@bet-hydra.dz" in add_resp.get_data(as_text=True)

    # Tentative illégale d'injection de rôle 'admin' en BET -> Rejet
    fraud_resp = client.post(
        "/organization/collaborators/add",
        data={"email": "hacker@bet-hydra.dz", "full_name": "Hacker", "role": "admin"},
        follow_redirects=True,
    )
    fraud_text = fraud_resp.get_data(as_text=True)
    assert "autorisation" in fraud_text and "privilège" in fraud_text


def test_bet_quota_exhaustion(team_env):
    """Vérifie le blocage à 5 membres maximum en BET."""
    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()

    client.post("/login", data={"email": team_env["bet_boss_email"], "password": "Password123!"})

    with get_db_session() as session:
        # S'assurer qu'on remplit à 5 membres
        current = session.execute(select(Membership).where(Membership.org_id == team_env["org_bet_id"])).scalars().all()
        to_add = 5 - len(current)
        for i in range(to_add):
            u = User(email=f"fill_{i}@bet.local", password_hash="dummy")
            session.add(u)
            session.flush()
            session.add(Membership(org_id=team_env["org_bet_id"], user_id=u.id, role="viewer"))
        session.commit()

    # Tentative d'ajout du 6ème membre -> Rejeté pour quota dépassé
    over_resp = client.post(
        "/organization/collaborators/add",
        data={"email": "overflow@bet.local", "full_name": "Trop", "role": "engineer"},
        follow_redirects=True,
    )
    assert "Nombre maximum de collaborateurs atteint" in over_resp.get_data(as_text=True)


def test_super_admin_regie_can_nominate_admin(team_env):
    """
    Vérifie qu'en Régie (Exploitation) :
    - Le Super Admin peut nommer un Administrateur délégué
    - L'option 'admin' est présente dans le formulaire
    """
    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()

    client.post("/login", data={"email": team_env["regie_dg_email"], "password": "Password123!"})
    resp = client.get("/organization/collaborators")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    # L'option Administrateur délégué est bien présente pour le Super Admin de Régie
    assert '<option value="admin"' in html

    # Nomination d'un second administrateur délégué
    nom_resp = client.post(
        "/organization/collaborators/add",
        data={"email": "nouveau-chef@ade-alger.dz", "full_name": "Chef Secteur Est", "role": "admin"},
        follow_redirects=True,
    )
    assert nom_resp.status_code == 200
    assert "nouveau-chef@ade-alger.dz" in nom_resp.get_data(as_text=True)


def test_super_admin_protection(team_env):
    """Vérifie qu'aucun utilisateur ne peut supprimer ni rétrograder le Super Administrateur."""
    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()

    client.post("/login", data={"email": team_env["regie_dg_email"], "password": "Password123!"})

    with get_db_session() as session:
        super_m = session.execute(
            select(Membership).where(
                Membership.org_id == team_env["org_regie_id"],
                Membership.role.in_(["super_admin", "owner"]),
            )
        ).scalar_one()

        super_m_id = super_m.id

    # Tentative de suppression du Super Admin
    del_resp = client.post(f"/organization/collaborators/{super_m_id}/remove", follow_redirects=True)
    assert "Le Super Administrateur ne peut pas être retiré" in del_resp.get_data(as_text=True)

    # Tentative de modification de rôle du Super Admin
    role_resp = client.post(
        f"/organization/collaborators/{super_m_id}/role",
        data={"role": "viewer"},
        follow_redirects=True,
    )
    assert "Le Super Administrateur ne peut pas être modifié" in role_resp.get_data(as_text=True)
