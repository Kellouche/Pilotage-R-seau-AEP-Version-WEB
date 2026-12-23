"""
Tests d'intégration de bout en bout des parcours utilisateurs et des liens de navigation.
Valide tous les flux du visiteur public et de l'utilisateur connecté :
- Navbar publique (Accueil, Objectifs Métier, Tarifs, Sécurité Multi-Tenant, Connexion, Démo 14j)
- Présence physique des ancres cibles (#objectifs, #securite)
- Parcours d'inscription Démo -> Notice de vérification avec bouton d'activation 1-clic
- Activation de compte -> Connexion automatique -> Redirection vers /projects
- Accès aux pages applicatives (Projets, Simulation, Dashboard, Rapport, Licence & Bon de commande)
"""

import re
import pytest
from hydropilot import create_app
from core.database import init_db, get_db_session
from core.models import User, Organization
from core.auth import create_user_with_org


@pytest.fixture
def web_client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_web_flow.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("FLASK_ENV", "testing")
    app = create_app("testing")
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False
    init_db()
    with app.test_client() as client:
        yield client


def test_landing_page_navigation_links(web_client):
    """Vérifie que la vitrine publique contient tous les liens et que leurs ancres existent."""
    resp = web_client.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    # 1. Vérification des liens de la barre de navigation (tous restent sur la même page via ancres fluides)
    assert 'href="#objectifs"' in html, "Lien Objectifs Métier manquant"
    assert 'href="#tarifs"' in html, "Lien Tarifs & Offres doit pointer vers l'ancre #tarifs sur la même page"
    assert 'href="#securite"' in html, "Lien Sécurité Multi-Tenant manquant"
    assert 'href="/login"' in html, "Bouton Connexion manquant"
    assert 'plan=trial' in html, "Bouton Démo / Inscription manquant"

    # 2. Vérification que les ancres correspondantes existent physiquement dans la page
    assert 'id="objectifs"' in html, "Section #objectifs introuvable dans landing.html"
    assert 'id="tarifs"' in html, "Section #tarifs introuvable dans landing.html"
    assert 'id="securite"' in html, "Section #securite introuvable dans landing.html"


def test_pricing_page_public_navigation(web_client):
    """Vérifie que la route /pricing redirige de manière fluide vers la section #tarifs de l'accueil pour un visiteur anonyme."""
    resp = web_client.get("/pricing", follow_redirects=True)
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    # Doit contenir la landing avec la section des tarifs
    assert 'id="tarifs"' in html
    assert 'id="objectifs"' in html
    assert "Connexion" in html


def test_demo_registration_and_instant_activation_flow(web_client):
    """Parcours complet : Inscription Démo 14j -> Notice avec bouton 1-clic -> Activation -> /projects."""
    test_email = "directeur.demo@regie-alger.dz"

    # 1. Page d'inscription Démo
    resp_reg_page = web_client.get("/register?plan=trial")
    assert resp_reg_page.status_code == 200
    assert "Version Démo (14 jours" in resp_reg_page.get_data(as_text=True)

    # 2. Soumission du formulaire d'inscription
    resp_submit = web_client.post(
        "/register",
        data={
            "full_name": "Directeur Exploitation",
            "email": test_email,
            "org_name": "Régie des Eaux d'Alger",
            "org_type": "exploitation",
            "plan": "trial",
            "password": "PasswordSecure123!",
            "password_confirm": "PasswordSecure123!",
        },
        follow_redirects=True,
    )
    assert resp_submit.status_code == 200
    notice_html = resp_submit.get_data(as_text=True)

    # 3. La page verify-notice doit contenir le bouton d'activation immédiate en mode dev/demo
    assert test_email in notice_html
    assert "Activer immédiatement mon compte" in notice_html

    # Extraire le lien d'activation avec regex
    match = re.search(r'href="([^"]*verify-email[^"]*)"', notice_html)
    assert match is not None, "Lien d'activation immédiate non trouvé sur verify_notice.html"
    activate_link = match.group(1)

    # 4. Clic sur le lien d'activation immédiate
    resp_activate = web_client.get(activate_link, follow_redirects=True)
    assert resp_activate.status_code == 200
    projects_html = resp_activate.get_data(as_text=True)

    # 5. L'utilisateur est connecté et arrive sur son espace /projects
    assert "Projets existants" in projects_html or "Projets" in projects_html
    assert "Démo (" in projects_html


def test_logged_in_navigation_and_features(web_client):
    """Vérifie la navigation et l'accès aux pages clés pour l'utilisateur connecté."""
    test_email = "directeur.demo@regie-alger.dz"

    # Création et activation de l'utilisateur
    web_client.post(
        "/register",
        data={
            "full_name": "Directeur Exploitation",
            "email": test_email,
            "org_name": "Régie des Eaux d'Alger",
            "org_type": "exploitation",
            "plan": "trial",
            "password": "PasswordSecure123!",
            "password_confirm": "PasswordSecure123!",
        },
        follow_redirects=True,
    )

    notice_html = web_client.get(f"/verify-notice?email={test_email}").get_data(as_text=True)
    match = re.search(r'href="([^"]*verify-email[^"]*)"', notice_html)
    assert match is not None
    web_client.get(match.group(1), follow_redirects=True)

    # Accès à la gestion des licences & bons de commande
    resp_lic = web_client.get("/organization/license")
    assert resp_lic.status_code == 200
    assert "bon de commande" in resp_lic.get_data(as_text=True).lower()

    # Accès aux paramètres de profil
    resp_prof = web_client.get("/profile/settings")
    assert resp_prof.status_code == 200
    assert "Directeur Exploitation" in resp_prof.get_data(as_text=True)

    # Accès à la simulation
    resp_sim = web_client.get("/simulation")
    assert resp_sim.status_code == 200


def test_application_visualizer_and_admin_pages(web_client, monkeypatch):
    """Vérifie l'accès sans erreur 500 à tous les viewers et à la console admin SuperAdmin."""
    # Créer un compte SuperAdmin
    with get_db_session() as session:
        user_admin, org_admin, _ = create_user_with_org(
            session=session,
            email="superadmin@hydropilot.dz",
            password="AdminPassword123!",
            full_name="Super Administrateur",
            org_name="HydroPilot Direction",
            role="super_admin",
            billing_plan="exploitation",
            is_active=True,
            email_verified=True,
        )
        user_admin.is_superadmin = True
        slug_admin = str(org_admin.slug)
        session.commit()

    monkeypatch.setitem(web_client.application.config, 'ORG_PROJETS_LOCAUX', slug_admin)

    # Connexion en superadmin
    web_client.post(
        "/login",
        data={"email": "superadmin@hydropilot.dz", "password": "AdminPassword123!"},
        follow_redirects=True,
    )

    # Console d'administration des licences (gabarit layouts/admin.html)
    resp_admin = web_client.get("/admin/licenses")
    assert resp_admin.status_code == 200
    assert "Administration des licences B2B" in resp_admin.get_data(as_text=True)

    # Page Collaborateurs
    resp_collab = web_client.get("/organization/collaborators")
    assert resp_collab.status_code == 200
    assert "Collaborateurs" in resp_collab.get_data(as_text=True)

    # Pages d'analyse du projet de référence "Test"
    # Les deux anciens tableaux de bord sont fusionnés dans la page de résultats (phase 6a).
    for ancienne in ["/dashboard/Test", "/project_dashboard/Test"]:
        resp = web_client.get(ancienne)
        assert resp.status_code == 302, f"{ancienne} devrait rediriger : status {resp.status_code}"
        assert resp.headers["Location"].endswith("/simulation/Test/resultats")

    for route in [
        "/simulation/Test/resultats",
        "/report/Test",
        "/outputs/Test",
        "/report_text/Test",
        "/simulation/Test",
    ]:
        resp = web_client.get(route)
        assert resp.status_code == 200, f"Erreur sur la route {route}: status {resp.status_code}"

