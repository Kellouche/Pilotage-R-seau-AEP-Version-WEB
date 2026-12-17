"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-17
Date de modification : 2026-12-17
Objet : Atelier de simulation et page de résultats distincte (/simulation/<projet>/resultats) :
        rendu des deux vues pour l'organisation propriétaire, 404 discret (ADR 0002) pour une
        autre organisation ou un projet inconnu.
"""

import pytest

from core.auth import create_user_with_org
from core.database import get_db_session, init_db
from core.models import Project
from hydropilot import create_app

MOT_DE_PASSE = "MotDePasseTest123!"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test_resultats.db'}")
    monkeypatch.setenv("FLASK_ENV", "testing")
    app = create_app("testing")
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False
    init_db()
    with get_db_session() as session:
        _, org_a, _ = create_user_with_org(
            session=session, email="ingenieur.a@regie-eaux.test", password=MOT_DE_PASSE,
            full_name="Ingénieur A", org_name="Régie autonome des eaux A",
        )
        create_user_with_org(
            session=session, email="ingenieur.b@regie-eaux.test", password=MOT_DE_PASSE,
            full_name="Ingénieur B", org_name="Régie autonome des eaux B",
        )
        session.add(Project(
            org_id=org_a.id, slug="reseau-a", name="Réseau A",
            nodes_count=12, pipes_count=15, tanks_count=1, pumps_count=2,
        ))
        session.commit()
    with app.test_client() as test_client:
        yield test_client


def _connecter(client, email):
    client.post("/login", data={"email": email, "password": MOT_DE_PASSE}, follow_redirects=True)


def test_atelier_et_resultats_pour_le_proprietaire(client):
    _connecter(client, "ingenieur.a@regie-eaux.test")

    atelier = client.get("/simulation/reseau-a")
    assert atelier.status_code == 200
    page = atelier.get_data(as_text=True)
    assert 'data-vue="atelier"' in page
    assert "Réseau A" in page
    assert "12 nœuds" in page and "15 conduites" in page
    assert "/simulation/reseau-a/resultats" in page

    resultats = client.get("/simulation/reseau-a/resultats")
    assert resultats.status_code == 200
    page = resultats.get_data(as_text=True)
    assert 'data-vue="resultats"' in page
    assert "Analyse détaillée" in page
    assert "Retour à l&#39;atelier" in page or "Retour à l'atelier" in page


@pytest.mark.parametrize("route", ["/simulation/reseau-a", "/simulation/reseau-a/resultats"])
def test_autre_organisation_recoit_404(client, route):
    _connecter(client, "ingenieur.b@regie-eaux.test")
    assert client.get(route).status_code == 404


@pytest.mark.parametrize("route", ["/simulation/inconnu", "/simulation/inconnu/resultats"])
def test_projet_inconnu_recoit_404(client, route):
    _connecter(client, "ingenieur.a@regie-eaux.test")
    assert client.get(route).status_code == 404
