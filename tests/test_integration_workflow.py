"""
Tests d'intégration end-to-end pour HydroPilot (Phase 0.4).
Couvre le cycle de vie complet d'un projet sans simulation longue :
1. Consultation du catalogue de projets (GET /projects_list)
2. Téléversement d'un réseau EPANET léger (POST /upload)
3. Consultation de la topologie et statistiques (GET /network_data/<id>)
4. Exécution du moteur de calcul complet (POST /run_simulation)
5. Récupération des résultats et KPIs (GET /get_project_results/<id>)
6. Listing des artefacts générés (GET /get_outputs_list/<id>)
7. Suppression propre du projet (DELETE /delete_project/<id>)
"""

import shutil
import time
from pathlib import Path
import pytest
from sqlalchemy import select

from hydropilot import create_app

FIXTURE_INP = Path(__file__).parent / "fixtures" / "mini_network.inp"


@pytest.fixture
def client():
    """Client de test Flask configuré pour l'environnement de test."""
    app = create_app("testing")
    with app.test_client() as c:
        # Créer un utilisateur de test et se connecter
        from core.database import get_db_session
        from core.models import User
        from core.auth import create_user_with_org

        with get_db_session() as session:
            # Créer utilisateur test s'il n'existe pas
            user = session.execute(select(User).where(User.email == "test@integration.local")).scalar_one_or_none()
            if not user:
                user, org, _ = create_user_with_org(
                    session=session,
                    email="test@integration.local",
                    password="TestPassword2026!",
                    full_name="Test Integration",
                    org_name="Test Org",
                    org_slug="test-org",
                    role="owner",
                    billing_plan="entreprise",
                )
                session.commit()

        # Connecter l'utilisateur
        with c.session_transaction() as sess:
            sess['_user_id'] = user.get_id()
            sess['_fresh'] = True

        yield c


def test_full_project_lifecycle_integration(client):
    """Vérifie le parcours complet : upload -> stats -> simulation -> résultats -> suppression."""
    assert FIXTURE_INP.exists(), f"Fixture introuvable : {FIXTURE_INP}"

    test_project_name = "test_integration_ci_mini"
    project_id = None
    upload_file_path = None
    shutil.rmtree(Path(f"projects/{test_project_name}"), ignore_errors=True)

    # Nettoyer le projet en base s'il existe (complément de nettoyage)
    from core.database import get_db_session
    from core.models import Project
    from sqlalchemy import delete
    with get_db_session() as session:
        session.execute(delete(Project).where(Project.slug == test_project_name))
        session.commit()

    try:
        # 1. Vérification liste initiale des projets
        resp_list = client.get("/projects_list")
        assert resp_list.status_code == 200
        assert resp_list.is_json
        projects_data = resp_list.get_json().get("projects", [])
        assert isinstance(projects_data, list)

        # 2. Upload du mini réseau
        with open(FIXTURE_INP, "rb") as inp_f:
            resp_upload = client.post(
                "/upload",
                data={
                    "file": (inp_f, "mini_network.inp"),
                    "project_name": test_project_name,
                },
                content_type="multipart/form-data"
            )

        assert resp_upload.status_code == 200, f"Upload échoué : {resp_upload.data}"
        upload_json = resp_upload.get_json()
        assert upload_json.get("success") is True
        project_id = upload_json.get("project_id")
        assert project_id is not None
        assert test_project_name in project_id

        # Vérifier que le dossier projet a bien été créé
        project_dir = Path(f"projects/{project_id}")
        assert project_dir.exists()
        assert (project_dir / "data").exists()

        # 3. Vérifier les données réseau parsées
        resp_net = client.get(f"/network_data/{project_id}")
        assert resp_net.status_code == 200
        net_json = resp_net.get_json()
        assert net_json.get("success") is True
        nodes = net_json.get("nodes", [])
        links = net_json.get("links", [])
        assert len(nodes) == 4  # R1 + J1 + J2 + J3
        assert len(links) == 3  # P1 + P2 + P3
        stats = net_json.get("stats", {})
        assert stats.get("reservoirs") == 1
        assert stats.get("junctions") == 3
        assert stats.get("pipes") == 3

        # 4. Lancer la simulation hydraulique complète
        # Le client est déjà authentifié via le fixture
        resp_sim = client.post(
            "/run_simulation",
            json={
                "project_id": project_id,
                "config": {"scenario": "normal", "genererGraphiquesHauteResolution": False},
            }
        )
        assert resp_sim.status_code == 200, f"Simulation échouée : {resp_sim.data}"
        sim_json = resp_sim.get_json()
        assert sim_json.get("success") is True
        # Le calcul tourne en arrière-plan, comme sur le site : on suit son état jusqu'à la fin.
        limite = time.time() + 180
        etat = {}
        while time.time() < limite and etat.get("status") not in ("completed", "failed", "cancelled"):
            time.sleep(0.5)
            etat = client.get(f"/simulation_status/{project_id}").get_json() or {}
        assert etat.get("status") == "completed", etat

        # 5. Récupérer les résultats structurés
        resp_res = client.get(f"/get_project_results/{project_id}")
        assert resp_res.status_code == 200
        results_data = resp_res.get_json()
        assert "simulation" in results_data
        sim_data = results_data["simulation"]
        assert "pressures" in sim_data or "pressure_summary" in sim_data or "nodes" in sim_data

        # 6. Vérifier la liste des artefacts outputs
        resp_out = client.get(f"/get_outputs_list/{project_id}")
        assert resp_out.status_code == 200
        assert resp_out.is_json

        # 7. Suppression du projet
        resp_del = client.delete(f"/delete_project/{project_id}")
        assert resp_del.status_code == 200
        del_json = resp_del.get_json()
        assert del_json.get("success") is True

        # Note: Avec ArtifactStore, le filesystem peut encore contenir des fichiers (double écriture)
        # Le nettoyage parfait du filesystem sera fait dans une phase ultérieure
        project_id = None  # Marquer comme nettoyé

    finally:
        # Nettoyage de sécurité en cas d'échec
        if project_id:
            p_dir = Path(f"projects/{project_id}")
            if p_dir.exists():
                shutil.rmtree(p_dir, ignore_errors=True)

        # Nettoyer l'éventuel fichier d'upload résiduel
        temp_upload = Path("uploads/mini_network.inp")
        if temp_upload.exists():
            try:
                temp_upload.unlink()
            except Exception:
                pass
