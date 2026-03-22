"""
broker/binance_futures.py
Binance Futures broker implementation.
- Supports TESTNET and LIVE modes (switched via settings.trading_mode)
- Retry logic with exponential backoff
- Rate-limit awareness
- WebSocket candle stream
- Leverage cap at 5x

All Binance API calls in the codebase go through this file ONLY.
"""
import time
import uuid
from datetime import datetime, timezone
from typing import Callable

import pandas as pd
from binance.client import Client
from binance.exceptions import BinanceAPIException
from binance.websockets import BinanceSocketManager  # type: ignore

from broker.interface import BrokerInterface
from config.logging_config import get_logger
from config.settings import settings
from core.state import state

logger = get_logger(__name__)

# Binance Futures endpoints
_TESTNET_URL = "https://testnet.binancefuture.com"
_LIVE_URL = "https://fapi.binance.com"

# Safety cap
_MAX_LEVERAGE = 5

# Rate limit: Binance allows 1200 weight/min; back off at 80%
_RATE_LIMIT_THRESHOLD = 960


class BinanceFuturesBroker(BrokerInterface):
    """
    Binance Futures broker.
    Instantiated once per bot session by BotController.
    """

    def __init__(self) -> None:
        self._client: Client | None = None
        self._bm: BinanceSocketManager | None = None
        self._ws_conn_key: str | None = None
        self._request_weight: int = 0
        self._weight_reset_ts: float = time.time()

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------

    def connect(self) -> bool:
        """
        Build the Binance client for the configured trading mode.
        Returns True on success, False on failure.
        """
        try:
            testnet = settings.trading_mode == "TESTNET"
            self._client = Client(
                api_key=settings.binance_api_key,
                api_secret=settings.binance_api_secret,
                testnet=testnet,
            )
            # Quick ping to validate connectivity
            self._client.futures_ping()
            logger.info(
                "Binance Futures connected — mode=%s testnet=%s",
                settings.trading_mode,
                testnet,
            )
            return True
        except Exception as exc:
            logger.error("Binance connect failed: %s", exc)
            state.update_many("errors", {
                "last_error": str(exc),
                "last_error_time": datetime.now(timezone.utc),
                "error_count_session": state.error_count_session + 1,
            })
            return False

    def reconnect(self) -> bool:
        """Attempt reconnect up to 5 times before setting bot_status=ERROR."""
        for attempt in range(1, 6):
            logger.warning("Reconnect attempt %d/5…", attempt)
            if self.connect():
                return True
            time.sleep(2 ** attempt)
        logger.error("All reconnect attempts failed. Setting bot status to ERROR.")
        state.update("bot", "bot_status", "ERROR")
        return False

    # ------------------------------------------------------------------
    # Rate limit helper
    # ------------------------------------------------------------------

    def _check_rate_limit(self, weight: int = 1) -> None:
        """Sleep if approaching the 1200-weight-per-minute Binance limit."""
        now = time.time()
        if now - self._weight_reset_ts >= 60:
            self._request_weight = 0
            self._weight_reset_ts = now

        self._request_weight += weight
        if self._request_weight >= _RATE_LIMIT_THRESHOLD:
            sleep_secs = 60 - (now - self._weight_reset_ts)
            if sleep_secs > 0:
                logger.warning(
                    "Approaching Binance rate limit (%d/1200). Sleeping %.1fs.",
                    self._request_weight,
                    sleep_secs,
                )
                time.sleep(sleep_secs)
            self._request_weight = 0
            self._weight_reset_ts = time.time()

    # ------------------------------------------------------------------
    # Retry wrapper
    # ------------------------------------------------------------------

    def _retry(self, fn: Callable, *args, **kwargs):
        """
        Call fn with exponential backoff on retryable errors.
        Retries on BinanceAPIException 5xx, ConnectionError, TimeoutError.
        """
        last_exc = None
        for attempt in range(3):
            try:
                return fn(*args, **kwargs)
            except BinanceAPIException as exc:
                if exc.status_code and exc.status_code >= 500:
                    last_exc = exc
                    wait = 2 ** attempt
                    logger.warning(
                        "Binance 5xx error (attempt %d): %s — retrying in %ds",
                        attempt + 1, exc, wait,
                    )
                    time.sleep(wait)
                else:
                    raise
            except (ConnectionError, TimeoutError) as exc:
                last_exc = exc
                wait = 2 ** attempt
                logger.warning(
                    "Connection error (attempt %d): %s — retrying in %ds",
                    attempt + 1, exc, wait,
                )
                time.sleep(wait)
        raise last_exc

    # ------------------------------------------------------------------
    # Account
    # ------------------------------------------------------------------

    def get_balance(self) -> float:
        """Return USDT available balance. Writes to state.account.balance."""
        self._check_rate_limit(5)
        data = self._retry(self._client.futures_account_balance)
        for asset in data:
            if asset.get("asset") == "USDT":
                balance = float(asset.get("availableBalance", 0.0))
                state.update("account", "balance", balance)
                return balance
        return 0.0

    # ------------------------------------------------------------------
    # Market data
    # ------------------------------------------------------------------

    def get_candles(
        self,
        symbol: str,
        interval: str,
        limit: int = 100,
    ) -> pd.DataFrame:
        """
        Fetch most recent `limit` candles for the symbol/interval pair.
        Returns DataFrame: [timestamp, open, high, low, close, volume]
        """
        self._check_rate_limit(2)
        raw = self._retry(
            self._client.futures_klines,
            symbol=symbol,
            interval=interval,
            limit=limit,
        )
        df = pd.DataFrame(raw, columns=[
            "timestamp", "open", "high", "low", "close", "volume",
            "close_time", "quote_volume", "trades",
            "taker_buy_base", "taker_buy_quote", "ignore",
        ])
        df = df[["timestamp", "open", "high", "low", "close", "volume"]].copy()
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = df[col].astype(float)
        df.dropna(inplace=True)
        df.sort_values("timestamp", inplace=True)
        df.reset_index(drop=True, inplace=True)
        return df

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------

    def place_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        order_type: str = "MARKET",
    ) -> dict:
        """
        Place a futures order.
        side: 'BUY' or 'SELL'
        """
        # Live trading safety gate
        if settings.trading_mode == "LIVE" and not settings.confirm_live_trading:
            raise RuntimeError(
                "LIVE trading requires CONFIRM_LIVE_TRADING=true in .env."
            )

        logger.info(
            "Placing order: symbol=%s side=%s qty=%s type=%s",
            symbol, side, quantity, order_type,
        )
        self._check_rate_limit(1)
        result = self._retry(
            self._client.futures_create_order,
            symbol=symbol,
            side=side,
            type=order_type,
            quantity=quantity,
        )
        logger.info("Order response: %s", result)
        return {
            "order_id": str(result.get("orderId", uuid.uuid4())),
            "status": result.get("status", "UNKNOWN"),
            "price": float(result.get("avgPrice") or result.get("price") or 0),
            "raw": result,
        }

    def close_position(self, symbol: str) -> dict:
        """Close the current open position for symbol."""
        positions = self.get_open_positions()
        for pos in positions:
            if pos.get("symbol") == symbol:
                side = "SELL" if pos.get("direction") == "LONG" else "BUY"
                qty = abs(float(pos.get("quantity", 0)))
                if qty > 0:
                    result = self.place_order(symbol, side, qty)
                    pnl = float(pos.get("unrealised_pnl", 0))
                    return {"order_id": result["order_id"], "status": result["status"], "pnl": pnl}
        return {"order_id": None, "status": "NO_POSITION", "pnl": 0.0}

    def get_open_positions(self) -> list[dict]:
        """Return list of open futures positions."""
        self._check_rate_limit(5)
        raw = self._retry(self._client.futures_position_information)
        result = []
        for p in raw:
            qty = float(p.get("positionAmt", 0))
            if qty != 0:
                result.append({
                    "symbol": p.get("symbol"),
                    "direction": "LONG" if qty > 0 else "SHORT",
                    "quantity": abs(qty),
                    "entry_price": float(p.get("entryPrice", 0)),
                    "unrealised_pnl": float(p.get("unRealizedProfit", 0)),
                    "leverage": int(p.get("leverage", 1)),
                })
        return result

    def get_order_status(self, order_id: str, symbol: str) -> dict:
        """Return the status of a specific order."""
        self._check_rate_limit(1)
        result = self._retry(
            self._client.futures_get_order,
            symbol=symbol,
            orderId=order_id,
        )
        return {
            "order_id": str(result.get("orderId")),
            "status": result.get("status"),
            "price": float(result.get("avgPrice") or result.get("price") or 0),
        }

    def set_leverage(self, symbol: str, leverage: int) -> None:
        """Set leverage. Raises ValueError if > MAX_LEVERAGE."""
        if leverage > _MAX_LEVERAGE:
            raise ValueError(
                f"Leverage {leverage}x exceeds safety cap of {_MAX_LEVERAGE}x."
            )
        self._check_rate_limit(1)
        self._retry(
            self._client.futures_change_leverage,
            symbol=symbol,
            leverage=leverage,
        )
        logger.info("Leverage set: symbol=%s leverage=%dx", symbol, leverage)

    # ------------------------------------------------------------------
    # WebSocket candle stream
    # ------------------------------------------------------------------

    def start_candle_stream(
        self,
        symbol: str,
        interval: str,
        callback: Callable,
    ) -> None:
        """
        Subscribe to kline WebSocket stream for real-time candle updates.
        Calls callback(candle_dict) on each tick.
        Also writes current_price to state.
        """
        def _handle(msg: dict) -> None:
            try:
                kline = msg.get("k", {})
                price = float(kline.get("c", 0))
                state.update("market", "current_price", price)
                callback(kline)
            except Exception as exc:
                logger.error("WebSocket candle handler error: %s", exc)

        if self._bm is None:
            self._bm = BinanceSocketManager(self._client)

        socket_key = f"{symbol.lower()}@kline_{interval}"
        self._ws_conn_key = self._bm.start_symbol_ticker_socket(symbol, _handle)
        self._bm.start()
        logger.info("WebSocket candle stream started: %s %s", symbol, interval)

    def stop_candle_stream(self) -> None:
        """Stop the WebSocket candle stream."""
        if self._bm and self._ws_conn_key:
            self._bm.stop_socket(self._ws_conn_key)
            self._bm.close()
            self._bm = None
            logger.info("WebSocket candle stream stopped.")
