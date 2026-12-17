import pytest
from datetime import datetime, timezone, timedelta
from app import create_app
from core.database import get_db_session
from core.models import User, Organization, Membership
from core.auth import create_user_with_org


@pytest.fixture
def app():
    app = create_app('testing')
    return app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def tenant_owner_user(app):
    """Utilisateur client classique (Directeur/Owner d'une régie ou BET, non superadmin plateforme)."""
    with get_db_session() as session:
        now = datetime.now(timezone.utc)
        suffix = now.strftime("%H%M%S%f")
        email = f"director_{suffix}@ade.dz"
        password = "Password123!"

        user, org, _ = create_user_with_org(
            session=session,
            email=email,
            password=password,
            full_name="Directeur Exploitation ADE",
            org_name=f"ADE Unité {suffix}",
            role="owner",
            billing_plan="trial",
        )
        assert user.is_superadmin is False
        return user.id, org.id, email, password


@pytest.fixture
def platform_superadmin_user(app):
    """Opérateur plateforme (SuperAdmin SaaS, is_superadmin=True)."""
    with get_db_session() as session:
        now = datetime.now(timezone.utc)
        suffix = now.strftime("%H%M%S%f")
        email = f"operator_{suffix}@hydropilot.internal"
        password = "AdminPassword123!"

        user, org, _ = create_user_with_org(
            session=session,
            email=email,
            password=password,
            full_name="Éditeur Plateforme",
            org_name=f"HydroPilot Core {suffix}",
            role="owner",
            billing_plan="entreprise",
        )
        user.is_superadmin = True
        session.commit()
        return user.id, org.id, email, password


def test_invisibility_rule_for_tenant_owner(client, tenant_owner_user):
    """
    Un directeur de régie (même 'owner' de son organisation) N'A PAS accès
    au tableau de bord des abonnés de l'éditeur et reçoit un 404 strict (invisibilité).
    """
    user_id, org_id, email, password = tenant_owner_user

    # Connexion du directeur client
    login_resp = client.post("/login", data={"email": email, "password": password})
    assert login_resp.status_code in (200, 302)

    # Tentative d'accès à la liste des abonnés -> 404
    resp = client.get("/admin/subscribers")
    assert resp.status_code == 404

    # Tentative de prolongation d'essai -> 404
    resp_ext = client.post(f"/admin/subscribers/{org_id}/extend-trial", data={"days": 14})
    assert resp_ext.status_code == 404

    # Tentative de changement de plan -> 404
    resp_plan = client.post(f"/admin/subscribers/{org_id}/change-plan", data={"plan": "bet"})
    assert resp_plan.status_code == 404


def test_superadmin_subscriber_dashboard(client, platform_superadmin_user, tenant_owner_user):
    """
    Le SuperAdmin plateforme accède au tableau de bord des abonnés, voit la liste,
    les KPIs et peut filtrer.
    """
    sa_id, sa_org_id, sa_email, sa_password = platform_superadmin_user
    client_id, client_org_id, client_email, _ = tenant_owner_user

    # Connexion du superadmin
    login_resp = client.post("/login", data={"email": sa_email, "password": sa_password})
    assert login_resp.status_code in (200, 302)

    # Accès à la console des abonnés
    resp = client.get("/admin/subscribers")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert "console opérateur saas" in html.lower()
    assert "parc des abonnés" in html.lower() or "abonnés" in html.lower()
    assert client_email in html

    # Test filtrage par recherche
    resp_search = client.get(f"/admin/subscribers?q={client_email}")
    assert resp_search.status_code == 200
    assert client_email in resp_search.data.decode("utf-8")


def test_superadmin_extend_trial(client, platform_superadmin_user, tenant_owner_user):
    """
    Le SuperAdmin peut prolonger l'essai d'un abonné de 14 jours en 1 clic.
    """
    sa_id, sa_org_id, sa_email, sa_password = platform_superadmin_user
    client_id, client_org_id, client_email, _ = tenant_owner_user

    # Connexion superadmin
    client.post("/login", data={"email": sa_email, "password": sa_password})

    # Prolongation de 14 jours
    resp = client.post(f"/admin/subscribers/{client_org_id}/extend-trial", data={"days": 14}, follow_redirects=True)
    assert resp.status_code == 200
    assert "prolongée de 14 jours avec succès" in resp.data.decode("utf-8")

    # Vérification en base
    with get_db_session() as session:
        org = session.get(Organization, client_org_id)
        assert org.billing_status == "trial"
        assert org.license_valid_until is not None
        valid_until = org.license_valid_until
        if valid_until.tzinfo is None:
            valid_until = valid_until.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        assert valid_until > now + timedelta(days=10)


def test_superadmin_change_plan_and_toggle(client, platform_superadmin_user, tenant_owner_user):
    """
    Le SuperAdmin peut modifier la formule d'un abonné (ex: passer en BET actif)
    et suspendre/réactiver l'organisation.
    """
    sa_id, sa_org_id, sa_email, sa_password = platform_superadmin_user
    client_id, client_org_id, client_email, _ = tenant_owner_user

    # Connexion superadmin
    client.post("/login", data={"email": sa_email, "password": sa_password})

    # Changement de formule -> BET actif 12 mois
    resp = client.post(
        f"/admin/subscribers/{client_org_id}/change-plan",
        data={"plan": "bet", "status": "active", "duration_months": 12},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert "mise à jour vers BET" in resp.data.decode("utf-8")

    with get_db_session() as session:
        org = session.get(Organization, client_org_id)
        assert org.billing_plan == "bet"
        assert org.billing_status == "active"
        assert org.license_valid_until is not None

    # Suspension de l'abonné
    resp_suspend = client.post(f"/admin/subscribers/{client_org_id}/toggle-status", follow_redirects=True)
    assert resp_suspend.status_code == 200
    assert "suspendue temporairement" in resp_suspend.data.decode("utf-8")

    with get_db_session() as session:
        org = session.get(Organization, client_org_id)
        assert org.billing_status == "suspended"

    # Réactivation de l'abonné
    resp_reactivate = client.post(f"/admin/subscribers/{client_org_id}/toggle-status", follow_redirects=True)
    assert resp_reactivate.status_code == 200
    assert "réactivée avec succès" in resp_reactivate.data.decode("utf-8")

    with get_db_session() as session:
        org = session.get(Organization, client_org_id)
        assert org.billing_status == "active"
