"""
tests/test_risk.py
Tests for risk/manager.py RiskManager.
"""
from datetime import datetime, timezone, timedelta

import pytest


def fresh_state(db_path):
    from core.state import SharedState
    s = SharedState.__new__(SharedState)
    s._initialized = False
    s.initialize(db_path)
    return s


def fresh_manager():
    from risk.manager import RiskManager
    return RiskManager()


def test_trade_allowed_by_default(test_db):
    s = fresh_state(test_db)
    rm = fresh_manager()
    allowed, reason = rm.is_trade_allowed()
    assert allowed is True
    assert reason == ""


def test_trade_blocked_on_daily_cap(test_db):
    s = fresh_state(test_db)
    s.update_many("risk", {"daily_loss_cap_hit": True, "trading_allowed": False})
    rm = fresh_manager()
    allowed, reason = rm.is_trade_allowed()
    assert allowed is False
    assert "daily loss cap" in reason.lower() or "daily" in reason.lower()


def test_trade_blocked_on_cooldown(test_db):
    s = fresh_state(test_db)
    future = datetime.now(timezone.utc) + timedelta(minutes=30)
    s.update("risk", "cooldown_until", future)
    rm = fresh_manager()
    allowed, reason = rm.is_trade_allowed()
    assert allowed is False
    assert "cooldown" in reason.lower()


def test_consecutive_losses_triggers_cooldown(test_db):
    s = fresh_state(test_db)
    s.update("account", "balance", 1000.0)
    rm = fresh_manager()
    rm.set_day_start_balance(1000.0)

    # Record 3 consecutive losses
    for _ in range(3):
        rm.record_trade_outcome(pnl=-5.0)

    cooldown = s.get("risk", "cooldown_until")
    assert cooldown is not None
    assert s.get("risk", "trading_allowed") is False


def test_win_resets_consecutive_losses(test_db):
    s = fresh_state(test_db)
    s.update("account", "balance", 1000.0)
    rm = fresh_manager()
    rm.set_day_start_balance(1000.0)

    # 2 losses then a win
    rm.record_trade_outcome(pnl=-5.0)
    rm.record_trade_outcome(pnl=-5.0)
    rm.record_trade_outcome(pnl=10.0)

    assert s.consecutive_losses == 0


def test_cooldown_expires(test_db):
    s = fresh_state(test_db)
    # Set cooldown in the past
    past = datetime.now(timezone.utc) - timedelta(seconds=1)
    s.update_many("risk", {
        "cooldown_until": past,
        "consecutive_losses": 3,
        "trading_allowed": False,
    })
    rm = fresh_manager()
    rm.check_cooldown_expiry()

    assert s.get("risk", "trading_allowed") is True
    assert s.get("risk", "consecutive_losses") == 0


def test_position_size_respects_max_risk():
    """Position size should be 1% of balance / entry_price, respecting minimum."""
    rm = fresh_manager()
    # Use a lower price so raw qty > 0.001 minimum
    size = rm.calculate_position_size(balance=10000.0, entry_price=1000.0)
    expected = round((10000.0 * 0.01) / 1000.0, 3)  # = 0.1
    assert size == expected
    assert size > 0


def test_position_size_minimum():
    """Position size minimum is 0.001."""
    rm = fresh_manager()
    size = rm.calculate_position_size(balance=1.0, entry_price=100000.0)
    assert size >= 0.001
