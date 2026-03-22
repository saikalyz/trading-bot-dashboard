"""
config/settings.py
Pydantic BaseSettings — loads from .env, validates all fields, runs safety guards at import time.

Usage:
    from config.settings import settings
"""
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Binance credentials
    binance_api_key: str = "your_key_here"
    binance_api_secret: str = "your_secret_here"

    # Trading mode
    trading_mode: str = "TESTNET"

    # Live trading safety gate
    confirm_live_trading: bool = False

    # Logging
    log_level: str = "INFO"

    # Storage paths
    db_path: str = "data/trading.db"
    model_path: str = "ai/model.pkl"

    # API server
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # Paper trading
    paper_balance: float = 1000.0

    # ------------------------------------------------------------------
    # Validators
    # ------------------------------------------------------------------

    @field_validator("trading_mode")
    @classmethod
    def validate_trading_mode(cls, v: str) -> str:
        allowed = {"TESTNET", "LIVE", "PAPER"}
        v = v.upper()
        if v not in allowed:
            raise ValueError(f"trading_mode must be one of {allowed}, got '{v}'")
        return v

    @model_validator(mode="after")
    def run_safety_guards(self) -> "Settings":
        """
        All safety guards run at import time.
        If the environment is misconfigured, the process fails immediately.
        """
        placeholder_keys = {"your_key_here", "", "YOUR_KEY_HERE"}

        # Guard 1: LIVE trading requires explicit confirmation
        if self.trading_mode == "LIVE" and not self.confirm_live_trading:
            raise RuntimeError(
                "LIVE trading requires CONFIRM_LIVE_TRADING=true in .env. "
                "This is a deliberate safety gate."
            )

        # Guard 2: Non-PAPER modes require real API keys
        if self.trading_mode != "PAPER":
            if (
                self.binance_api_key in placeholder_keys
                or self.binance_api_secret in placeholder_keys
            ):
                raise RuntimeError(
                    f"TRADING_MODE={self.trading_mode} requires valid "
                    "BINANCE_API_KEY and BINANCE_API_SECRET in .env. "
                    "Set TRADING_MODE=PAPER to run without credentials."
                )
        return self

    # ------------------------------------------------------------------
    # Safe representation (masks API credentials)
    # ------------------------------------------------------------------

    def __repr__(self) -> str:
        key_tail = self.binance_api_key[-4:] if len(self.binance_api_key) >= 4 else "****"
        secret_tail = self.binance_api_secret[-4:] if len(self.binance_api_secret) >= 4 else "****"
        return (
            f"Settings("
            f"trading_mode={self.trading_mode!r}, "
            f"binance_api_key=****{key_tail}, "
            f"binance_api_secret=****{secret_tail}, "
            f"api_port={self.api_port}"
            f")"
        )

    def __str__(self) -> str:
        return self.__repr__()


# Singleton — validated once at import time
settings = Settings()
