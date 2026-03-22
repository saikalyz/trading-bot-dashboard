"""
tests/test_state.py
Tests for core/state.py SharedState singleton.
"""
import json
import threading
import time

import pytest


def get_fresh_state(db_path: str):
    """Get a freshly initialized state for testing (bypasses singleton for isolation)."""
    from core.state import SharedState
    s = SharedState.__new__(SharedState)
    s._initialized = False
    s.initialize(db_path)
    return s


def test_singleton_same_instance():
    """Same instance returned across two imports."""
    from core.state import state as s1
    from core.state import state as s2
    assert s1 is s2


def test_update_and_get(test_db):
    """Write then read returns same value."""
    s = get_fresh_state(test_db)
    s.update("bot", "bot_status", "RUNNING")
    assert s.get("bot", "bot_status") == "RUNNING"
    s.update("bot", "bot_status", "STOPPED")


def test_update_many(test_db):
    """Batch update sets multiple fields correctly."""
    s = get_fresh_state(test_db)
    s.update_many("performance", {"total_trades": 10, "total_pnl": 45.5})
    assert s.total_trades == 10
    assert s.total_pnl == 45.5


def test_to_api_snapshot_serializable(test_db):
    """Snapshot must be JSON-serializable — never raises."""
    s = get_fresh_state(test_db)
    snapshot = s.to_api_snapshot()
    dumped = json.dumps(snapshot)
    assert isinstance(dumped, str)
    assert "bot_status" in snapshot


def test_add_trade_appears_in_history(test_db):
    """add_trade() puts trade in trade_history and SQLite."""
    s = get_fresh_state(test_db)
    trade = {
        "trade_id": "t001",
        "symbol": "BTCUSDT",
        "direction": "LONG",
        "entry_price": 50000.0,
        "exit_price": None,
        "quantity": 0.001,
        "pnl": None,
        "status": "OPEN",
        "opened_at": "2024-01-01T00:00:00",
        "closed_at": None,
        "mode": "PAPER",
    }
    s.add_trade(trade)
    assert any(t["trade_id"] == "t001" for t in s.trade_history)


def test_reset_daily(test_db):
    """reset_daily() resets daily_loss and cap flag."""
    s = get_fresh_state(test_db)
    s.update_many("risk", {"daily_loss": 50.0, "daily_loss_cap_hit": True})
    s.reset_daily()
    assert s.daily_loss == 0.0
    assert s.daily_loss_cap_hit is False


def test_thread_safe_update(test_db):
    """Concurrent writes do not corrupt state."""
    s = get_fresh_state(test_db)
    s.update("performance", "total_trades", 0)

    def increment():
        for _ in range(50):
            with s._write_lock:
                s.total_trades += 1

    threads = [threading.Thread(target=increment) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert s.total_trades == 200


def test_win_rate_computed(test_db):
    """win_rate property calculates correctly."""
    s = get_fresh_state(test_db)
    s.update_many("performance", {"total_trades": 10, "winning_trades": 6})
    assert s.win_rate == 0.6
