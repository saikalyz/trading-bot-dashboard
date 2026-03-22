"""
main.py
CLI entrypoint for the AI-Assisted Binance Trading Bot.
Handles: --collect, --train, --backtest

NO server startup logic here.
NO bot loop logic here.
The bot is started exclusively via the React dashboard → POST /bot/start API.
"""
import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

# Load .env before any other imports that read settings
load_dotenv()

from config.logging_config import get_logger, setup_logging
from config.settings import settings

setup_logging(settings.log_level)
logger = get_logger(__name__)


def cmd_collect(args) -> None:
    """--collect subcommand: Download historical candle data."""
    from data.collect_cli import run_collect
    run_collect(
        symbol=args.symbol,
        interval=args.interval,
        days_back=args.days,
    )


def cmd_train(args) -> None:
    """--train subcommand: Train AI model on stored candle data."""
    from ai.train import run_training
    metrics = run_training(
        symbol=args.symbol,
        interval=args.interval,
    )
    if metrics:
        logger.info("Training complete. Metrics: %s", metrics)
    else:
        logger.error("Training failed — check logs above.")
        sys.exit(1)


def cmd_backtest(args) -> None:
    """--backtest subcommand: Run backtesting engine on stored candle data."""
    from backtesting.engine import run_backtest
    results = run_backtest(
        symbol=args.symbol,
        interval=args.interval,
    )
    if not results:
        logger.error("Backtest failed — check logs above.")
        sys.exit(1)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading-bot",
        description="AI-Assisted Binance Futures Trading Bot — CLI",
    )

    subparsers = parser.add_subparsers(dest="command")
    subparsers.required = True

    # --collect
    collect_p = subparsers.add_parser("--collect", help="Download historical candle data")
    collect_p.add_argument("--symbol", default="BTCUSDT", help="Trading pair (default: BTCUSDT)")
    collect_p.add_argument("--interval", default="1h", help="Candle interval (default: 1h)")
    collect_p.add_argument("--days", type=int, default=365, help="Days of history to collect (default: 365)")
    collect_p.set_defaults(func=cmd_collect)

    # --train
    train_p = subparsers.add_parser("--train", help="Train AI model on stored candle data")
    train_p.add_argument("--symbol", default="BTCUSDT", help="Trading pair (default: BTCUSDT)")
    train_p.add_argument("--interval", default="1h", help="Candle interval (default: 1h)")
    train_p.set_defaults(func=cmd_train)

    # --backtest
    backtest_p = subparsers.add_parser("--backtest", help="Run backtesting on stored candle data")
    backtest_p.add_argument("--symbol", default="BTCUSDT", help="Trading pair (default: BTCUSDT)")
    backtest_p.add_argument("--interval", default="1h", help="Candle interval (default: 1h)")
    backtest_p.add_argument("--balance", type=float, default=1000.0, help="Initial balance (default: 1000.0)")
    backtest_p.set_defaults(func=cmd_backtest)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
