"""
tests/test_api.py
Tests for api/server.py FastAPI endpoints.
"""
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def mock_bot_controller():
    """Minimal mock BotController for API tests."""
    class FakeController:
        async def start(self, symbol, interval):
            return {"success": True, "message": "Bot started", "symbol": symbol, "interval": interval, "mode": "PAPER"}
        async def stop(self):
            return {"success": True, "message": "Bot stopped"}
        def set_mode(self, mode):
            return {"success": True, "message": f"Mode set to {mode}", "mode": mode}
        def get_status(self):
            return {"bot_status": "STOPPED", "trading_mode": "PAPER", "started_at": None, "last_heartbeat": None}
    return FakeController()


@pytest.fixture
def app_with_mocks(mock_bot_controller, test_db):
    """Create app instance with mocked controller and state."""
    import importlib
    import api.server as server_module
    importlib.reload(server_module)  # fresh app

    from api.server import app
    from core.state import SharedState
    s = SharedState.__new__(SharedState)
    s._initialized = False
    s.initialize(test_db)

    app.state.bot_controller = mock_bot_controller
    app.state.ai_model = type("M", (), {"is_loaded": lambda self: False, "load": lambda self: None})()
    return app


@pytest.mark.asyncio
async def test_health_returns_200(app_with_mocks):
    async with AsyncClient(transport=ASGITransport(app=app_with_mocks), base_url="http://test") as client:
        resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert "status" in data
    assert data["status"] == "ok"


@pytest.mark.asyncio
async def test_get_balance(app_with_mocks):
    async with AsyncClient(transport=ASGITransport(app=app_with_mocks), base_url="http://test") as client:
        resp = await client.get("/balance")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_get_performance(app_with_mocks):
    async with AsyncClient(transport=ASGITransport(app=app_with_mocks), base_url="http://test") as client:
        resp = await client.get("/performance")
    assert resp.status_code == 200
    data = resp.json()
    assert "total_trades" in data


@pytest.mark.asyncio
async def test_post_bot_start(app_with_mocks):
    async with AsyncClient(transport=ASGITransport(app=app_with_mocks), base_url="http://test") as client:
        resp = await client.post("/bot/start", json={"symbol": "BTCUSDT", "interval": "1h"})
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("success") is True


@pytest.mark.asyncio
async def test_post_bot_stop(app_with_mocks):
    async with AsyncClient(transport=ASGITransport(app=app_with_mocks), base_url="http://test") as client:
        resp = await client.post("/bot/stop")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_post_bot_mode(app_with_mocks):
    async with AsyncClient(transport=ASGITransport(app=app_with_mocks), base_url="http://test") as client:
        resp = await client.post("/bot/mode", json={"mode": "PAPER"})
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("success") is True


@pytest.mark.asyncio
async def test_live_mode_blocked(app_with_mocks):
    """LIVE mode should return 403 without CONFIRM_LIVE_TRADING=true."""
    async with AsyncClient(transport=ASGITransport(app=app_with_mocks), base_url="http://test") as client:
        resp = await client.post("/bot/mode", json={"mode": "LIVE"})
    # Should be blocked (403) because CONFIRM_LIVE_TRADING=false in test env
    assert resp.status_code == 403
