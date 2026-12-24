from fastapi.testclient import TestClient

from app.main import app


def test_health_and_validation(tmp_path, monkeypatch):
    client = TestClient(app)
    with client:
        assert client.get("/health").status_code == 200
        response = client.post("/consultations", json={"title": "Demo"})
        assert response.status_code == 200
        consultation_id = response.json()["id"]
        assert client.post(f"/consultations/{consultation_id}/clips?speaker_role=invalid", files={"audio": ("x.wav", b"x", "audio/wav")}).status_code == 422
        assert client.post(f"/consultations/{consultation_id}/clips?speaker_role=patient", files={"audio": ("x.txt", b"x", "text/plain")}).status_code == 415
