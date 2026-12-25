"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Limite de demandes sur les calculs et les fichiers : au-delà, 429 avec le délai ; les autres pages restent ouvertes.
"""

import pytest

from core.limite_actions import CALCULS, FICHIERS
from hydropilot import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'limite.db').as_posix()}")
    monkeypatch.setattr("core.app_config.BaseConfig.CALCULS_PAR_10_MIN", 3)
    monkeypatch.setattr("core.app_config.BaseConfig.FICHIERS_PAR_10_MIN", 2)
    app = create_app("testing")
    app.config.update(AUTH_REQUIRED=False)
    return app.test_client()


def test_les_actions_limitees_existent(client):
    routes = {r.endpoint for r in client.application.url_map.iter_rules() if "POST" in r.methods}
    assert (CALCULS | FICHIERS) <= routes


def test_au_dela_de_la_limite(client):
    codes = [client.post("/run_simulation", json={"project_id": "absent"}).status_code for _ in range(3)]
    assert 429 not in codes
    refus = client.post("/run_auto_workflow", json={"project_id": "absent"})   # même famille : même compteur
    assert refus.status_code == 429 and 0 < int(refus.headers["Retry-After"]) <= 600
    assert refus.get_json()["success"] is False and "10 minutes" in refus.get_json()["error"]


def test_les_familles_et_les_autres_pages_sont_separees(client):
    for _ in range(4):
        client.post("/run_simulation", json={"project_id": "absent"})
    assert client.post("/generate_all_high_res/absent", json={}).status_code != 429
    assert client.post("/stop_simulation/absent", json={}).status_code != 429
    assert client.get("/health").status_code == 200


def test_chaque_poste_a_son_compteur(client):
    for _ in range(4):
        client.post("/run_simulation", json={"project_id": "absent"})
    autre = client.post("/run_simulation", json={"project_id": "absent"}, environ_base={"REMOTE_ADDR": "10.0.0.9"})
    assert autre.status_code != 429
