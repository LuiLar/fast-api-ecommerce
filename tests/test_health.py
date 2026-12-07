from fastapi.testclient import TestClient

from app.main import app


def test_root_says_server_is_alive():
    client = TestClient(app)

    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {"message": "Server is alive!"}
