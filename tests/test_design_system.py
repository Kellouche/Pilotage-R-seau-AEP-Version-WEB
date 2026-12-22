"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-17
Date de modification : 2026-12-17
Objet : Tests du design system (phase 0 de la refonte UI) : référentiel /design réservé aux
        environnements de développement et de test, ressources hébergées localement servies,
        absence de couleur en dur hors des tokens.
"""

import re
from pathlib import Path

import pytest

from hydropilot import create_app

RACINE = Path(__file__).resolve().parent.parent

RESSOURCES_LOCALES = [
    "vendor/bootstrap-5.3.9/css/bootstrap.min.css",
    "vendor/bootstrap-5.3.9/js/bootstrap.bundle.min.js",
    "vendor/fontawesome-6.7.2/css/all.min.css",
    "vendor/fontawesome-6.7.2/webfonts/fa-solid-900.woff2",
    "vendor/chartjs-4.4.1/chart.umd.min.js",
    "vendor/jspdf-2.5.1/jspdf.umd.min.js",
    "vendor/inter-5.3.2/inter-latin-wght-normal.woff2",
    "css/hp/fonts.css",
    "css/hp/tokens.css",
    "css/hp/bootstrap-theme.css",
    "css/hp/components.css",
    "js/hp-charts.js",
]


@pytest.fixture
def app_test():
    app = create_app("testing")
    ancien = app.config.get("AUTH_REQUIRED", True)
    app.config["AUTH_REQUIRED"] = False  # transitoire : retiré en tâche S3
    try:
        yield app
    finally:
        app.config["AUTH_REQUIRED"] = ancien


def test_design_accessible_en_test(app_test):
    reponse = app_test.test_client().get("/design")
    assert reponse.status_code == 200
    html = reponse.get_data(as_text=True)
    assert "Design system HydroPilot" in html
    assert "noindex" in html


@pytest.mark.parametrize("environnement", ["production", "staging"])
def test_design_masque_hors_developpement(app_test, environnement):
    app_test.config["ENVIRONMENT"] = environnement
    assert app_test.test_client().get("/design").status_code == 404


def test_design_sans_cdn(app_test):
    html = app_test.test_client().get("/design").get_data(as_text=True)
    assert "cdn.jsdelivr" not in html
    assert "cdnjs.cloudflare" not in html
    assert "fonts.googleapis" not in html


@pytest.mark.parametrize("chemin", RESSOURCES_LOCALES)
def test_ressources_locales_servies(app_test, chemin):
    reponse = app_test.test_client().get(f"/static/{chemin}")
    assert reponse.status_code == 200
    assert len(reponse.data) > 0
    reponse.close()


def test_licences_des_bibliotheques_presentes():
    vendor = RACINE / "static" / "vendor"
    for dossier in vendor.iterdir():
        if dossier.is_dir():
            assert any(f.name.upper().startswith("LICENSE") for f in dossier.iterdir()), dossier.name


def test_couleurs_uniquement_dans_les_tokens():
    """Les couleurs hexadécimales du design system ne vivent que dans tokens.css (et le thème Bootstrap)."""
    hexa = re.compile(r"#[0-9a-fA-F]{3,8}\b")
    autorises = {"tokens.css", "bootstrap-theme.css"}
    for fichier in (RACINE / "static" / "css" / "hp").glob("*.css"):
        if fichier.name in autorises:
            continue
        assert not hexa.findall(fichier.read_text(encoding="utf-8")), fichier.name
    for gabarit in [RACINE / "templates" / "design" / "styleguide.html",
                    *(RACINE / "templates" / "partials").glob("_hp_*.html")]:
        contenu = gabarit.read_text(encoding="utf-8")
        assert not hexa.findall(contenu), gabarit.name
        assert "<style" not in contenu, gabarit.name
        assert 'style="' not in contenu, gabarit.name
