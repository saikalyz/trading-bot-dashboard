"""
config/logging_config.py
Centralized logging configuration for the trading bot.
All modules import get_logger() from here — never configure logging elsewhere.
"""
import logging
import logging.handlers
import os
from pathlib import Path


def setup_logging(log_level: str = "INFO") -> None:
    """
    Initialize logging once at application startup.
    Sets up console + rotating file handlers.
    """
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)

    log_file = log_dir / "trading_bot.log"

    level = getattr(logging, log_level.upper(), logging.INFO)

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # Remove existing handlers to avoid duplicates on re-init
    root_logger.handlers.clear()

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(fmt)
    root_logger.addHandler(console_handler)

    # Rotating file handler: 5 MB max, 3 backups
    file_handler = logging.handlers.RotatingFileHandler(
        log_file,
        maxBytes=5 * 1024 * 1024,  # 5 MB
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(fmt)
    root_logger.addHandler(file_handler)


def get_logger(name: str) -> logging.Logger:
    """
    Return a named logger.
    Usage: from config.logging_config import get_logger; logger = get_logger(__name__)
    """
    return logging.getLogger(name)


def install_state_log_handler(handler: logging.Handler) -> None:
    """
    Attach the StateLogHandler to the root logger after state is initialized.
    Called by core/state.py during initialization.
    """
    root_logger = logging.getLogger()
    # Avoid installing twice
    for h in root_logger.handlers:
        if type(h).__name__ == "StateLogHandler":
            return
    root_logger.addHandler(handler)
