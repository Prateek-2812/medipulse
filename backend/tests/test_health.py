"""
tests/test_health.py
---------------------
Smoke test for the /health endpoint.
Run with:  pytest backend/tests/
"""

import pytest
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, patch

from app.main import app


@pytest.mark.asyncio
async def test_health_endpoint():
    # Patch DB connectivity so the test doesn't need running containers
    with patch("app.core.database.connect_all", new_callable=AsyncMock), \
         patch("app.core.database.dispose_all", new_callable=AsyncMock):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
