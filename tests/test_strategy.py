"""
tests/test_strategy.py
Tests for strategy/hybrid_strategy.py HybridStrategy.
"""
import pandas as pd
import pytest

from features.engine import FeatureEngine
from strategy.hybrid_strategy import HybridStrategy
from tests.mocks.mock_broker import _make_ohlcv


def _make_enriched(n: int = 200) -> pd.DataFrame:
    df = _make_ohlcv(n)
    engine = FeatureEngine()
    return engine.compute(df)


def _patch_row(df: pd.DataFrame, **overrides) -> pd.DataFrame:
    """Return a copy with the last row's columns patched."""
    out = df.copy()
    for k, v in overrides.items():
        out.loc[out.index[-1], k] = v
    return out


def test_buy_signal():
    """All buy conditions true → BUY signal."""
    strategy = HybridStrategy(ai_buy_threshold=0.60)
    df = _make_enriched()
    row = df.iloc[-1]
    price = row["ema_50"] + 500   # above ema_50
    df = _patch_row(
        df,
        close=price,
        ema_10=row["ema_20"] + 100,  # ema10 > ema20
        rsi_14=55.0,                  # below 70 (not overbought)
    )
    signal = strategy.generate_signal(df, ai_probability=0.65)
    assert signal == "BUY"


def test_sell_signal():
    """All sell conditions true → SELL signal."""
    strategy = HybridStrategy(ai_sell_threshold=0.40)
    df = _make_enriched()
    row = df.iloc[-1]
    price = row["ema_50"] - 500   # below ema_50
    df = _patch_row(
        df,
        close=price,
        ema_10=row["ema_20"] - 100,  # ema10 < ema20
        rsi_14=45.0,                   # above 30 (not oversold)
    )
    signal = strategy.generate_signal(df, ai_probability=0.35)
    assert signal == "SELL"


def test_no_signal_when_mixed():
    """Partial conditions → NONE."""
    strategy = HybridStrategy()
    df = _make_enriched()
    # AI probability neutral — neither buy nor sell threshold met
    signal = strategy.generate_signal(df, ai_probability=0.5)
    assert signal == "NONE"


def test_ai_threshold_blocks_trade():
    """AI probability below buy threshold blocks BUY even if rules pass."""
    strategy = HybridStrategy(ai_buy_threshold=0.70)
    df = _make_enriched()
    row = df.iloc[-1]
    df = _patch_row(
        df,
        close=row["ema_50"] + 500,
        ema_10=row["ema_20"] + 100,
        rsi_14=55.0,
    )
    # ai_probability below threshold
    signal = strategy.generate_signal(df, ai_probability=0.60)
    assert signal == "NONE"


def test_empty_df():
    """Empty DataFrame returns NONE without crashing."""
    strategy = HybridStrategy()
    df = pd.DataFrame()
    signal = strategy.generate_signal(df, ai_probability=0.7)
    assert signal == "NONE"
