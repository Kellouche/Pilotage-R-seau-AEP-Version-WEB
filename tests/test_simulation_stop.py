import json
from pathlib import Path
import pytest
from app import create_app

@pytest.fixture
def client():
    app = create_app('testing')
    ancien = app.config.get('AUTH_REQUIRED', True)
    app.config['AUTH_REQUIRED'] = False  # transitoire : retiré en tâche S3
    try:
        with app.test_client() as client:
            yield client
    finally:
        app.config['AUTH_REQUIRED'] = ancien

def test_stop_simulation_endpoint(client):
    project_id = "Test"
    project_path = Path("projects") / project_id
    project_path.mkdir(parents=True, exist_ok=True)
    status_file = project_path / "simulation_status.json"

    # Set up a fake running simulation
    with open(status_file, "w", encoding="utf-8") as f:
        json.dump({
            "job_id": "test-job-123",
            "status": "running",
            "progress": 45,
            "message": "Calcul en cours..."
        }, f)

    # Call stop_simulation endpoint
    resp = client.post(f"/stop_simulation/{project_id}", json={"reason": "Arrêt demandé par test"})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["status"] == "cancelled"

    # Verify status file was updated
    status_resp = client.get(f"/simulation_status/{project_id}")
    status_data = status_resp.get_json()
    assert status_data["status"] == "cancelled"
    assert "Arrêt demandé par test" in status_data["message"]

