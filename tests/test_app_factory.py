"""
Tests unitaires pour l'Application Factory et les Blueprints (hydropilot/create_app).
"""

import pytest
from flask import Flask

from hydropilot import create_app
from web_core import ALL_BLUEPRINTS


def test_create_app_default():
    """Vérifie la création par défaut de l'application avec ses 9 blueprints."""
    app = create_app()
    assert isinstance(app, Flask)
    assert app.name == "hydropilot"

    expected_blueprints = {
        "misc", "projects", "simulation", "workflow", "report",
        "outputs", "network", "export", "units"
    }
    registered = set(app.blueprints.keys())
    assert expected_blueprints.issubset(registered)


def test_create_app_testing_config():
    """Vérifie la création en environnement de test."""
    app = create_app("testing")
    assert app.config["TESTING"] is True
    assert app.config["DEBUG"] is False


@pytest.fixture
def app_non_verrouillee():
    app = create_app("testing")
    ancien = app.config.get("AUTH_REQUIRED", True)
    app.config["AUTH_REQUIRED"] = False  # transitoire : retiré en tâche S3
    try:
        yield app
    finally:
        app.config["AUTH_REQUIRED"] = ancien


def test_app_core_routes(app_non_verrouillee):
    """Vérifie la disponibilité des routes principales via le client de test."""
    app = app_non_verrouillee
    client = app.test_client()

    # Route d'accueil (misc)
    res_index = client.get("/")
    assert res_index.status_code == 200
    assert "utf-8" in res_index.headers.get("Content-Type", "").lower()

    # Favicon (misc)
    res_fav = client.get("/favicon.ico")
    assert res_fav.status_code == 204

    # Liste des projets (projects)
    res_projects = client.get("/projects_list")
    assert res_projects.status_code == 200
    assert res_projects.is_json
    assert "projects" in res_projects.get_json()

    # Styles d'export (export)
    res_styles = client.get("/get_export_styles")
    assert res_styles.status_code == 200
    assert res_styles.is_json
    assert res_styles.get_json().get("success") is True


def test_legacy_endpoint_aliases():
    """Vérifie que les alias d'endpoints pour url_for fonctionnent."""
    app = create_app("testing")
    with app.test_request_context():
        from flask import url_for
        # Vérifie que les deux syntaxes (avec et sans préfixe de blueprint) fonctionnent
        assert url_for("dashboard", project_id="test") == "/dashboard/test"
        assert url_for("report.dashboard", project_id="test") == "/dashboard/test"
        assert url_for("index") == "/"
        assert url_for("misc.index") == "/"
