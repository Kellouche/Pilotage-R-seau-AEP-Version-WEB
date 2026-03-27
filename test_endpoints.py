import json
import os

import pytest

from app import app


def _pick_project_id():
    projects_dir = "projects"
    if not os.path.exists(projects_dir):
        return None
    candidates = [name for name in os.listdir(projects_dir) if os.path.isdir(os.path.join(projects_dir, name))]
    return candidates[0] if candidates else None


def test_get_simulation_profiles():
    project_id = _pick_project_id()
    if not project_id:
        pytest.skip("Aucun projet disponible pour tester les profils.")

    with app.test_client() as client:
        response = client.get(f"/get_simulation_profiles?project_id={project_id}")
        assert response.status_code == 200
        data = response.get_json()
        assert isinstance(data, dict)
        assert "profiles" in data
        print("=== PROFILS ===")
        print(json.dumps(data, indent=2, ensure_ascii=False))


def test_get_simulation_scenarios():
    with app.test_client() as client:
        response = client.get("/get_simulation_scenarios")
        assert response.status_code == 200
        data = response.get_json()
        assert isinstance(data, dict)
        assert "scenarios" in data
        print("=== SCÉNARIOS ===")
        print(json.dumps(data, indent=2, ensure_ascii=False))
