def test_catalog_lists_brands_models_and_options(client):
    r = client.get("/api/v1/catalog")
    assert r.status_code == 200
    body = r.json()
    assert body["years"] == [2021, 2025, 2026]
    brands = {b["brand"]: b["models"] for b in body["brands"]}
    assert brands == {"Kia": ["Niro"], "Volkswagen": ["Golf"]}  # placeholders hidden
    assert "petrol" in body["fuels"] and "manual" in body["transmissions"]
