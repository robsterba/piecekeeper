from pathlib import Path


async def test_health_ok(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_version_matches_version_file(client):
    expected = (Path(__file__).parents[2] / "VERSION").read_text(encoding="utf-8").strip()
    response = await client.get("/api/version")
    assert response.status_code == 200
    assert response.json() == {"version": expected}


async def test_openapi_served(client):
    response = await client.get("/api/openapi.json")
    assert response.status_code == 200
    assert response.json()["info"]["title"] == "PieceKeeper API"
