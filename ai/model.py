"""
ai/model.py
AIModel — loads trained model + scaler from disk and provides predict_proba().
Used by the live bot loop and backtesting engine.
"""
import os
import pickle
from typing import Optional, Tuple

import pandas as pd

from config.logging_config import get_logger
from features.engine import FeatureEngine

logger = get_logger(__name__)


class AIModel:
    """
    Wraps a trained sklearn model + scaler for live inference.
    Loads once at bot startup, then predict_proba() is called each cycle.
    """

    def __init__(self, model_path: str) -> None:
        self._model_path = model_path
        self._model = None
        self._scaler = None
        self._feature_columns = FeatureEngine.feature_columns()

    def load(self) -> None:
        """Load model + scaler from pickle file."""
        if not os.path.exists(self._model_path):
            logger.warning("Model file not found at %s. Using neutral probability.", self._model_path)
            return
        try:
            with open(self._model_path, "rb") as f:
                bundle = pickle.load(f)
            self._model = bundle["model"]
            self._scaler = bundle["scaler"]
            model_name = type(self._model).__name__
            logger.info("AI model loaded: %s from %s", model_name, self._model_path)
        except Exception as exc:
            logger.error("Failed to load model: %s", exc)
            self._model = None
            self._scaler = None

    def predict_proba(self, df: pd.DataFrame) -> float:
        """
        Takes the latest enriched DataFrame row, applies scaler,
        returns probability of upward move (float 0.0–1.0).

        Returns 0.5 (neutral) if model is not loaded — never raises.
        """
        if not self.is_loaded():
            return 0.5

        try:
            row = df[self._feature_columns].iloc[[-1]]
            row_scaled = self._scaler.transform(row)
            # Class 1 = upward move
            proba = float(self._model.predict_proba(row_scaled)[0][1])
            return round(proba, 4)
        except Exception as exc:
            logger.error("predict_proba error: %s", exc)
            return 0.5

    def is_loaded(self) -> bool:
        """Returns True if model and scaler are loaded and ready."""
        return self._model is not None and self._scaler is not None
