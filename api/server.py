"""
api/server.py
FastAPI REST + WebSocket API for the React dashboard.
All data comes from SharedState. Bot control goes through BotController.

Start the server via: python api/run.py
"""
import asyncio
import json
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from config.logging_config import get_logger, setup_logging
from config.settings import settings
from core.state import state

logger = get_logger(__name__)

# ---- Request/Response models ----

class BotStartRequest(BaseModel):
    symbol: str = "BTCUSDT"
    interval: str = "1h"


class BotModeRequest(BaseModel):
    mode: str  # TESTNET | LIVE | PAPER


# ---- Application lifecycle ----

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """Initialize shared resources on startup, clean up on shutdown."""
    setup_logging(settings.log_level)

    # Initialize state
    state.initialize(settings.db_path)
    state.load_from_db()
    logger.info("SharedState initialized and rehydrated from DB.")

    # Load AI model
    from ai.model import AIModel
    app.state.ai_model = AIModel(settings.model_path)
    app.state.ai_model.load()

    # Initialize BotController
    from core.bot_controller import BotController
    app.state.bot_controller = BotController()

    logger.info("API server ready — mode=%s", settings.trading_mode)
    yield

    # Cleanup
    logger.info("API server shutting down.")


# ---- FastAPI app ----

app = FastAPI(
    title="Binance Trading Bot API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve React frontend static files (built with npm run build)
_FRONTEND_DIST = os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")
if os.path.isdir(_FRONTEND_DIST):
    app.mount("/assets", StaticFiles(directory=os.path.join(_FRONTEND_DIST, "assets")), name="assets")

# ---- WebSocket connection manager ----

class ConnectionManager:
    def __init__(self) -> None:
        self.active: list[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, data: str) -> None:
        dead = []
        for ws in self.active:
            try:
                await ws.send_text(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


manager = ConnectionManager()


# ---- REST Endpoints ----

@app.get("/health")
async def health():
    """API status + bot heartbeat age."""
    try:
        heartbeat = state.get("bot", "last_heartbeat")
        heartbeat_age = None
        if heartbeat:
            if isinstance(heartbeat, str):
                heartbeat = datetime.fromisoformat(heartbeat)
            heartbeat_age = (datetime.now(timezone.utc) - heartbeat.replace(tzinfo=timezone.utc)
                             if heartbeat.tzinfo is None else
                             (datetime.now(timezone.utc) - heartbeat)).total_seconds()
        return {
            "status": "ok",
            "bot_status": state.bot_status,
            "trading_mode": state.trading_mode,
            "heartbeat_age_seconds": heartbeat_age,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/balance")
async def get_balance():
    """Return account section from state."""
    return state.get_section("account")


@app.get("/trades")
async def get_trades(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    mode: str = Query(None),
):
    """Return trade history with optional filtering."""
    trades = state.trade_history.copy()
    if mode:
        trades = [t for t in trades if t.get("mode") == mode.upper()]
    total = len(trades)
    page = trades[offset: offset + limit]
    return {"total": total, "trades": page}


@app.get("/performance")
async def get_performance():
    """Return performance section from state."""
    perf = state.get_section("performance")
    perf["win_rate"] = state.win_rate
    return perf


@app.get("/signals")
async def get_signals():
    """Return signals section from state."""
    return state.get_section("signals")


@app.get("/risk")
async def get_risk():
    """Return risk section from state."""
    return state.get_section("risk")


@app.get("/logs")
async def get_logs(
    limit: int = Query(100, ge=1, le=200),
    level: str = Query(None),
):
    """Return recent logs, optionally filtered by level."""
    logs = list(state.recent_logs)
    if level:
        logs = [l for l in logs if l.get("level") == level.upper()]
    return {"logs": logs[-limit:]}


@app.get("/report/daily")
async def get_daily_report(date: str = Query(None)):
    """Return daily performance summary."""
    from monitoring.report import ReportGenerator
    reporter = ReportGenerator()
    dt = datetime.fromisoformat(date) if date else None
    return reporter.daily_summary(dt)


# ---- Bot Control Endpoints ----

@app.post("/bot/start")
async def bot_start(req: BotStartRequest):
    """Start the bot."""
    try:
        controller = app.state.bot_controller
        result = await controller.start(symbol=req.symbol, interval=req.interval)
        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("message"))
        return result
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/bot/stop")
async def bot_stop():
    """Stop the bot."""
    try:
        controller = app.state.bot_controller
        result = await controller.stop()
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/bot/mode")
async def bot_set_mode(req: BotModeRequest):
    """Change trading mode (only when bot is stopped)."""
    mode = req.mode.upper()
    if mode not in ("TESTNET", "LIVE", "PAPER"):
        raise HTTPException(status_code=400, detail="mode must be TESTNET, LIVE, or PAPER")
    if mode == "LIVE" and not settings.confirm_live_trading:
        raise HTTPException(
            status_code=403,
            detail="LIVE trading requires CONFIRM_LIVE_TRADING=true in .env. "
                   "This is a deliberate safety gate.",
        )
    try:
        controller = app.state.bot_controller
        result = controller.set_mode(mode)
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/bot/status")
async def bot_status():
    """Return current bot status."""
    controller = app.state.bot_controller
    return controller.get_status()


# ---- WebSocket ----

@app.websocket("/ws/live")
async def websocket_live(ws: WebSocket):
    """
    Broadcast state snapshot to all connected clients.
    - Every 2s while bot is RUNNING
    - Every 10s while STOPPED/PAUSED
    """
    await manager.connect(ws)
    logger.info("WebSocket client connected. Total: %d", len(manager.active))
    try:
        while True:
            snapshot = state.to_api_snapshot()
            await ws.send_text(json.dumps(snapshot))

            interval = 2 if state.bot_status == "RUNNING" else 10
            await asyncio.sleep(interval)
    except WebSocketDisconnect:
        manager.disconnect(ws)
        logger.info("WebSocket client disconnected. Total: %d", len(manager.active))
    except Exception as exc:
        manager.disconnect(ws)
        logger.error("WebSocket error: %s", exc)


# ---- SPA fallback — serve React index.html for all non-API routes ----

@app.get("/{full_path:path}", include_in_schema=False)
async def spa_fallback(full_path: str):
    """Serve React index.html for all frontend routes (SPA catch-all)."""
    index = os.path.join(_FRONTEND_DIST, "index.html")
    if os.path.isfile(index):
        return FileResponse(index)
    return {"error": "Frontend not built. Run: cd frontend && npm run build"}
