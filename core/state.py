"""
core/state.py
Thread-safe shared state singleton.
Every layer of the system (bot loop, API, risk manager, execution engine) reads
from and writes to this single object.

Usage:
    from core.state import state
"""
import json
import os
import threading
from collections import deque
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import create_engine, text


class SharedState:
    """
    Singleton shared state.
    All writes go through update() / update_many() which acquire a lock
    and persist to SQLite write-through.
    """

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    # ------------------------------------------------------------------
    # Initialization
    # ------------------------------------------------------------------

    def initialize(self, db_path: str = "data/trading.db") -> None:
        """
        Must be called once before use.
        Idempotent — safe to call multiple times.
        """
        if self._initialized:
            return

        self._write_lock = threading.Lock()
        self._db_path = db_path

        # ---- Bot section ----
        self.bot_status: str = "STOPPED"          # STOPPED | RUNNING | PAUSED | ERROR
        self.trading_mode: str = "TESTNET"         # TESTNET | LIVE | PAPER
        self.started_at: datetime | None = None
        self.last_heartbeat: datetime | None = None

        # ---- Market section ----
        self.current_symbol: str = "BTCUSDT"
        self.current_price: float | None = None
        self.last_candle_close: datetime | None = None

        # ---- Account section ----
        self.balance: float | None = None
        self.equity: float | None = None

        # ---- Active trade section ----
        self.trade_id: str | None = None
        self.direction: str | None = None          # LONG | SHORT | None
        self.entry_price: float | None = None
        self.quantity: float | None = None
        self.opened_at: datetime | None = None
        self.unrealised_pnl: float | None = None

        # ---- Risk section ----
        self.consecutive_losses: int = 0
        self.daily_loss: float = 0.0
        self.daily_loss_cap_hit: bool = False
        self.cooldown_until: datetime | None = None
        self.trading_allowed: bool = True

        # ---- Performance section ----
        self.total_trades: int = 0
        self.winning_trades: int = 0
        self.losing_trades: int = 0
        self.total_pnl: float = 0.0
        self.peak_balance: float | None = None
        self.max_drawdown: float = 0.0

        # ---- Signals section ----
        self.last_signal: str | None = None        # BUY | SELL | NONE | None
        self.last_ai_probability: float | None = None
        self.last_signal_time: datetime | None = None

        # ---- Trade history (in-memory cap 500) ----
        self.trade_history: list[dict] = []

        # ---- Recent logs (rolling 200) ----
        self.recent_logs: deque = deque(maxlen=200)

        # ---- Errors section ----
        self.last_error: str | None = None
        self.last_error_time: datetime | None = None
        self.error_count_session: int = 0

        # ---- Persistence ----
        self._engine = None
        self._setup_db()

        self._initialized = True

        # Attach StateLogHandler to root logger
        self._attach_log_handler()

    # ------------------------------------------------------------------
    # DB Setup
    # ------------------------------------------------------------------

    def _setup_db(self) -> None:
        """Create SQLite tables if they don't exist."""
        os.makedirs(os.path.dirname(self._db_path) if os.path.dirname(self._db_path) else ".", exist_ok=True)
        self._engine = create_engine(
            f"sqlite:///{self._db_path}",
            connect_args={"check_same_thread": False},
        )
        with self._engine.connect() as conn:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS trades (
                    trade_id TEXT PRIMARY KEY,
                    symbol TEXT,
                    direction TEXT,
                    entry_price REAL,
                    exit_price REAL,
                    quantity REAL,
                    pnl REAL,
                    status TEXT,
                    opened_at TEXT,
                    closed_at TEXT,
                    mode TEXT
                )
            """))
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS state_snapshot (
                    id INTEGER PRIMARY KEY DEFAULT 1,
                    snapshot_json TEXT,
                    updated_at TEXT
                )
            """))
            conn.commit()

    def _attach_log_handler(self) -> None:
        from core.state_log_handler import StateLogHandler
        from config.logging_config import install_state_log_handler
        handler = StateLogHandler(self)
        install_state_log_handler(handler)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    _SECTION_FIELDS: dict[str, list[str]] = {
        "bot": ["bot_status", "trading_mode", "started_at", "last_heartbeat"],
        "market": ["current_symbol", "current_price", "last_candle_close"],
        "account": ["balance", "equity"],
        "active_trade": [
            "trade_id", "direction", "entry_price", "quantity",
            "opened_at", "unrealised_pnl",
        ],
        "risk": [
            "consecutive_losses", "daily_loss", "daily_loss_cap_hit",
            "cooldown_until", "trading_allowed",
        ],
        "performance": [
            "total_trades", "winning_trades", "losing_trades", "total_pnl",
            "peak_balance", "max_drawdown",
        ],
        "signals": ["last_signal", "last_ai_probability", "last_signal_time"],
        "errors": ["last_error", "last_error_time", "error_count_session"],
    }

    def _persist_snapshot(self) -> None:
        """Write the current full state snapshot to SQLite (single row)."""
        try:
            snapshot = self.to_api_snapshot()
            now_str = datetime.now(timezone.utc).isoformat()
            with self._engine.connect() as conn:
                conn.execute(text("""
                    INSERT INTO state_snapshot (id, snapshot_json, updated_at)
                    VALUES (1, :snap, :ts)
                    ON CONFLICT(id) DO UPDATE SET
                        snapshot_json = excluded.snapshot_json,
                        updated_at = excluded.updated_at
                """), {"snap": json.dumps(snapshot), "ts": now_str})
                conn.commit()
        except Exception:
            pass  # Persistence failure must never crash the bot

    @staticmethod
    def _to_str(value: Any) -> Any:
        """Convert datetime → ISO string for serialization."""
        if isinstance(value, datetime):
            return value.isoformat()
        return value

    # ------------------------------------------------------------------
    # Public API — Getters / Setters
    # ------------------------------------------------------------------

    def update(self, section: str, field: str, value: Any) -> None:
        """Thread-safe setter. Sets attr, persists snapshot."""
        with self._write_lock:
            setattr(self, field, value)
            self._persist_snapshot()

    def update_many(self, section: str, updates: dict) -> None:
        """Batch update multiple fields in one lock acquisition."""
        with self._write_lock:
            for field, value in updates.items():
                setattr(self, field, value)
            self._persist_snapshot()

    def get(self, section: str, field: str) -> Any:
        """Thread-safe getter."""
        with self._write_lock:
            return getattr(self, field, None)

    def get_section(self, section: str) -> dict:
        """Returns a shallow copy of an entire section as dict."""
        fields = self._SECTION_FIELDS.get(section, [])
        with self._write_lock:
            return {f: self._to_str(getattr(self, f, None)) for f in fields}

    @property
    def win_rate(self) -> float:
        if self.total_trades == 0:
            return 0.0
        return round(self.winning_trades / self.total_trades, 4)

    # ------------------------------------------------------------------
    # Trade management
    # ------------------------------------------------------------------

    def add_trade(self, trade: dict) -> None:
        """Append to in-memory history (capped 500) AND write to SQLite."""
        with self._write_lock:
            self.trade_history.append(trade)
            if len(self.trade_history) > 500:
                self.trade_history = self.trade_history[-500:]
            self._write_trade_to_db(trade)

    def update_trade(self, trade_id: str, updates: dict) -> None:
        """Update trade record in memory and SQLite."""
        with self._write_lock:
            for t in self.trade_history:
                if t.get("trade_id") == trade_id:
                    t.update(updates)
                    break
            self._update_trade_in_db(trade_id, updates)

    def _write_trade_to_db(self, trade: dict) -> None:
        try:
            with self._engine.connect() as conn:
                conn.execute(text("""
                    INSERT OR REPLACE INTO trades
                        (trade_id, symbol, direction, entry_price, exit_price,
                         quantity, pnl, status, opened_at, closed_at, mode)
                    VALUES
                        (:trade_id, :symbol, :direction, :entry_price, :exit_price,
                         :quantity, :pnl, :status, :opened_at, :closed_at, :mode)
                """), {
                    "trade_id": trade.get("trade_id"),
                    "symbol": trade.get("symbol"),
                    "direction": trade.get("direction"),
                    "entry_price": trade.get("entry_price"),
                    "exit_price": trade.get("exit_price"),
                    "quantity": trade.get("quantity"),
                    "pnl": trade.get("pnl"),
                    "status": trade.get("status"),
                    "opened_at": self._to_str(trade.get("opened_at")),
                    "closed_at": self._to_str(trade.get("closed_at")),
                    "mode": trade.get("mode"),
                })
                conn.commit()
        except Exception:
            pass

    def _update_trade_in_db(self, trade_id: str, updates: dict) -> None:
        try:
            set_clauses = ", ".join(
                f"{k} = :{k}" for k in updates if k != "trade_id"
            )
            if not set_clauses:
                return
            params = {k: self._to_str(v) for k, v in updates.items()}
            params["trade_id"] = trade_id
            with self._engine.connect() as conn:
                conn.execute(
                    text(f"UPDATE trades SET {set_clauses} WHERE trade_id = :trade_id"),
                    params,
                )
                conn.commit()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------

    def add_log(self, level: str, module: str, message: str) -> None:
        """Append to rolling recent_logs deque."""
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": level,
            "module": module,
            "message": message,
        }
        # deque is thread-safe for append/popleft
        self.recent_logs.append(entry)

    # ------------------------------------------------------------------
    # Daily reset
    # ------------------------------------------------------------------

    def reset_daily(self) -> None:
        """Reset daily risk counters at UTC midnight."""
        with self._write_lock:
            self.daily_loss = 0.0
            self.daily_loss_cap_hit = False
            self._persist_snapshot()

    # ------------------------------------------------------------------
    # DB rehydration
    # ------------------------------------------------------------------

    def load_from_db(self) -> None:
        """
        On startup, rehydrate performance totals and recent trade history
        from SQLite so the dashboard shows historical context immediately.
        """
        try:
            with self._engine.connect() as conn:
                rows = conn.execute(text(
                    "SELECT * FROM trades ORDER BY opened_at DESC LIMIT 500"
                )).fetchall()
                columns = [
                    "trade_id", "symbol", "direction", "entry_price", "exit_price",
                    "quantity", "pnl", "status", "opened_at", "closed_at", "mode",
                ]
                self.trade_history = [dict(zip(columns, row)) for row in rows]
                self.trade_history.reverse()

                # Recompute aggregate performance
                closed = [t for t in self.trade_history if t.get("status") == "CLOSED"]
                self.total_trades = len(closed)
                self.winning_trades = sum(1 for t in closed if (t.get("pnl") or 0) > 0)
                self.losing_trades = sum(1 for t in closed if (t.get("pnl") or 0) <= 0)
                self.total_pnl = sum(t.get("pnl") or 0 for t in closed)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Snapshot for WebSocket / API
    # ------------------------------------------------------------------

    def to_api_snapshot(self) -> dict:
        """
        Complete serializable snapshot of all state for WebSocket broadcast.
        All datetimes as ISO strings. Must never raise.
        """
        try:
            return {
                # bot
                "bot_status": self.bot_status,
                "trading_mode": self.trading_mode,
                "started_at": self._to_str(self.started_at),
                "last_heartbeat": self._to_str(self.last_heartbeat),
                # market
                "current_symbol": self.current_symbol,
                "current_price": self.current_price,
                "last_candle_close": self._to_str(self.last_candle_close),
                # account
                "balance": self.balance,
                "equity": self.equity,
                # active trade
                "trade_id": self.trade_id,
                "direction": self.direction,
                "entry_price": self.entry_price,
                "quantity": self.quantity,
                "opened_at": self._to_str(self.opened_at),
                "unrealised_pnl": self.unrealised_pnl,
                # risk
                "consecutive_losses": self.consecutive_losses,
                "daily_loss": self.daily_loss,
                "daily_loss_cap_hit": self.daily_loss_cap_hit,
                "cooldown_until": self._to_str(self.cooldown_until),
                "trading_allowed": self.trading_allowed,
                # performance
                "total_trades": self.total_trades,
                "winning_trades": self.winning_trades,
                "losing_trades": self.losing_trades,
                "total_pnl": self.total_pnl,
                "win_rate": self.win_rate,
                "peak_balance": self.peak_balance,
                "max_drawdown": self.max_drawdown,
                # signals
                "last_signal": self.last_signal,
                "last_ai_probability": self.last_ai_probability,
                "last_signal_time": self._to_str(self.last_signal_time),
                # errors
                "last_error": self.last_error,
                "last_error_time": self._to_str(self.last_error_time),
                "error_count_session": self.error_count_session,
                # logs (last 50 for snapshot)
                "recent_logs": list(self.recent_logs)[-50:],
                # trade history (last 100 for snapshot)
                "trade_history": self.trade_history[-100:],
            }
        except Exception as e:
            return {"error": str(e)}


# Module-level singleton
state = SharedState()
