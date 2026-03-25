import axios from 'axios'
import { useState } from 'react'

const API = import.meta.env.VITE_API_URL || ''  // empty = same origin

interface Props {
  botStatus: string
  tradingMode: string
  onAction: () => void
}

const MODES = ['TESTNET', 'PAPER', 'LIVE']

export default function BotControls({ botStatus, tradingMode, onAction }: Props) {
  const [symbol, setSymbol] = useState('BTCUSDT')
  const [interval, setInterval] = useState('1h')
  const [loading, setLoading] = useState(false)
  const [confirmLive, setConfirmLive] = useState(false)
  const [showLiveModal, setShowLiveModal] = useState(false)

  const isRunning = botStatus === 'RUNNING'

  const handleStart = async () => {
    setLoading(true)
    try {
      await axios.post(`${API}/bot/start`, { symbol, interval })
      onAction()
    } catch (e: any) {
      alert(e.response?.data?.detail || 'Failed to start bot')
    } finally {
      setLoading(false)
    }
  }

  const handleStop = async () => {
    setLoading(true)
    try {
      await axios.post(`${API}/bot/stop`)
      onAction()
    } catch (e: any) {
      alert(e.response?.data?.detail || 'Failed to stop bot')
    } finally {
      setLoading(false)
    }
  }

  const handleModeChange = async (newMode: string) => {
    if (newMode === 'LIVE') {
      setShowLiveModal(true)
      return
    }
    try {
      await axios.post(`${API}/bot/mode`, { mode: newMode })
      onAction()
    } catch (e: any) {
      alert(e.response?.data?.detail || 'Failed to set mode')
    }
  }

  const confirmLiveMode = async () => {
    try {
      await axios.post(`${API}/bot/mode`, { mode: 'LIVE' })
      onAction()
    } catch (e: any) {
      alert(e.response?.data?.detail || 'LIVE mode requires CONFIRM_LIVE_TRADING=true in .env')
    } finally {
      setShowLiveModal(false)
      setConfirmLive(false)
    }
  }

  const statusColor: Record<string, string> = {
    RUNNING: 'text-green-400',
    STOPPED: 'text-gray-400',
    ERROR:   'text-red-400',
    PAUSED:  'text-yellow-400',
  }

  const badgeClass: Record<string, string> = {
    RUNNING: 'badge-running',
    STOPPED: 'badge-stopped',
    ERROR:   'badge-error',
    PAUSED:  'badge-paused',
  }

  return (
    <div className="card flex flex-wrap items-center gap-4">
      {/* Status badge */}
      <div className="flex items-center gap-2">
        <span className={`px-3 py-1 rounded-full text-xs font-bold ${badgeClass[botStatus] || 'badge-stopped'}`}>
          {botStatus}
        </span>
        <span className="text-xs text-gray-400">{tradingMode}</span>
      </div>

      {/* Mode selector */}
      <div className="flex gap-1">
        {MODES.map((m) => (
          <button
            key={m}
            onClick={() => handleModeChange(m)}
            disabled={isRunning}
            className={`px-3 py-1 rounded text-xs font-semibold transition-colors ${
              tradingMode === m
                ? m === 'LIVE'
                  ? 'bg-red-600 text-white'
                  : 'bg-blue-600 text-white'
                : 'bg-gray-700 text-gray-300 hover:bg-gray-600 disabled:opacity-40'
            }`}
          >
            {m}
          </button>
        ))}
      </div>

      {/* Symbol / Interval */}
      <input
        className="bg-gray-800 text-gray-200 rounded px-2 py-1 text-sm w-28 border border-gray-600"
        value={symbol}
        onChange={(e) => setSymbol(e.target.value.toUpperCase())}
        placeholder="Symbol"
        disabled={isRunning}
      />
      <select
        className="bg-gray-800 text-gray-200 rounded px-2 py-1 text-sm border border-gray-600"
        value={interval}
        onChange={(e) => setInterval(e.target.value)}
        disabled={isRunning}
      >
        {['1m','5m','15m','30m','1h','2h','4h','1d'].map((i) => (
          <option key={i} value={i}>{i}</option>
        ))}
      </select>

      {/* Start / Stop */}
      {!isRunning ? (
        <button
          onClick={handleStart}
          disabled={loading}
          className="bg-green-600 hover:bg-green-500 text-white font-bold px-5 py-2 rounded transition-colors disabled:opacity-50"
        >
          {loading ? '…' : '▶ Start'}
        </button>
      ) : (
        <button
          onClick={handleStop}
          disabled={loading}
          className="bg-red-600 hover:bg-red-500 text-white font-bold px-5 py-2 rounded transition-colors disabled:opacity-50"
        >
          {loading ? '…' : '■ Stop'}
        </button>
      )}

      {/* LIVE confirmation modal */}
      {showLiveModal && (
        <div className="fixed inset-0 bg-black bg-opacity-70 flex items-center justify-center z-50">
          <div className="bg-gray-900 border border-red-500 rounded-xl p-8 max-w-md w-full shadow-2xl">
            <h2 className="text-red-400 text-xl font-bold mb-3">⚠️ LIVE Trading Warning</h2>
            <p className="text-gray-300 text-sm mb-4">
              You are about to switch to <strong className="text-red-400">LIVE mode</strong> which will use real funds on Binance Futures.
              This requires <code className="bg-gray-800 px-1 rounded">CONFIRM_LIVE_TRADING=true</code> in your <code>.env</code>.
            </p>
            <label className="flex items-center gap-2 text-sm text-gray-300 mb-6 cursor-pointer">
              <input type="checkbox" checked={confirmLive} onChange={(e) => setConfirmLive(e.target.checked)} />
              I understand I am trading with real money
            </label>
            <div className="flex gap-3 justify-end">
              <button onClick={() => setShowLiveModal(false)} className="px-4 py-2 rounded bg-gray-700 text-gray-200 hover:bg-gray-600 text-sm">Cancel</button>
              <button onClick={confirmLiveMode} disabled={!confirmLive} className="px-4 py-2 rounded bg-red-600 text-white font-bold hover:bg-red-500 disabled:opacity-40 text-sm">
                Confirm LIVE
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
