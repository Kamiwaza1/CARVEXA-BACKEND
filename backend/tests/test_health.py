def test_health_reports_model(client):
    r = client.get("/health")
    assert r.json() == {"status": "ok", "model_loaded": True, "model_version": "test-model"}
