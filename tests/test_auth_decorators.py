"""
Tests unitaires et d'isolation multi-tenant pour Phase 1.4 : Décorateurs de cloisonnement et RBAC.
Vérifie la règle d'or du SaaS : Tenant B reçoit 404 sur les projets de Tenant A.
"""

import pytest
from flask import Flask, jsonify, g
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from core.models import Base, User, Organization, Membership, Project, ApiKey
from core.auth import create_user_with_org, generate_api_key
from core.auth_decorators import (
    has_sufficient_role,
    require_auth,
    require_org_member,
    require_project_access,
)
from hydropilot import create_app


@pytest.fixture
def multi_tenant_app(monkeypatch, tmp_path):
    """Application Flask de test avec deux tenants distincts et des routes décorées."""
    db_file = tmp_path / "test_multitenant.db"
    db_url = f"sqlite:///{db_file}"

    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-isolation-testing-12345")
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
    ancien_acces = app.config.get("AUTH_REQUIRED", True)
    app.config["AUTH_REQUIRED"] = False  # transitoire : retiré en tâche S3

    # Enregistrer des routes de test décorées pour vérifier le cloisonnement
    @app.route("/test/secured_data")
    @require_auth
    def secured_data():
        return jsonify({
            "success": True,
            "actor_type": type(g.actor).__name__,
            "org_name": g.current_org.name if g.current_org else None,
            "role": g.current_role,
        })

    @app.route("/test/admin_only")
    @require_org_member(min_role="admin")
    def admin_only():
        return jsonify({"success": True, "admin": True})

    @app.route("/test/project/<project_id>/view")
    @require_project_access(min_role="viewer")
    def view_project(project_id):
        return jsonify({
            "success": True,
            "project_name": g.project.name if g.project else project_id,
            "org_id": g.current_org.id if g.current_org else None,
        })

    @app.route("/test/project/<project_id>/simulate", methods=["POST"])
    @require_project_access(min_role="engineer")
    def simulate_project(project_id):
        return jsonify({
            "success": True,
            "simulation_started": True,
            "project_id": project_id,
        })

    # Initialisation de deux organisations concurrentes (Tenant A et Tenant B)
    with session_factory() as session:
        # Tenant A (Société des Eaux du Nord)
        user_a, org_a, _ = create_user_with_org(
            session=session,
            email="ingenieur@eaux-nord.fr",
            password="PasswordNord123!",
            full_name="Jean Dupont",
            org_name="Eaux du Nord",
            role="owner",
        )
        # Utilisateur viewer dans Tenant A
        user_a_viewer = User(
            email="viewer@eaux-nord.fr",
            password_hash="fakehash",
            full_name="Stagiaire Nord",
        )
        session.add(user_a_viewer)
        session.flush()
        mem_a_viewer = Membership(org_id=org_a.id, user_id=user_a_viewer.id, role="viewer")
        session.add(mem_a_viewer)

        # Clé API pour Tenant A
        full_key_a, prefix_a, hash_a = generate_api_key("hp_live")
        api_key_a = ApiKey(org_id=org_a.id, key_hash=hash_a, prefix=prefix_a, name="CI Key A", scopes="read,write")
        session.add(api_key_a)

        # Projet privé appartenant à Tenant A
        project_a = Project(
            org_id=org_a.id,
            slug="reseau-lille-centre",
            name="Réseau Lille Centre",
            created_by_id=user_a.id,
        )
        session.add(project_a)

        # Tenant B (Régie des Eaux du Sud)
        user_b, org_b, _ = create_user_with_org(
            session=session,
            email="ingenieur@eaux-sud.fr",
            password="PasswordSud123!",
            full_name="Alice Martin",
            org_name="Eaux du Sud",
            role="owner",
        )
        # Clé API pour Tenant B
        full_key_b, prefix_b, hash_b = generate_api_key("hp_live")
        api_key_b = ApiKey(org_id=org_b.id, key_hash=hash_b, prefix=prefix_b, name="CI Key B", scopes="read,write")
        session.add(api_key_b)

        # Projet privé appartenant à Tenant B
        project_b = Project(
            org_id=org_b.id,
            slug="reseau-marseille-est",
            name="Réseau Marseille Est",
            created_by_id=user_b.id,
        )
        session.add(project_b)

        session.commit()

        context = {
            "org_a": org_a,
            "user_a": user_a,
            "user_a_viewer": user_a_viewer,
            "project_a": project_a,
            "api_key_a_token": full_key_a,
            "org_b": org_b,
            "user_b": user_b,
            "project_b": project_b,
            "api_key_b_token": full_key_b,
        }

    try:
        with app.test_client() as client:
            yield client, context, session_factory
    finally:
        app.config["AUTH_REQUIRED"] = ancien_acces


# =========================================================================
# Tests Unitaires : Hiérarchie des rôles
# =========================================================================

def test_has_sufficient_role():
    assert has_sufficient_role("owner", "viewer") is True
    assert has_sufficient_role("owner", "admin") is True
    assert has_sufficient_role("admin", "engineer") is True
    assert has_sufficient_role("engineer", "viewer") is True
    assert has_sufficient_role("viewer", "viewer") is True

    # Rôles inférieurs
    assert has_sufficient_role("viewer", "engineer") is False
    assert has_sufficient_role("engineer", "admin") is False
    assert has_sufficient_role("admin", "owner") is False
    assert has_sufficient_role(None, "viewer") is False


# =========================================================================
# Tests Décorateur @require_auth
# =========================================================================

def test_require_auth_anonymous_redirects(multi_tenant_app):
    client, _, _ = multi_tenant_app
    # Requête navigateur standard -> Redirection 302 vers /login
    res_html = client.get("/test/secured_data")
    assert res_html.status_code == 302
    assert "/login" in res_html.headers.get("Location", "")

    # Requête API / AJAX (Accept: application/json) -> 401 Non Authentifié
    res_json = client.get("/test/secured_data", headers={"Accept": "application/json"})
    assert res_json.status_code == 401
    assert "Non authentifié" in res_json.get_json()["error"]


def test_require_auth_with_api_key(multi_tenant_app):
    client, ctx, _ = multi_tenant_app
    headers = {"Authorization": f"Bearer {ctx['api_key_a_token']}"}
    res = client.get("/test/secured_data", headers=headers)
    assert res.status_code == 200
    data = res.get_json()
    assert data["success"] is True
    assert data["actor_type"] == "ApiKey"
    assert data["org_name"] == "Eaux du Nord"


# =========================================================================
# Tests de Cloisonnement Multi-Tenant & Règle d'or (Isolation Tenant B -> A)
# =========================================================================

def test_tenant_a_can_view_own_project(multi_tenant_app):
    """Tenant A consulte son propre projet -> Succès 200."""
    client, ctx, _ = multi_tenant_app
    headers = {"Authorization": f"Bearer {ctx['api_key_a_token']}"}
    res = client.get(f"/test/project/{ctx['project_a'].id}/view", headers=headers)
    assert res.status_code == 200
    data = res.get_json()
    assert data["project_name"] == "Réseau Lille Centre"


def test_tenant_b_receives_404_on_tenant_a_project(multi_tenant_app):
    """
    RÈGLE D'OR DE CLOISONNEMENT :
    Tenant B tente d'accéder au projet de Tenant A -> Retourne impérativement 404 (non 403),
    afin de ne divulguer aucune existence de ressource inter-tenant.
    """
    client, ctx, _ = multi_tenant_app
    headers = {"Authorization": f"Bearer {ctx['api_key_b_token']}"}

    # Tentative d'accès par ID
    res = client.get(f"/test/project/{ctx['project_a'].id}/view", headers=headers)
    assert res.status_code == 404
    assert "introuvable" in res.get_json()["error"].lower()

    # Tentative d'accès par slug
    res_slug = client.get(f"/test/project/{ctx['project_a'].slug}/view", headers=headers)
    assert res_slug.status_code == 404


def test_rbac_insufficient_privileges_blocked(multi_tenant_app):
    """Un utilisateur avec rôle 'viewer' ne peut pas lancer de simulation (exige 'engineer') -> 403."""
    client, ctx, _ = multi_tenant_app

    # Test via session Flask connectée avec compte viewer
    with client.session_transaction() as sess:
        sess["_user_id"] = ctx["user_a_viewer"].id

    res = client.post(
        f"/test/project/{ctx['project_a'].id}/simulate",
        headers={"Accept": "application/json"},
    )
    assert res.status_code == 403
    assert "Droits insuffisants" in res.get_json()["error"]
