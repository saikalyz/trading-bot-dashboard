"""
strategy/base.py
Abstract base class for all trading strategies.
"""
from abc import ABC, abstractmethod

import pandas as pd


class StrategyInterface(ABC):
    """
    All strategies implement this interface.
    The execution engine calls generate_signal() each cycle.
    """

    @abstractmethod
    def generate_signal(self, df: pd.DataFrame, ai_probability: float) -> str:
        """
        Analyze the enriched DataFrame and AI probability, return a signal.

        Args:
            df: Enriched DataFrame (with all feature columns computed)
            ai_probability: Float 0.0–1.0 from AIModel.predict_proba()

        Returns:
            "BUY" | "SELL" | "NONE"
        """
        ...
