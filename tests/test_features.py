"""
tests/test_features.py
Tests for features/engine.py FeatureEngine.
"""
import numpy as np
import pandas as pd
import pytest

from features.engine import FeatureEngine


def test_all_columns_present(enriched_df):
    """Output DataFrame must have all expected indicator columns."""
    expected = FeatureEngine.feature_columns()
    for col in expected:
        assert col in enriched_df.columns, f"Missing column: {col}"


def test_no_nan_rows(enriched_df):
    """No NaN values in feature columns after compute()."""
    feature_cols = FeatureEngine.feature_columns()
    for col in feature_cols:
        assert enriched_df[col].isna().sum() == 0, f"NaN in column: {col}"


def test_output_is_copy(sample_ohlcv_df):
    """compute() must return a copy — input not mutated."""
    original_len = len(sample_ohlcv_df)
    engine = FeatureEngine()
    enriched = engine.compute(sample_ohlcv_df)
    assert len(sample_ohlcv_df) == original_len  # original unchanged
    assert enriched is not sample_ohlcv_df


def test_target_column_binary(sample_ohlcv_df):
    """add_target=True adds binary 0/1 column."""
    engine = FeatureEngine()
    df = engine.compute(sample_ohlcv_df, add_target=True)
    assert "target" in df.columns
    assert set(df["target"].unique()).issubset({0, 1})


def test_target_not_added_by_default(enriched_df):
    """target column NOT present when add_target=False (default)."""
    assert "target" not in enriched_df.columns


def test_float64_types(enriched_df):
    """All indicator columns must be float64."""
    feature_cols = FeatureEngine.feature_columns()
    for col in feature_cols:
        assert enriched_df[col].dtype == "float64", f"Column {col} is not float64"


def test_fewer_rows_after_warmup(sample_ohlcv_df, enriched_df):
    """Output should have fewer rows than input due to indicator warmup."""
    assert len(enriched_df) < len(sample_ohlcv_df)


def test_empty_input():
    """compute() on empty DataFrame returns empty without crashing."""
    engine = FeatureEngine()
    empty = pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])
    result = engine.compute(empty)
    assert result.empty
