import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "desk.sqlite"
    monkeypatch.setenv("RIBWAVE_DB", str(db_path))
    monkeypatch.setenv("RIBWAVE_PBKDF2_ROUNDS", "800")
    from ribwave.api.app_routes import create_app

    application = create_app()
    return TestClient(application)


@pytest.fixture()
def auth(client):
    response = client.post("/api/studio/login", json={"badge": "rib01", "pin": "rib01"})
    assert response.status_code == 200, response.text
    token = response.json()["token"]
    return {"Authorization": f"Bearer {token}"}
