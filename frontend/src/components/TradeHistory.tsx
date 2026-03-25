import { useState, useEffect } from 'react'
import axios from 'axios'
import { Trade } from '../hooks/useWebSocket'

const API = import.meta.env.VITE_API_URL || ''  // empty = same origin

interface Props {
  latestTrade: Trade | null
}

export default function TradeHistory({ latestTrade }: Props) {
  const [trades, setTrades] = useState<Trade[]>([])
  const [loading, setLoading] = useState(false)
  const [page, setPage] = useState(0)
  const PAGE_SIZE = 10

  const fetchTrades = async () => {
    setLoading(true)
    try {
      const res = await axios.get(`${API}/trades`, { params: { limit: PAGE_SIZE, offset: page * PAGE_SIZE } })
      setTrades(res.data.trades || [])
    } catch {
      // ignore
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { fetchTrades() }, [page])
  useEffect(() => { if (latestTrade) fetchTrades() }, [latestTrade])

  const pnlColor = (pnl: number | null) =>
    pnl === null ? 'text-gray-400' : pnl >= 0 ? 'text-green-400' : 'text-red-400'

  return (
    <div className="card">
      <div className="text-xs text-gray-400 uppercase tracking-wider mb-3">Trade History</div>
      {loading ? (
        <div className="text-gray-500 text-sm text-center py-4">Loading…</div>
      ) : trades.length === 0 ? (
        <div className="text-gray-500 text-sm text-center py-4">No trades yet</div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-gray-500 text-xs border-b border-gray-700">
                <th className="text-left pb-2">Symbol</th>
                <th className="text-left pb-2">Dir</th>
                <th className="text-right pb-2">Entry</th>
                <th className="text-right pb-2">Exit</th>
                <th className="text-right pb-2">P&L</th>
                <th className="text-left pb-2">Mode</th>
                <th className="text-left pb-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800">
              {trades.map((t) => (
                <tr key={t.trade_id} className="hover:bg-gray-800/40 transition-colors">
                  <td className="py-2 text-gray-300">{t.symbol}</td>
                  <td className={`py-2 font-semibold ${t.direction === 'LONG' ? 'text-green-400' : 'text-red-400'}`}>{t.direction}</td>
                  <td className="py-2 text-right text-gray-300">${t.entry_price?.toFixed(2)}</td>
                  <td className="py-2 text-right text-gray-400">{t.exit_price ? `$${t.exit_price.toFixed(2)}` : '—'}</td>
                  <td className={`py-2 text-right font-semibold ${pnlColor(t.pnl)}`}>
                    {t.pnl !== null ? `${t.pnl >= 0 ? '+' : ''}$${Math.abs(t.pnl).toFixed(4)}` : '—'}
                  </td>
                  <td className="py-2 text-gray-500 text-xs">{t.mode}</td>
                  <td className={`py-2 text-xs ${t.status === 'CLOSED' ? 'text-gray-400' : 'text-yellow-400'}`}>{t.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="flex justify-between items-center mt-3">
            <button onClick={() => setPage(Math.max(0, page - 1))} disabled={page === 0} className="text-xs text-gray-400 hover:text-gray-200 disabled:opacity-30">← Prev</button>
            <span className="text-xs text-gray-500">Page {page + 1}</span>
            <button onClick={() => setPage(page + 1)} disabled={trades.length < PAGE_SIZE} className="text-xs text-gray-400 hover:text-gray-200 disabled:opacity-30">Next →</button>
          </div>
        </div>
      )}
    </div>
  )
}
