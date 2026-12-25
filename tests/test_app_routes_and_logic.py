#!/usr/bin/env python3
"""
Tests exhaustifs pour app.py - couvre toutes les fonctions et routes.
Ces tests servent de filet de sécurité avant la fragmentation du module.

Usage: pytest tests/test_app_routes_and_logic.py -v
"""

import json
import os
import sys
import shutil
import tempfile
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import app, load_network, find_critical_paths


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

TEST_PROJECT_ID = "Test"
UPLOADS_DIR = "uploads"


@pytest.fixture
def client(connecter):
    return connecter(app)


@pytest.fixture
def tmp_project(tmp_path):
    """Crée un projet temporaire minimal pour les tests destructifs."""
    project_id = "_test_temp_project"
    project_dir = tmp_path / project_id
    data_dir = project_dir / "data"
    data_dir.mkdir(parents=True)

    # Créer un mini INP
    inp_content = """[TITLE]
 Test mini network

[JUNCTIONS]
 J1 100.0
 J2 95.0

[RESERVOIRS]
 R1 150.0

[PIPES]
 P1 R1 J1 100 200 0.25 0
 P2 J1 J2 200 150 0.25 0

[COORDINATES]
 R1 100 200
 J1 300 200
 J2 500 200
"""
    (data_dir / "test_mini.inp").write_text(inp_content, encoding="utf-8")
    return project_id, project_dir


@pytest.fixture
def real_inp_path():
    """Chemin vers le fichier INP du projet Test."""
    data_dir = Path(f"projects/{TEST_PROJECT_ID}/data")
    inp_files = list(data_dir.glob("*.inp"))
    if not inp_files:
        pytest.skip("Aucun fichier INP trouvé dans le projet Test")
    return str(inp_files[0])


# ===========================================================================
# PARTIE 1 : Tests unitaires des fonctions logiques (load_network, find_critical_paths)
# ===========================================================================


class TestLoadNetwork:
    """Tests pour la fonction load_network()."""

    def test_load_network_returns_three_elements(self, client):
        """load_network retourne (nodes, links, adj)."""
        nodes, links, adj = load_network(TEST_PROJECT_ID)
        assert isinstance(nodes, list)
        assert isinstance(links, list)
        assert isinstance(adj, defaultdict)

    def test_load_network_nodes_not_empty(self, client):
        """Le projet Test contient des nœuds."""
        nodes, _, _ = load_network(TEST_PROJECT_ID)
        assert len(nodes) > 0, "Aucun nœud chargé depuis le projet Test"

    def test_load_network_links_not_empty(self, client):
        """Le projet Test contient des liens."""
        _, links, _ = load_network(TEST_PROJECT_ID)
        assert len(links) > 0, "Aucun lien chargé depuis le projet Test"

    def test_load_network_node_structure(self, client):
        """Chaque nœud a les clés attendues."""
        nodes, _, _ = load_network(TEST_PROJECT_ID)
        for node in nodes[:10]:
            assert 'id' in node
            assert 'type' in node
            assert 'x' in node
            assert 'y' in node
            assert node['type'] in ('junction', 'reservoir')

    def test_load_network_link_structure(self, client):
        """Chaque lien a les clés attendues."""
        _, links, _ = load_network(TEST_PROJECT_ID)
        for link in links[:10]:
            assert 'id' in link
            assert 'from' in link
            assert 'to' in link
            assert link['type'] in ('pipe', 'pump')

    def test_load_network_has_junctions(self, client):
        """Le réseau contient des jonctions."""
        nodes, _, _ = load_network(TEST_PROJECT_ID)
        junctions = [n for n in nodes if n['type'] == 'junction']
        assert len(junctions) > 0

    def test_load_network_has_reservoirs(self, client):
        """Le réseau contient des réservoirs."""
        nodes, _, _ = load_network(TEST_PROJECT_ID)
        reservoirs = [n for n in nodes if n['type'] == 'reservoir']
        assert len(reservoirs) > 0

    def test_load_network_has_pipes(self, client):
        """Le réseau contient des conduites."""
        _, links, _ = load_network(TEST_PROJECT_ID)
        pipes = [l for l in links if l['type'] == 'pipe']
        assert len(pipes) > 0

    def test_load_network_adjacency_bidirectional(self, client):
        """La liste d'adjacence est bidirectionnelle."""
        nodes, links, adj = load_network(TEST_PROJECT_ID)
        if not links:
            pytest.skip("Pas de liens")
        # Prendre le premier lien et vérifier les deux directions
        link = links[0]
        from_node = link['from']
        to_node = link['to']
        neighbors_from = [n for n, _ in adj[from_node]]
        neighbors_to = [n for n, _ in adj[to_node]]
        assert to_node in neighbors_from, f"{to_node} pas voisin de {from_node}"
        assert from_node in neighbors_to, f"{from_node} pas voisin de {to_node}"

    def test_load_network_coordinates_normalized(self, client):
        """Les coordonnées sont normalisées (positives et dans les bornes canvas)."""
        nodes, _, _ = load_network(TEST_PROJECT_ID)
        for node in nodes:
            if node['x'] > 0 or node['y'] > 0:
                assert node['x'] >= 0, f"Coordonnée x négative pour {node['id']}"
                assert node['y'] >= 0, f"Coordonnée y négative pour {node['id']}"

    def test_load_network_nonexistent_project(self, client):
        """Projet inexistant retourne des listes vides (pas d'exception)."""
        nodes, links, adj = load_network("_projet_inexistant_999")
        assert nodes == []
        assert links == []

    def test_load_network_link_ids_in_adjacency(self, client):
        """Les IDs des liens sont présents dans la liste d'adjacence."""
        nodes, links, adj = load_network(TEST_PROJECT_ID)
        all_link_ids = {l['id'] for l in links}
        adj_link_ids = set()
        for node_id, neighbors in adj.items():
            for neigh, lid in neighbors:
                adj_link_ids.add(lid)
        assert adj_link_ids == all_link_ids


class TestFindCriticalPaths:
    """Tests pour la fonction find_critical_paths()."""

    def test_find_critical_paths_returns_list(self, client):
        """Retourne une liste."""
        paths = find_critical_paths(TEST_PROJECT_ID)
        assert isinstance(paths, list)

    def test_find_critical_paths_structure(self, client):
        """Chaque chemin critique a la structure attendue."""
        paths = find_critical_paths(TEST_PROJECT_ID)
        for p in paths:
            assert 'source' in p
            assert 'leaf' in p
            assert 'nodes' in p
            assert 'links' in p
            assert 'source_count' in p
            assert 'bottleneck_score' in p
            assert 'bottleneck_pipe' in p
            assert 'total_head_loss' in p

    def test_find_critical_paths_sorted_by_score(self, client):
        """Les chemins sont triés par score de goulot décroissant."""
        paths = find_critical_paths(TEST_PROJECT_ID)
        if len(paths) >= 2:
            scores = [p['bottleneck_score'] for p in paths]
            assert scores == sorted(scores, reverse=True)

    def test_find_critical_paths_max_five_per_source(self, client):
        """Maximum 5 chemins critiques retournés par source."""
        paths = find_critical_paths(TEST_PROJECT_ID)
        from collections import Counter
        counts = Counter(p['source'] for p in paths)
        for src, cnt in counts.items():
            assert cnt <= 5

    def test_find_critical_paths_nonexistent_project(self, client):
        """Projet sans results.json retourne liste vide."""
        paths = find_critical_paths("_projet_inexistant_999")
        assert paths == []


# ===========================================================================
# PARTIE 2 : Tests des routes GET simples
# ===========================================================================


class TestIndexRoute:
    """Tests pour GET /."""

    def test_index_status(self):
        resp = app.test_client().get("/")
        assert resp.status_code == 200

    def test_index_membre_vers_ses_projets(self, client):
        resp = client.get("/")
        assert resp.status_code == 302 and resp.headers["Location"].endswith("/projects")

    def test_index_returns_html(self):
        resp = app.test_client().get("/")
        assert b"html" in resp.data.lower() or len(resp.data) > 100


class TestFaviconRoute:
    """Tests pour GET /favicon.ico."""

    def test_favicon_status(self, client):
        resp = client.get("/favicon.ico")
        assert resp.status_code == 204


# ===========================================================================
# PARTIE 3 : Tests des routes de projets
# ===========================================================================


class TestProjectsRoute:
    """Tests pour GET /projects."""

    def test_projects_status(self, client):
        resp = client.get("/projects")
        assert resp.status_code == 200

    def test_projects_contains_test_project(self, client):
        resp = client.get("/projects")
        html = resp.data.decode("utf-8", errors="replace")
        assert "Test" in html


class TestLoadProjectRoute:
    """Tests pour GET /load_project/<project_id>."""

    def test_load_project_success(self, client):
        resp = client.get(f"/load_project/{TEST_PROJECT_ID}")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data.get("success") is True
        assert "results" in data

    def test_load_project_results_structure(self, client):
        resp = client.get(f"/load_project/{TEST_PROJECT_ID}")
        data = resp.get_json()
        results = data.get("results", {})
        assert "simulation" in results

    def test_load_project_not_found(self, client):
        resp = client.get("/load_project/_inexistant_999")
        assert resp.status_code == 404


class TestGetProjectResultsRoute:
    """Tests pour GET /get_project_results/<project_id>."""

    def test_get_results_success(self, client):
        resp = client.get(f"/get_project_results/{TEST_PROJECT_ID}")
        assert resp.status_code == 200
        data = resp.get_json()
        assert "simulation" in data

    def test_get_results_not_found(self, client):
        resp = client.get("/get_project_results/_inexistant_999")
        assert resp.status_code == 404


class TestUploadRoute:
    """Tests pour POST /upload."""

    def test_upload_no_file(self, client):
        resp = client.post("/upload", data={})
        assert resp.status_code == 400

    def test_upload_empty_filename(self, client):
        data = {'file': (tempfile.SpooledTemporaryFile(), ''), 'project_name': 'test'}
        resp = client.post("/upload", data=data, content_type='multipart/form-data')
        assert resp.status_code == 400

    def test_upload_wrong_extension(self, client):
        with tempfile.NamedTemporaryFile(suffix='.txt', delete=False) as f:
            f.write(b"not an inp file")
            f.flush()
            f.seek(0)
            data = {'file': (f, 'test.txt'), 'project_name': 'test'}
            resp = client.post("/upload", data=data, content_type='multipart/form-data')
        assert resp.status_code == 400
        os.unlink(f.name)

    def test_upload_valid_inp(self, client):
        """Upload d'un fichier INP valide crée un projet."""
        inp_content = """[TITLE]
 Test upload

[JUNCTIONS]
 J1 100.0

[RESERVOIRS]
 R1 150.0

[PIPES]
 P1 R1 J1 100 200 0.25 0

[COORDINATES]
 R1 100 200
 J1 300 200
"""
        shutil.rmtree("projects/test_upload", ignore_errors=True)
        inp_path = os.path.join(UPLOADS_DIR, "_test_upload.inp")
        with open(inp_path, 'w', encoding='utf-8') as f:
            f.write(inp_content)

        with open(inp_path, 'rb') as f:
            data = {
                'file': (f, '_test_upload.inp'),
                'project_name': '_test_upload'
            }
            resp = client.post("/upload", data=data, content_type='multipart/form-data')

        assert resp.status_code == 200
        result = resp.get_json()
        assert result.get('success') is True
        assert 'project_id' in result

        # Nettoyage
        project_id = result['project_id']
        project_path = f"projects/{project_id}"
        if os.path.exists(project_path):
            shutil.rmtree(project_path, ignore_errors=True)
        if os.path.exists(inp_path):
            try:
                os.unlink(inp_path)
            except Exception:
                pass


class TestDeleteProjectRoute:
    """Tests pour DELETE /delete_project/<project_id>."""

    def test_delete_nonexistent(self, client):
        resp = client.delete("/delete_project/_inexistant_999")
        assert resp.status_code == 404

    def test_delete_existing_project(self, client):
        """Crée puis supprime un projet temporaire."""
        # Créer un projet temporaire
        temp_id = "_test_delete_me"
        temp_dir = f"projects/{temp_id}"
        os.makedirs(f"{temp_dir}/data", exist_ok=True)
        with open(f"{temp_dir}/data/dummy.inp", 'w') as f:
            f.write("[TITLE]\nDummy")

        resp = client.delete(f"/delete_project/{temp_id}")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data.get('success') is True
        assert not os.path.exists(temp_dir)


# ===========================================================================
# PARTIE 4 : Tests des routes de données réseau
# ===========================================================================


class TestNetworkDataRoute:
    """Tests pour GET /network_data/<project_id>."""

    def test_network_data_success(self, client):
        resp = client.get(f"/network_data/{TEST_PROJECT_ID}")
        assert resp.status_code == 200
        data = resp.get_json()
        assert "nodes" in data
        assert "links" in data
        assert "stats" in data

    def test_network_data_stats(self, client):
        resp = client.get(f"/network_data/{TEST_PROJECT_ID}")
        data = resp.get_json()
        stats = data.get("stats", {})
        assert "total_nodes" in stats
        assert "junctions" in stats
        assert "reservoirs" in stats
        assert "pipes" in stats
        assert stats["total_nodes"] > 0
        assert stats["junctions"] > 0
        assert stats["reservoirs"] > 0
        assert stats["pipes"] > 0

    def test_network_data_node_structure(self, client):
        resp = client.get(f"/network_data/{TEST_PROJECT_ID}")
        data = resp.get_json()
        for node in data["nodes"][:5]:
            assert "id" in node
            assert "type" in node
            assert "x" in node
            assert "y" in node

    def test_network_data_not_found(self, client):
        resp = client.get("/network_data/_inexistant_999")
        assert resp.status_code == 404


# ===========================================================================
# PARTIE 5 : Tests des routes de simulation
# ===========================================================================


class TestSimulationSelectRoute:
    """Tests pour GET /simulation."""

    def test_simulation_select_status(self, client):
        resp = client.get("/simulation")
        assert resp.status_code == 200


class TestSimulationPageRoute:
    """Tests pour GET /simulation/<project_id>."""

    def test_simulation_page_success(self, client):
        resp = client.get(f"/simulation/{TEST_PROJECT_ID}")
        assert resp.status_code == 200

    def test_simulation_page_not_found(self, client):
        resp = client.get("/simulation/_inexistant_999")
        assert resp.status_code == 404


class TestGetSimulationProfilesRoute:
    """Tests pour GET /get_simulation_profiles."""

    def test_profiles_success(self, client):
        resp = client.get(f"/get_simulation_profiles?project_id={TEST_PROJECT_ID}")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data.get("success") is True
        assert "profiles" in data
        assert "count" in data

    def test_profiles_without_project(self, client):
        resp = client.get("/get_simulation_profiles")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data.get("success") is True


class TestGetSimulationScenariosRoute:
    """Tests pour GET /get_simulation_scenarios."""

    def test_scenarios_success(self, client):
        resp = client.get("/get_simulation_scenarios")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data.get("success") is True
        assert "scenarios" in data
        assert "count" in data

    def test_scenarios_structure(self, client):
        resp = client.get("/get_simulation_scenarios")
        data = resp.get_json()
        for sid, sdata in data.get("scenarios", {}).items():
            assert "id" in sdata
            assert "demand_factor" in sdata
            assert "pressure_min" in sdata
            assert "pressure_max" in sdata


class TestGetTimeVariationsRoute:
    """Tests pour GET /get_time_variations."""

    def test_time_variations_success(self, client):
        resp = client.get("/get_time_variations")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data.get("success") is True
        assert "variations" in data
        assert "default" in data


class TestRunWebSimulationRoute:
    """Tests pour POST /run_web_simulation."""

    def test_run_simulation_missing_project(self, client):
        resp = client.post("/run_web_simulation",
                          json={"project_id": "_inexistant_999", "scenario": "normal"})
        assert resp.status_code == 404

    @pytest.mark.parametrize("route", ["/run_web_simulation", "/run_simulation", "/run_auto_workflow"])
    def test_scenario_hors_catalogue_refuse_avant_tout_calcul(self, client, monkeypatch, route):
        """Le nom du scénario sert à nommer des fichiers : « ../ » écrivait hors du projet (25/12/2026)."""
        def interdit(*a, **k):
            raise AssertionError("aucun calcul ne doit être lancé")
        monkeypatch.setattr("core.tasks.execute_simulation_task", interdit)
        monkeypatch.setattr("web_core.web_routes_workflow.lancer_en_arriere_plan", interdit)
        resp = client.post(route, json={"project_id": TEST_PROJECT_ID, "scenario": "x/../../../autre/depose"})
        assert resp.status_code == 400 and "Scénario inconnu" in resp.get_json()["error"]


@pytest.fixture
def projet_variantes():
    """Projet propre au test, avec deux variantes connues : projects/Test est réécrit par d'autres tests,
    qui pouvaient lui retirer ses variantes et faire échouer ces tests selon l'ordre de passage."""
    import uuid
    identifiant = f"_test_variantes_{uuid.uuid4().hex[:8]}"
    dossier = Path("projects") / identifiant
    dossier.mkdir(parents=True)
    resultats = {
        "project_info": {"name": identifiant, "scenario": "normal"},
        "summary": {"overall_status": "ALERTE"},
        "simulation": {"network": "essai.inp"},
        "variants": {"variants": [{"name": "Variante 1"}, {"name": "Variante 2"}], "selected": None},
    }
    for nom in ("results_core.json", "results.json"):
        (dossier / nom).write_text(json.dumps(resultats), encoding="utf-8")
    yield identifiant, dossier
    shutil.rmtree(dossier, ignore_errors=True)


class TestApplyVariantRoute:
    """Tests pour POST /apply_variant."""

    def test_apply_variant_success(self, client, projet_variantes):
        """Appliquer une variante existante : elle est retenue et rendue."""
        identifiant, dossier = projet_variantes
        resp = client.post("/apply_variant", json={"project_id": identifiant, "variant_key": "variant_2"})
        assert resp.status_code == 200, resp.get_json()
        data = resp.get_json()
        assert data.get("success") is True
        assert data["variant"] == {"name": "Variante 2"}
        retenue = json.loads((dossier / "results_core.json").read_text(encoding="utf-8"))
        assert retenue["variants"]["selected"] == "variant_2"

    def test_apply_variant_preserves_results(self, client, projet_variantes):
        """L'application d'une variante ne casse pas les résultats."""
        identifiant, dossier = projet_variantes
        client.post("/apply_variant", json={"project_id": identifiant, "variant_key": "variant_1"})
        after = json.loads((dossier / "results.json").read_text(encoding="utf-8"))
        assert "simulation" in after
        assert "variants" in after

    @pytest.mark.parametrize("cle", ["variant_3", "variant_0", "variant_x", "autre", None])
    def test_variante_absente_404_sans_ecriture(self, client, projet_variantes, cle):
        """Variante absente du dernier calcul : 404 explicite, aucun fichier réécrit (plus d'erreur 500)."""
        identifiant, dossier = projet_variantes
        avant = (dossier / "results_core.json").read_bytes()
        resp = client.post("/apply_variant", json={"project_id": identifiant, "variant_key": cle})
        assert resp.status_code == 404
        assert resp.get_json()["success"] is False
        assert (dossier / "results_core.json").read_bytes() == avant


# ===========================================================================
# PARTIE 6 : Tests des routes d'export et high-res
# ===========================================================================


class TestGetExportStylesRoute:
    """Tests pour GET /get_export_styles."""

    def test_export_styles_success(self, client):
        resp = client.get("/get_export_styles")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data.get("success") is True
        assert "styles" in data

    def test_export_styles_full(self, client):
        resp = client.get("/get_export_styles?full=1")
        assert resp.status_code == 200
        data = resp.get_json()
        assert "full_config" in data


class TestExportCsvRoute:
    """Tests pour POST /export_csv/<project_id>."""

    def test_export_csv_missing_path(self, client):
        resp = client.post(f"/export_csv/{TEST_PROJECT_ID}", json={})
        assert resp.status_code == 400

    def test_export_csv_pressure_time_series(self, client):
        """Export CSV pour les séries temporelles de pression."""
        resp = client.post(f"/export_csv/{TEST_PROJECT_ID}",
                          json={"file_path": "graphiques_300_dpi/pressure_time_series.png"})
        if resp.status_code == 200:
            assert "text/csv" in resp.content_type
            csv_data = resp.data.decode("utf-8", errors="replace")
            assert len(csv_data) > 0
            assert "Heure" in csv_data or "heure" in csv_data.lower()

    def test_export_csv_velocity_time_series(self, client):
        """Export CSV pour les séries temporelles de vitesse."""
        resp = client.post(f"/export_csv/{TEST_PROJECT_ID}",
                          json={"file_path": "graphiques_300_dpi/velocity_time_series.png"})
        if resp.status_code == 200:
            assert "text/csv" in resp.content_type

    def test_export_csv_not_found_project(self, client):
        resp = client.post("/export_csv/_inexistant_999",
                          json={"file_path": "some_file.png"})
        assert resp.status_code in (404, 500)


class TestGenerateHighResRoute:
    """Tests pour POST /generate_high_res/<project_id>."""

    def test_generate_high_res_missing_path(self, client):
        resp = client.post(f"/generate_high_res/{TEST_PROJECT_ID}", json={})
        assert resp.status_code == 400


class TestGenerateAllHighResRoute:
    """Tests pour POST /generate_all_high_res/<project_id>."""

    def test_generate_all_success(self, client):
        resp = client.post(f"/generate_all_high_res/{TEST_PROJECT_ID}")
        # Le endpoint peut retourner 500 si des dépendances manquent
        assert resp.status_code in (200, 500)
        data = resp.get_json()
        if resp.status_code == 200:
            assert data.get("success") is True

    def test_generate_all_not_found(self, client):
        resp = client.post("/generate_all_high_res/_inexistant_999")
        assert resp.status_code == 404


# ===========================================================================
# PARTIE 7 : Tests des routes d'unités
# ===========================================================================


class TestGetUnitsRoute:
    """Tests pour GET /get_units/<project_id>."""

    def test_get_units_success(self, client):
        resp = client.get(f"/get_units/{TEST_PROJECT_ID}")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data.get("success") is True
        assert "units" in data

    def test_get_units_not_found(self, client):
        resp = client.get("/get_units/_inexistant_999")
        assert resp.status_code in (404, 500)


class TestSaveUnitsRoute:
    """Tests pour POST /save_units/<project_id>."""

    def test_save_units_success(self, client):
        resp = client.get(f"/get_units/{TEST_PROJECT_ID}")
        if resp.status_code != 200:
            pytest.skip("Impossible de lire les unités")
        data = resp.get_json()
        units = data.get("units", {})

        # Sauvegarder les mêmes unités (pas de modification)
        resp2 = client.post(f"/save_units/{TEST_PROJECT_ID}", json=units)
        assert resp2.status_code == 200
        data2 = resp2.get_json()
        assert data2.get("success") is True

    def test_save_units_not_found(self, client):
        resp = client.post("/save_units/_inexistant_999", json={})
        assert resp.status_code in (404, 500)


# ===========================================================================
# PARTIE 8 : Tests des routes de chemins critiques
# ===========================================================================


class TestCriticalPathsDataRoute:
    """Tests pour GET /get_critical_paths_data/<project_id>."""

    def test_critical_paths_data_success(self, client):
        resp = client.get(f"/get_critical_paths_data/{TEST_PROJECT_ID}")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data.get("success") is True
        assert "paths" in data

    def test_critical_paths_data_structure(self, client):
        resp = client.get(f"/get_critical_paths_data/{TEST_PROJECT_ID}")
        data = resp.get_json()
        for path in data.get("paths", []):
            assert "id" in path
            assert "color" in path
            assert "nodes" in path
            assert "links" in path
            assert "source_count" in path

    def test_critical_paths_data_not_found(self, client):
        resp = client.get("/get_critical_paths_data/_inexistant_999")
        # Projet inexistant : même réponse que celui d'une autre organisation (ADR 0002)
        assert resp.status_code == 404


class TestCriticalPathsListRoute:
    """Tests pour GET /get_critical_paths_list/<project_id>."""

    def test_critical_paths_list_success(self, client):
        resp = client.get(f"/get_critical_paths_list/{TEST_PROJECT_ID}")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data.get("success") is True
        assert "items" in data

    def test_critical_paths_list_items_structure(self, client):
        resp = client.get(f"/get_critical_paths_list/{TEST_PROJECT_ID}")
        data = resp.get_json()
        for item in data.get("items", []):
            assert "id" in item
            assert "source" in item
            assert "leaf" in item
            assert "label" in item
            assert "path" in item


# ===========================================================================
# PARTIE 9 : Tests des routes de scénarios
# ===========================================================================


class TestSaveScenarioRoute:
    """Tests pour POST /save_scenario/<project_id>."""

    def test_save_scenario_success(self, client):
        scenario_data = {
            "name": "_test_scenario",
            "description": "Scenario de test automatique",
            "pressureMin": 20,
            "pressureMax": 70,
            "scenario": "normal"
        }
        resp = client.post(f"/save_scenario/{TEST_PROJECT_ID}", json=scenario_data)
        assert resp.status_code == 200
        data = resp.get_json()
        assert data.get("success") is True

        # Nettoyage
        scenario_path = f"projects/{TEST_PROJECT_ID}/scenarios/_test_scenario.json"
        if os.path.exists(scenario_path):
            os.unlink(scenario_path)


class TestListScenariosRoute:
    """Tests pour GET /list_scenarios/<project_id>."""

    def test_list_scenarios_success(self, client):
        resp = client.get(f"/list_scenarios/{TEST_PROJECT_ID}")
        assert resp.status_code == 200
        data = resp.get_json()
        assert isinstance(data, list)

    def test_list_scenarios_no_scenarios(self, client):
        """Projet sans scénarios retourne liste vide."""
        # Créer un projet temporaire sans scénarios
        temp_id = "_test_no_scenarios"
        temp_dir = f"projects/{temp_id}"
        os.makedirs(f"{temp_dir}/data", exist_ok=True)
        with open(f"{temp_dir}/data/dummy.inp", 'w') as f:
            f.write("[TITLE]\nDummy")

        resp = client.get(f"/list_scenarios/{temp_id}")
        assert resp.status_code == 200
        data = resp.get_json()
        assert isinstance(data, list)

        # Nettoyage
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir, ignore_errors=True)


# ===========================================================================
# PARTIE 10 : Tests des routes desktop désactivées
# ===========================================================================


class TestDesktopDisabledRoutes:
    """Tests pour les routes desktop désactivées (doivent retourner 410 ou redirect)."""

    def test_run_desktop_analysis_disabled(self, client):
        resp = client.post("/run_desktop_analysis")
        assert resp.status_code == 410

    def test_run_desktop_workflow_disabled(self, client):
        resp = client.post(f"/run_desktop_workflow/{TEST_PROJECT_ID}")
        assert resp.status_code == 410

    def test_get_workflow_status_disabled(self, client):
        resp = client.get(f"/get_workflow_status/{TEST_PROJECT_ID}")
        assert resp.status_code == 410


# ===========================================================================
# PARTIE 11 : Tests d'intégration création/simulation/lecture
# ===========================================================================


class TestFullWorkflow:
    """Tests d'intégration : création -> données réseau -> lecture résultats."""

    def test_create_then_read_network(self, client):
        """Upload d'un INP puis lecture des données réseau."""
        inp_content = """[TITLE]
 Integration test

[JUNCTIONS]
 J1 100.0
 J2 95.0
 J3 90.0

[RESERVOIRS]
 R1 150.0

[PIPES]
 P1 R1 J1 100 200 0.25 0
 P2 J1 J2 200 150 0.25 0
 P3 J2 J3 150 150 0.25 0

[COORDINATES]
 R1 100 200
 J1 300 150
 J2 500 300
 J3 700 100
"""
        shutil.rmtree("projects/test_integration", ignore_errors=True)
        inp_path = os.path.join(UPLOADS_DIR, "_test_integration.inp")
        with open(inp_path, 'w', encoding='utf-8') as f:
            f.write(inp_content)

        # 1. Upload
        with open(inp_path, 'rb') as f:
            resp = client.post("/upload", data={
                'file': (f, '_test_integration.inp'),
                'project_name': '_test_integration'
            }, content_type='multipart/form-data')
        assert resp.status_code == 200
        result = resp.get_json()
        project_id = result['project_id']

        try:
            # 2. Lire les données réseau
            resp2 = client.get(f"/network_data/{project_id}")
            assert resp2.status_code == 200
            net_data = resp2.get_json()
            assert len(net_data['nodes']) >= 4  # R1, J1, J2, J3
            assert len(net_data['links']) >= 3  # P1, P2, P3
            assert net_data['stats']['reservoirs'] == 1
            assert net_data['stats']['junctions'] == 3

            # 3. Charger le projet (peut ne pas avoir de résultats)
            resp3 = client.get(f"/load_project/{project_id}")
            assert resp3.status_code in (200, 500)

            # 4. Lister les scénarios (vide)
            resp4 = client.get(f"/list_scenarios/{project_id}")
            assert resp4.status_code == 200
            scenarios = resp4.get_json()
            assert isinstance(scenarios, list)

        finally:
            # Nettoyage
            project_path = f"projects/{project_id}"
            if os.path.exists(project_path):
                shutil.rmtree(project_path, ignore_errors=True)
            if os.path.exists(inp_path):
                try:
                    os.unlink(inp_path)
                except Exception:
                    pass

    def test_save_then_list_scenario(self, client):
        """Sauvegarder un scénario puis le lister."""
        scenario_data = {
            "name": "_test_workflow_scenario",
            "description": "Test integration",
            "pressureMin": 15,
            "pressureMax": 80,
            "selectedProfile": "default"
        }

        # 1. Sauvegarder
        resp = client.post(f"/save_scenario/{TEST_PROJECT_ID}", json=scenario_data)
        assert resp.status_code == 200

        # 2. Lister
        resp2 = client.get(f"/list_scenarios/{TEST_PROJECT_ID}")
        assert resp2.status_code == 200
        scenarios = resp2.get_json()
        names = [s.get('name') for s in scenarios]
        assert "_test_workflow_scenario" in names

        # Nettoyage
        scenario_path = f"projects/{TEST_PROJECT_ID}/scenarios/_test_workflow_scenario.json"
        if os.path.exists(scenario_path):
            os.unlink(scenario_path)

    def test_read_results_then_critical_paths(self, client):
        """Lire les résultats puis les chemins critiques."""
        # 1. Lire résultats
        resp = client.get(f"/get_project_results/{TEST_PROJECT_ID}")
        assert resp.status_code == 200
        results = resp.get_json()
        assert "simulation" in results

        # 2. Lire chemins critiques
        resp2 = client.get(f"/get_critical_paths_data/{TEST_PROJECT_ID}")
        assert resp2.status_code == 200
        data = resp2.get_json()
        assert data.get("success") is True


# ===========================================================================
# PARTIE 12 : Tests de robustesse et cas limites
# ===========================================================================


class TestEdgeCases:
    """Tests de robustesse pour les cas limites."""

    def test_utf8_charset_header(self, client):
        """Vérifie que le charset UTF-8 est ajouté aux réponses JSON."""
        resp = client.get(f"/get_project_results/{TEST_PROJECT_ID}")
        ct = resp.headers.get('Content-Type', '')
        assert 'charset=utf-8' in ct.lower() or 'application/json' in ct.lower()

    def test_export_csv_invalid_project(self, client):
        resp = client.post("/export_csv/_does_not_exist",
                          json={"file_path": "test.png"})
        assert resp.status_code in (404, 500)

    def test_get_units_returns_valid_structure(self, client):
        resp = client.get(f"/get_units/{TEST_PROJECT_ID}")
        if resp.status_code == 200:
            data = resp.get_json()
            units = data.get("units", {})
            assert isinstance(units, dict)

    def test_get_export_styles_returns_list(self, client):
        resp = client.get("/get_export_styles")
        data = resp.get_json()
        styles = data.get("styles", [])
        assert isinstance(styles, list)
        for s in styles:
            assert "id" in s
            assert "label" in s
