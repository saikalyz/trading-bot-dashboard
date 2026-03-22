import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceLine } from 'recharts'
import { Trade } from '../hooks/useWebSocket'

interface Props {
  tradeHistory: Trade[]
  initialBalance?: number
}

export default function PnLChart({ tradeHistory, initialBalance = 1000 }: Props) {
  const closed = tradeHistory.filter((t) => t.status === 'CLOSED' && t.pnl !== null)

  const data = closed.reduce<{ time: string; balance: number; pnl: number }[]>(
    (acc, trade, i) => {
      const prev = acc.length > 0 ? acc[acc.length - 1].balance : initialBalance
      const balance = prev + (trade.pnl ?? 0)
      const label = trade.closed_at
        ? new Date(trade.closed_at).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' })
        : `#${i + 1}`
      acc.push({ time: label, balance: parseFloat(balance.toFixed(4)), pnl: trade.pnl ?? 0 })
      return acc
    },
    []
  )

  if (data.length === 0) {
    return (
      <div className="card flex items-center justify-center h-48 text-gray-500 text-sm">
        No closed trades yet — P&L chart will appear here
      </div>
    )
  }

  const minB = Math.min(...data.map((d) => d.balance))
  const maxB = Math.max(...data.map((d) => d.balance))
  const finalBalance = data[data.length - 1].balance
  const pnlColor = finalBalance >= initialBalance ? '#22c55e' : '#ef4444'

  return (
    <div className="card">
      <div className="flex justify-between items-center mb-4">
        <span className="text-xs text-gray-400 uppercase tracking-wider">Cumulative P&L</span>
        <span className={`font-bold text-sm ${finalBalance >= initialBalance ? 'text-green-400' : 'text-red-400'}`}>
          {finalBalance >= initialBalance ? '+' : ''}${(finalBalance - initialBalance).toFixed(4)}
        </span>
      </div>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={data} margin={{ top: 5, right: 10, bottom: 5, left: 10 }}>
          <XAxis dataKey="time" tick={{ fill: '#8892a0', fontSize: 11 }} tickLine={false} />
          <YAxis
            domain={[minB * 0.999, maxB * 1.001]}
            tick={{ fill: '#8892a0', fontSize: 11 }}
            tickLine={false}
            tickFormatter={(v) => `$${v.toFixed(0)}`}
          />
          <Tooltip
            contentStyle={{ background: '#1a1d27', border: '1px solid #2a2d3a', borderRadius: 8 }}
            labelStyle={{ color: '#8892a0' }}
            formatter={(v: number) => [`$${v.toFixed(4)}`, 'Balance']}
          />
          <ReferenceLine y={initialBalance} stroke="#4b5563" strokeDasharray="4 4" />
          <Line
            type="monotone"
            dataKey="balance"
            stroke={pnlColor}
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 4 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
