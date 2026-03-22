"""
ai/train.py
ML training pipeline for next-candle direction prediction.
Called via: python main.py --train --symbol BTCUSDT --interval 1h

Pipeline: load → features → split → scale → train → evaluate → save best model
"""
import os
import pickle
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import TimeSeriesSplit
from sklearn.preprocessing import StandardScaler

from config.logging_config import get_logger
from config.settings import settings
from data.storage import DataStorage
from features.engine import FeatureEngine

logger = get_logger(__name__)


def run_training(
    symbol: str = "BTCUSDT",
    interval: str = "1h",
    test_size: float = 0.2,
) -> dict:
    """
    End-to-end training pipeline.
    Returns metrics dict of the best model.
    """
    logger.info("=== Training started: %s %s ===", symbol, interval)

    # ------------------------------------------------------------------
    # 1. Load data
    # ------------------------------------------------------------------
    storage = DataStorage(settings.db_path)
    df = storage.load_candles(symbol, interval, limit=50_000)

    if df.empty:
        logger.error(
            "No data found for %s %s. Run --collect first.", symbol, interval
        )
        return {}

    logger.info("Loaded %d candles", len(df))

    # ------------------------------------------------------------------
    # 2. Feature engineering + target
    # ------------------------------------------------------------------
    engine = FeatureEngine()
    df = engine.compute(df, add_target=True)
    logger.info("Feature engineering complete: %d rows", len(df))

    feature_cols = FeatureEngine.feature_columns()
    X = df[feature_cols].values
    y = df["target"].values

    # ------------------------------------------------------------------
    # 3. Chronological train/test split (NO shuffle — time series)
    # ------------------------------------------------------------------
    split_idx = int(len(X) * (1 - test_size))
    X_train, X_test = X[:split_idx], X[split_idx:]
    y_train, y_test = y[:split_idx], y[split_idx:]
    logger.info("Train: %d rows | Test: %d rows", len(X_train), len(X_test))

    # ------------------------------------------------------------------
    # 4. Scale — fit on train only, transform both
    # ------------------------------------------------------------------
    scaler = StandardScaler()
    X_train_sc = scaler.fit_transform(X_train)
    X_test_sc = scaler.transform(X_test)

    # ------------------------------------------------------------------
    # 5. Cross-validation on train set (TimeSeriesSplit)
    # ------------------------------------------------------------------
    tscv = TimeSeriesSplit(n_splits=5)

    models = {
        "LogisticRegression": LogisticRegression(
            class_weight="balanced",
            max_iter=1000,
            random_state=42,
        ),
        "RandomForest": RandomForestClassifier(
            n_estimators=100,
            class_weight="balanced",
            n_jobs=-1,
            random_state=42,
        ),
    }

    best_model = None
    best_model_name = ""
    best_roc_auc = -1.0
    all_metrics: dict[str, dict] = {}

    for model_name, model in models.items():
        logger.info("Training %s…", model_name)

        # Time-series CV on train set
        cv_aucs = []
        for fold, (tr_idx, val_idx) in enumerate(tscv.split(X_train_sc)):
            model.fit(X_train_sc[tr_idx], y_train[tr_idx])
            val_proba = model.predict_proba(X_train_sc[val_idx])[:, 1]
            fold_auc = roc_auc_score(y_train[val_idx], val_proba)
            cv_aucs.append(fold_auc)

        mean_cv_auc = float(np.mean(cv_aucs))
        logger.info("  CV ROC-AUC (5-fold): %.4f ± %.4f", mean_cv_auc, float(np.std(cv_aucs)))

        # Final fit on full train set
        model.fit(X_train_sc, y_train)

        # Evaluate on test set
        y_pred = model.predict(X_test_sc)
        y_proba = model.predict_proba(X_test_sc)[:, 1]

        metrics = {
            "accuracy": round(accuracy_score(y_test, y_pred), 4),
            "precision": round(precision_score(y_test, y_pred, zero_division=0), 4),
            "recall": round(recall_score(y_test, y_pred, zero_division=0), 4),
            "f1": round(f1_score(y_test, y_pred, zero_division=0), 4),
            "roc_auc": round(roc_auc_score(y_test, y_proba), 4),
            "cv_roc_auc_mean": round(mean_cv_auc, 4),
        }
        all_metrics[model_name] = metrics

        logger.info(
            "  [%s] Acc=%.4f Prec=%.4f Rec=%.4f F1=%.4f ROC-AUC=%.4f",
            model_name,
            metrics["accuracy"],
            metrics["precision"],
            metrics["recall"],
            metrics["f1"],
            metrics["roc_auc"],
        )

        if metrics["roc_auc"] > best_roc_auc:
            best_roc_auc = metrics["roc_auc"]
            best_model = model
            best_model_name = model_name

    # ------------------------------------------------------------------
    # 6. Save best model + scaler as single pickle
    # ------------------------------------------------------------------
    os.makedirs(os.path.dirname(settings.model_path) if os.path.dirname(settings.model_path) else ".", exist_ok=True)

    bundle = {
        "model": best_model,
        "scaler": scaler,
        "feature_columns": feature_cols,
        "model_name": best_model_name,
        "symbol": symbol,
        "interval": interval,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "metrics": all_metrics[best_model_name],
    }

    with open(settings.model_path, "wb") as f:
        pickle.dump(bundle, f)

    logger.info(
        "=== Best model: %s (ROC-AUC=%.4f) saved to %s ===",
        best_model_name,
        best_roc_auc,
        settings.model_path,
    )

    return {"best_model": best_model_name, **all_metrics[best_model_name]}
