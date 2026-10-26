"""
Tests unitaires et d'intégration pour Phase 1.3 : Authentification & Sécurité (Argon2, Flask-Login, API Keys).
"""

import pytest
from flask import Flask
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from flask_login import current_user

from core.models import Base, User, Organization, Membership, ApiKey
from core.auth import (
    hash_password,
    verify_password,
    needs_rehash,
    generate_api_key,
    hash_api_key,
    create_user_with_org,
    authenticate_user,
    authenticate_api_key,
)
from hydropilot import create_app


@pytest.fixture
def memory_db():
    """Session SQLAlchemy en mémoire pour les tests unitaires purs."""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)
    session = session_factory()
    yield session
    session.close()


@pytest.fixture
def test_client(monkeypatch, tmp_path):
    """Client de test Flask avec base de données SQLite isolée."""
    db_file = tmp_path / "test_auth.db"
    db_url = f"sqlite:///{db_file}"

    # Forcer l'URL de base de test
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-auth-testing-only-12345")
    monkeypatch.setenv("FLASK_ENV", "testing")

    import core.database
    engine = create_engine(db_url, echo=False)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    monkeypatch.setattr(core.database, "_engine", engine)
    monkeypatch.setattr(core.database, "_session_factory", session_factory)

    app = create_app("testing")
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False

    with app.test_client() as client:
        yield client, session_factory


# =========================================================================
# Tests Unitaires : Argon2 & Clés d'API
# =========================================================================

def test_password_hashing():
    raw_pwd = "S3cur3_P@ssw0rd!"
    pwd_hash = hash_password(raw_pwd)

    assert pwd_hash.startswith("$argon2id$")
    assert verify_password(pwd_hash, raw_pwd) is True
    assert verify_password(pwd_hash, "wrong_password") is False
    assert verify_password(pwd_hash, "") is False
    assert verify_password("", raw_pwd) is False


def test_api_key_generation():
    full_key, prefix, key_hash = generate_api_key("hp_live")

    assert full_key.startswith("hp_live_")
    assert prefix == full_key[:16]
    assert len(key_hash) == 64  # SHA-256 hex string
    assert hash_api_key(full_key) == key_hash


# =========================================================================
# Tests Métier : Création et Authentification Utilisateur
# =========================================================================

def test_create_user_with_org(memory_db):
    user, org, membership = create_user_with_org(
        session=memory_db,
        email="ingenieur@hydro-saas.com",
        password="MySecretPassword123",
        full_name="Abdelhakim Kellouche",
        org_name="Bureau Hydraulique National",
        role="owner",
    )

    assert user.id is not None
    assert user.email == "ingenieur@hydro-saas.com"
    assert user.full_name == "Abdelhakim Kellouche"
    assert org.name == "Bureau Hydraulique National"
    assert org.slug.startswith("bureau-hydraulique-national")
    assert membership.user_id == user.id
    assert membership.org_id == org.id
    assert membership.role == "owner"


def test_create_user_duplicate_email(memory_db):
    create_user_with_org(
        session=memory_db,
        email="duplicate@hydro-saas.com",
        password="Password123",
    )
    with pytest.raises(ValueError, match="existe déjà"):
        create_user_with_org(
            session=memory_db,
            email="duplicate@hydro-saas.com",
            password="OtherPassword123",
        )


def test_authenticate_user(memory_db):
    create_user_with_org(
        session=memory_db,
        email="auth_test@hydro-saas.com",
        password="ValidPassword123",
        full_name="User Auth",
    )

    # Bon mot de passe
    user = authenticate_user(memory_db, "auth_test@hydro-saas.com", "ValidPassword123")
    assert user is not None
    assert user.email == "auth_test@hydro-saas.com"

    # Mauvais mot de passe
    assert authenticate_user(memory_db, "auth_test@hydro-saas.com", "WrongPwd") is None

    # Email inconnu
    assert authenticate_user(memory_db, "unknown@hydro-saas.com", "ValidPassword123") is None

    # Utilisateur inactif
    user.is_active = False
    memory_db.commit()
    assert authenticate_user(memory_db, "auth_test@hydro-saas.com", "ValidPassword123") is None


def test_authenticate_api_key(memory_db):
    _, org, _ = create_user_with_org(
        session=memory_db,
        email="api_test@hydro-saas.com",
        password="Password123",
        org_name="API Org",
    )

    full_key, prefix, key_hash = generate_api_key("hp_live")
    api_key_obj = ApiKey(
        org_id=org.id,
        key_hash=key_hash,
        prefix=prefix,
        name="Test CI Key",
        scopes="read,write",
    )
    memory_db.add(api_key_obj)
    memory_db.commit()

    # Authentification avec la clé valide
    res = authenticate_api_key(memory_db, full_key)
    assert res is not None
    k, o = res
    assert k.id == api_key_obj.id
    assert o.id == org.id

    # Clé invalide
    assert authenticate_api_key(memory_db, "hp_live_invalidkey1234567890") is None
    assert authenticate_api_key(memory_db, "invalid_prefix") is None


# =========================================================================
# Tests Intégration Flask : Routes HTTP /login, /register, /logout, /api/auth/me
# =========================================================================

def test_http_login_page_renders(test_client):
    client, _ = test_client
    res = client.get("/login")
    assert res.status_code == 200
    assert b"HydroPilot" in res.data
    assert b"Se connecter" in res.data


def test_http_register_and_login_flow(test_client):
    client, session_factory = test_client

    # 1. Enregistrement d'un nouvel utilisateur
    reg_res = client.post("/register", data={
        "full_name": "Dr Ingénieur",
        "org_name": "Société des Eaux",
        "email": "dr.ingenieur@eaux.com",
        "password": "Password123!",
        "password_confirm": "Password123!",
    }, follow_redirects=True)

    assert reg_res.status_code == 200

    # 2. Vérification que l'utilisateur est maintenant connecté via /api/auth/me
    me_res = client.get("/api/auth/me")
    assert me_res.status_code == 200
    data = me_res.get_json()
    assert data["email"] == "dr.ingenieur@eaux.com"
    assert data["full_name"] == "Dr Ingénieur"
    assert len(data["memberships"]) == 1
    assert data["memberships"][0]["role"] == "owner"

    # 3. Déconnexion
    logout_res = client.get("/logout", follow_redirects=True)
    assert logout_res.status_code == 200

    # 4. Requête non authentifiée sur /api/auth/me -> redirection login (302)
    unauth_res = client.get("/api/auth/me")
    assert unauth_res.status_code == 302
    assert "/login" in unauth_res.headers.get("Location", "")

    # 5. Reconnexion via POST /login
    login_res = client.post("/login", data={
        "email": "dr.ingenieur@eaux.com",
        "password": "Password123!",
    }, follow_redirects=True)
    assert login_res.status_code == 200

    # Vérification que la session est de nouveau active
    me_res2 = client.get("/api/auth/me")
    assert me_res2.status_code == 200


def test_http_login_invalid_credentials(test_client):
    client, _ = test_client
    res = client.post("/login", data={
        "email": "nonexistent@hydro.com",
        "password": "badpassword",
    })
    assert res.status_code == 401
    assert "incorrect" in res.data.decode("utf-8").lower()


def test_http_register_password_mismatch(test_client):
    client, _ = test_client
    res = client.post("/register", data={
        "full_name": "Test",
        "email": "mismatch@hydro.com",
        "password": "Password123",
        "password_confirm": "DifferentPassword456",
    })
    assert res.status_code == 400
    assert "correspondent pas" in res.data.decode("utf-8").lower()


def test_http_register_duplicate_email(test_client):
    """Vérifie l'impossibilité stricte de créer deux comptes avec la même adresse email (y compris insensible à la casse)."""
    client, _ = test_client

    # 1. Première inscription réussie
    res1 = client.post("/register", data={
        "full_name": "Ingénieur Premier",
        "org_name": "BET Premier",
        "email": "unique@hydro-algerie.dz",
        "password": "Password123!",
        "password_confirm": "Password123!",
    }, follow_redirects=True)
    assert res1.status_code == 200

    # Déconnexion pour tenter une nouvelle inscription
    client.get("/logout", follow_redirects=True)

    # 2. Tentative avec exactement le même email
    res2 = client.post("/register", data={
        "full_name": "Ingénieur Imposteur",
        "org_name": "Autre BET",
        "email": "unique@hydro-algerie.dz",
        "password": "Password123!",
        "password_confirm": "Password123!",
    })
    assert res2.status_code == 400
    assert "existe déjà" in res2.data.decode("utf-8").lower()

    # 3. Tentative avec variante en majuscules (insensibilité à la casse)
    res3 = client.post("/register", data={
        "full_name": "Ingénieur Majuscule",
        "org_name": "Autre BET 2",
        "email": "UNIQUE@HYDRO-ALGERIE.DZ",
        "password": "Password123!",
        "password_confirm": "Password123!",
    })
    assert res3.status_code == 400
    assert "existe déjà" in res3.data.decode("utf-8").lower()


def test_http_profile_update_and_org_rename(test_client):
    """Vérifie la correction d'erreurs de saisie (ex: Universoté -> Université) via la page Profil."""
    client, session_factory = test_client

    # 1. Inscription avec une faute de frappe intentionnelle
    reg = client.post("/register", data={
        "full_name": "Hakim K",
        "org_name": "Universoté de Constantine",
        "email": "hakim@universite.dz",
        "password": "Password123!",
        "password_confirm": "Password123!",
    }, follow_redirects=True)
    assert reg.status_code == 200

    # 2. Accès à la page de profil
    res_get = client.get("/profile")
    assert res_get.status_code == 200
    assert "Universoté de Constantine" in res_get.data.decode("utf-8")

    # 3. Correction de la faute de frappe
    res_post = client.post("/profile", data={
        "full_name": "Ing. Abdelhakim K.",
        "org_name": "Université de Constantine",
        "email": "hakim@universite.dz",
        "password": "",
        "password_confirm": "",
    }, follow_redirects=True)
    assert res_post.status_code == 200
    assert "Université de Constantine" in res_post.data.decode("utf-8")
    assert "mis à jour avec succès" in res_post.data.decode("utf-8")

    # 4. Vérification en base de données
    with session_factory() as session:
        user = session.execute(select(User).where(User.email == "hakim@universite.dz")).scalar_one()
        assert user.full_name == "Ing. Abdelhakim K."
        org = user.memberships[0].organization
        assert org.name == "Université de Constantine"

