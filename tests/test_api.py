from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_wearable_recommendation_uses_baseline():
    response = client.post("/recommend", json={
        "topic": "sleep",
        "need": "better sleep",
        "time_available_minutes": 10,
        "wearable_data": {"sleep_hours": 5.5, "recovery_score": 35},
        "personal_baseline": {"avg_sleep_hours": 7.2, "avg_recovery_score": 72},
    })
    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "yellow"
    assert body["data_quality"] == "good"
    assert body["confidence"] == "high"
    assert any("personal average" in item for item in body["reasoning"])


def test_survey_returns_four_recommendation_types():
    response = client.post("/survey/recommend", json={
        "main_goal": "stress",
        "sleep_quality": 2,
        "stress_level": 9,
        "energy_level": 3,
        "time_available_minutes": 10,
        "dietary_preferences": ["vegetarian"],
    })
    body = response.json()
    assert response.status_code == 200
    assert set(body["recommendations"]) == {"food", "routine", "relaxation", "movement"}
    assert "vegetarian protein" in body["recommendations"]["food"]


def test_feedback_can_be_submitted_and_summarized():
    response = client.post("/feedback", json={
        "recommendation_id": "test-1", "helpful": True, "rating": 5,
    })
    assert response.status_code == 200
    summary = client.get("/feedback/summary")
    assert summary.status_code == 200
    assert summary.json()["feedback_count"] >= 1
