# AI-Assisted Binance Trading Bot

A production-grade algorithmic trading bot for Binance Futures, combining rule-based technical analysis with an ML model for signal generation. Controlled entirely through a React dashboard.

---

## Project Overview

- **Broker**: Binance Futures (Testnet / Live switchable)
- **AI Model**: Logistic Regression + Random Forest ensemble, trained on OHLCV + technical indicators
- **Strategy**: Hybrid — rule-based filters gated by AI probability threshold
- **Risk Controls**: 1% per-trade cap, 3-loss cooldown, 5% daily loss ceiling
- **Frontend**: React dashboard (sole start/stop/mode control surface)
- **Storage**: SQLite via SQLAlchemy Core

---

## Setup Instructions

```bash
# 1. Clone and enter the project
git clone <repo-url>
cd trading-bot

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env with your Binance API keys

# 5. Create data directory
mkdir -p data logs
```

---

## CLI Usage

```bash
# Download historical candle data
python main.py --collect --symbol BTCUSDT --interval 1h --days 365

# Train the AI model
python main.py --train --symbol BTCUSDT --interval 1h

# Run backtesting simulation
python main.py --backtest --symbol BTCUSDT --interval 1h
```

---

## Start the API Server

```bash
python api/run.py
# API available at http://localhost:8000
# Docs at http://localhost:8000/docs
```

---

## Start the React Dashboard

```bash
cd frontend
npm install
npm run dev
# Dashboard at http://localhost:5173
```

---

## Environment Variables Reference

| Variable | Default | Description |
|---|---|---|
| `BINANCE_API_KEY` | — | Your Binance API key |
| `BINANCE_API_SECRET` | — | Your Binance API secret |
| `TRADING_MODE` | `TESTNET` | `TESTNET`, `LIVE`, or `PAPER` |
| `CONFIRM_LIVE_TRADING` | `false` | Must be `true` to enable LIVE mode |
| `LOG_LEVEL` | `INFO` | Python logging level |
| `DB_PATH` | `data/trading.db` | SQLite database path |
| `MODEL_PATH` | `ai/model.pkl` | Trained model pickle path |
| `API_HOST` | `0.0.0.0` | FastAPI bind host |
| `API_PORT` | `8000` | FastAPI bind port |
| `PAPER_BALANCE` | `1000.0` | Starting balance for paper trading |

---

## Architecture

```
main.py (CLI only)          api/run.py (server)
     |                           |
     |                      FastAPI (api/server.py)
     |                           |
     +---------- core/state.py (shared singleton) ----------+
                      |              |              |
              broker layer      strategy      risk manager
           (Binance Futures)   (hybrid)      (limits/caps)
                      |              |              |
                 data engine    AI model       execution
              (OHLCV + SQLite)  (sklearn)    (live/paper)
```

---

## Trading Modes

| Mode | Description |
|---|---|
| `TESTNET` | Uses Binance Futures Testnet — real API, fake money |
| `PAPER` | Simulated fills using live market prices — no API orders |
| `LIVE` | Real money trading — requires `CONFIRM_LIVE_TRADING=true` |
