#!/usr/bin/env python3
"""
Test browser automatisé (simulation navigateur) pour HydroPilot Web Dashboard.
Vérifie :
  - Accès à la page d'accueil
  - Navigation vers la liste des projets
  - Accès au projet SC2026-Base
  - Export CSV via l'interface graphique
  - Vérification du contenu du fichier CSV téléchargé
"""

import sys
import os
import json
from pathlib import Path

import pytest

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import app

PROJECT_ID = "SC2026-Base"
CSV_STEM = "pressure_time_series"


@pytest.fixture(autouse=True)
def _connexion(connecter, monkeypatch):
    """Chaque client ouvert par ces vérifications est celui d'un compte connecté."""
    client = connecter(app)
    monkeypatch.setattr(app, "test_client", lambda *a, **k: client)


def _fetch_csv_data():
    """Effectue la requête d'export CSV pour tests."""
    file_path = f"graphiques_300_dpi/{CSV_STEM}.png"
    with app.test_client() as client:
        resp = client.post(
            f"/export_csv/{PROJECT_ID}",
            json={"file_path": file_path},
            content_type="application/json"
        )
        assert resp.status_code == 200, f"export_csv a retourne {resp.status_code}"
        content_type = resp.content_type or ""
        assert "text/csv" in content_type, f"Mauvais content-type: {content_type}"
        csv_data = resp.data.decode("utf-8", errors="replace")
        assert len(csv_data) > 0, "CSV vide"
        return csv_data


@pytest.fixture
def csv_data():
    """Fixture pytest fournissant le contenu CSV exporté."""
    return _fetch_csv_data()


def test_home_page():
    """Vérifie que la page d'accueil, une fois connecté, mène aux projets."""
    with app.test_client() as client:
        resp = client.get("/", follow_redirects=True)
        assert resp.status_code == 200, f"Page d'accueil inaccessible: {resp.status_code}"
        html = resp.data.decode("utf-8", errors="replace")
        assert len(html) > 100, "Page d'accueil vide"


def test_projects_list():
    """Vérifie que la liste des projets est accessible avec authentification."""
    with app.test_client() as client:
        # Authentifier le client avec un utilisateur de test
        from core.database import get_db_session
        from core.models import User
        from sqlalchemy import select
        from core.auth import create_user_with_org

        with get_db_session() as session:
            user = session.execute(select(User).where(User.is_superadmin.is_(False)).limit(1)).scalar_one_or_none()
            if not user:
                user, org, _ = create_user_with_org(
                    session=session,
                    email="test@browser.local",
                    password="TestPassword2026!",
                    full_name="Test Browser",
                    org_name="Test Org",
                    org_slug="test-org-browser",
                    role="owner",
                    billing_plan="entreprise",
                )
                session.commit()

        with client.session_transaction() as sess:
            sess['_user_id'] = str(user.id)
            sess['_fresh'] = True

        resp = client.get("/projects")
        assert resp.status_code == 200, f"Page projets inaccessible: {resp.status_code}"
        html = resp.data.decode("utf-8", errors="replace")
        # Vérifier que la page se charge correctement (contient le texte "Projets Existants")
        assert "Projets" in html or "projets" in html.lower(), "Page projets ne contient pas le titre attendu"


def test_load_project():
    """Vérifie que les resultats du projet SC2026-Base sont accessibles."""
    with app.test_client() as client:
        resp = client.get(f"/load_project/{PROJECT_ID}")
        assert resp.status_code == 200, f"load_project inaccessible: {resp.status_code}"
        data = resp.get_json()
        assert data.get("success"), f"load_project a echoue: {data}"
        results = data.get("results", {})
        sim = results.get("simulation", {})
        assert sim, "Pas de donnees de simulation dans les resultats"


def test_network_data():
    """Vérifie que les donnees reseau sont accessibles pour le projet."""
    with app.test_client() as client:
        resp = client.get(f"/network_data/{PROJECT_ID}")
        assert resp.status_code == 200, f"network_data inaccessible: {resp.status_code}"
        data = resp.get_json()
        assert "nodes" in data, "Pas de noeuds dans network_data"
        assert "links" in data, "Pas de liens dans network_data"


def test_outputs_list():
    """Vérifie que la liste des outputs est accessible."""
    with app.test_client() as client:
        resp = client.get(f"/get_outputs_list/{PROJECT_ID}")
        assert resp.status_code == 200, f"outputs_list inaccessible: {resp.status_code}"
        data = resp.get_json()
        total = sum(len(v) for k, v in data.items() if isinstance(v, list))
        assert total > 0, "Aucun output trouvé"


def test_outputs_viewer_page():
    """Vérifie que la page outputs_viewer se charge."""
    with app.test_client() as client:
        resp = client.get(f"/outputs_viewer/{PROJECT_ID}")
        assert resp.status_code == 200, f"outputs_viewer inaccessible: {resp.status_code}"
        html = resp.data.decode("utf-8", errors="replace")
        assert "exportToCsv" in html or "export_csv" in html or "CSV" in html, \
            "Bouton CSV non trouve dans la page"


def test_export_csv_api():
    """Teste l'export CSV via l'endpoint API (simulation du clic bouton)."""
    csv_data = _fetch_csv_data()
    lines = csv_data.strip().split("\n")
    assert len(lines) > 1, f"Pas assez de lignes: {len(lines)}"

    header = lines[0]
    assert "Heure" in header, f"Header invalide: {header}"

    # Sauvegarder pour verification manuelle
    out_path = Path(__file__).parent / f"exported_{CSV_STEM}.csv"
    out_path.write_text(csv_data, encoding="utf-8")


def test_csv_content(csv_data):
    """Vérifie la qualite du contenu CSV exporte."""
    lines = csv_data.strip().split("\n")
    header = lines[0]
    sep = ";" if ";" in header else ","
    cols = header.split(sep)
    assert len(cols) > 1, "CSV avec une seule colonne"
    assert "Heure" in cols[0], f"Premiere colonne inattendue: {cols[0]}"

    # Verifier quelques lignes de donnees
    data_lines = lines[1:]
    numeric_count = 0
    for line in data_lines[:5]:
        parts = line.split(sep)
        if len(parts) == len(cols):
            for val in parts[1:]:
                try:
                    float(val)
                    numeric_count += 1
                except ValueError:
                    pass

    assert numeric_count > 0, "Aucune valeur numerique trouvee dans le CSV"


def run_all():
    """Execute tous les tests browser."""
    print(f"\n{'='*60}")
    print(f"TEST BROWSER - HydroPilot Web Dashboard")
    print(f"Projet cible: {PROJECT_ID}")
    print(f"{'='*60}\n")

    results = {}

    tests = [
        ("Page d'accueil", test_home_page),
        ("Liste des projets", test_projects_list),
        ("Chargement projet", test_load_project),
        ("Donnees reseau", test_network_data),
        ("Liste outputs", test_outputs_list),
        ("Page outputs viewer", test_outputs_viewer_page),
    ]

    for name, fn in tests:
        print(f"[TEST] {name}...")
        try:
            fn()
            results[name] = "OK"
        except Exception as e:
            print(f"  [ECHEC] {e}")
            results[name] = f"ECHEC: {e}"

    # Test export CSV specifique
    print(f"[TEST] Export CSV via API...")
    csv_data = None
    try:
        test_export_csv_api()
        csv_data = _fetch_csv_data()
        results["Export CSV API"] = "OK"
    except Exception as e:
        print(f"  [ECHEC] {e}")
        results["Export CSV API"] = f"ECHEC: {e}"

    # Verification contenu CSV
    if csv_data:
        print(f"[TEST] Verification contenu CSV...")
        try:
            test_csv_content(csv_data)
            results["Verification contenu CSV"] = "OK"
        except Exception as e:
            print(f"  [ECHEC] {e}")
            results["Verification contenu CSV"] = f"ECHEC: {e}"

    # Resume
    print(f"\n{'='*60}")
    print(f"RESUME")
    print(f"{'='*60}")
    ok_count = sum(1 for v in results.values() if v == "OK")
    total = len(results)
    for name, status in results.items():
        marker = "[OK]" if status == "OK" else "[!!]"
        print(f"  {marker} {name}: {status}")
    print(f"\nResultat: {ok_count}/{total} tests reussis")

    if ok_count == total:
        print("TOUS LES TESTS SONT PASSES")
    else:
        print("CERTAINS TESTS ONT ECHOUE")
        sys.exit(1)


if __name__ == "__main__":
    run_all()
