"""Tests for the /health endpoint."""

import time


async def test_health_returns_200(client):
    response = await client.get("/health")
    assert response.status_code == 200


async def test_health_returns_status_ok(client):
    response = await client.get("/health")
    assert response.json() == {"status": "ok"}


async def test_health_responds_under_100ms(client):
    start = time.monotonic()
    response = await client.get("/health")
    elapsed_ms = (time.monotonic() - start) * 1000
    assert response.status_code == 200
    assert elapsed_ms < 100, f"Health check took {elapsed_ms:.1f}ms, expected <100ms"
