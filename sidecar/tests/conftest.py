import pytest
from httpx import AsyncClient, ASGITransport


@pytest.fixture
async def client():
    """Async HTTP client connected to the FastAPI app via ASGI transport."""
    from main import app  # noqa: PLC0415 — imported here to avoid circular issues

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac
