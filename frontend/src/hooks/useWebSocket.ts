import { useState, useEffect, useRef, useCallback } from 'react'

// Auto-detect: use same host as page, swap http→ws protocol
const _base = import.meta.env.VITE_WS_URL ||
  (typeof window !== 'undefined'
    ? `${window.location.protocol === 'https:' ? 'wss' : 'ws'}://${window.location.host}/ws/live`
    : 'ws://localhost:3000/ws/live')
const WS_URL = _base

export interface BotState {
  // bot
  bot_status: string
  trading_mode: string
  started_at: string | null
  last_heartbeat: string | null
  // market
  current_symbol: string
  current_price: number | null
  // account
  balance: number | null
  equity: number | null
  // active trade
  trade_id: string | null
  direction: string | null
  entry_price: number | null
  quantity: number | null
  unrealised_pnl: number | null
  // risk
  consecutive_losses: number
  daily_loss: number
  daily_loss_cap_hit: boolean
  cooldown_until: string | null
  trading_allowed: boolean
  // performance
  total_trades: number
  winning_trades: number
  losing_trades: number
  total_pnl: number
  win_rate: number
  peak_balance: number | null
  max_drawdown: number
  // signals
  last_signal: string | null
  last_ai_probability: number | null
  last_signal_time: string | null
  // errors
  last_error: string | null
  error_count_session: number
  // collections
  recent_logs: LogEntry[]
  trade_history: Trade[]
}

export interface LogEntry {
  timestamp: string
  level: string
  module: string
  message: string
}

export interface Trade {
  trade_id: string
  symbol: string
  direction: string
  entry_price: number
  exit_price: number | null
  quantity: number
  pnl: number | null
  status: string
  opened_at: string
  closed_at: string | null
  mode: string
}

const DEFAULT_STATE: BotState = {
  bot_status: 'STOPPED',
  trading_mode: 'TESTNET',
  started_at: null,
  last_heartbeat: null,
  current_symbol: 'BTCUSDT',
  current_price: null,
  balance: null,
  equity: null,
  trade_id: null,
  direction: null,
  entry_price: null,
  quantity: null,
  unrealised_pnl: null,
  consecutive_losses: 0,
  daily_loss: 0,
  daily_loss_cap_hit: false,
  cooldown_until: null,
  trading_allowed: true,
  total_trades: 0,
  winning_trades: 0,
  losing_trades: 0,
  total_pnl: 0,
  win_rate: 0,
  peak_balance: null,
  max_drawdown: 0,
  last_signal: null,
  last_ai_probability: null,
  last_signal_time: null,
  last_error: null,
  error_count_session: 0,
  recent_logs: [],
  trade_history: [],
}

export function useWebSocket() {
  const [botState, setBotState] = useState<BotState>(DEFAULT_STATE)
  const [connected, setConnected] = useState(false)
  const wsRef = useRef<WebSocket | null>(null)
  const reconnectTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return

    const ws = new WebSocket(WS_URL)
    wsRef.current = ws

    ws.onopen = () => {
      setConnected(true)
      if (reconnectTimer.current) {
        clearTimeout(reconnectTimer.current)
        reconnectTimer.current = null
      }
    }

    ws.onmessage = (evt) => {
      try {
        const data = JSON.parse(evt.data) as Partial<BotState>
        setBotState((prev) => ({ ...prev, ...data }))
      } catch {
        // ignore malformed frames
      }
    }

    ws.onclose = () => {
      setConnected(false)
      // Reconnect after 3s
      reconnectTimer.current = setTimeout(connect, 3000)
    }

    ws.onerror = () => {
      ws.close()
    }
  }, [])

  useEffect(() => {
    connect()
    return () => {
      wsRef.current?.close()
      if (reconnectTimer.current) clearTimeout(reconnectTimer.current)
    }
  }, [connect])

  return { botState, connected }
}
