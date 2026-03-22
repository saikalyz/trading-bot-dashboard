interface Props {
  totalTrades: number
  winningTrades: number
  losingTrades: number
  winRate: number
  totalPnl: number
  maxDrawdown: number
  peakBalance: number | null
}

export default function PerformanceCard({
  totalTrades, winningTrades, losingTrades, winRate, totalPnl, maxDrawdown, peakBalance
}: Props) {
  const pnlColor = totalPnl >= 0 ? 'text-green-400' : 'text-red-400'
  const sign = totalPnl >= 0 ? '+' : ''

  return (
    <div className="card">
      <div className="text-xs text-gray-400 uppercase tracking-wider mb-3">Performance</div>
      <div className="grid grid-cols-2 gap-y-3 gap-x-4">
        <Metric label="Total Trades" value={String(totalTrades)} />
        <Metric label="Win Rate" value={`${(winRate * 100).toFixed(1)}%`} color={winRate >= 0.5 ? 'text-green-400' : 'text-red-400'} />
        <Metric label="Wins / Losses" value={`${winningTrades} / ${losingTrades}`} />
        <Metric label="Max Drawdown" value={`${(maxDrawdown * 100).toFixed(2)}%`} color="text-yellow-400" />
        <div className="col-span-2 border-t border-gray-700 pt-3 flex justify-between items-center">
          <span className="text-gray-400 text-sm">Total P&L</span>
          <span className={`font-bold text-lg ${pnlColor}`}>
            {sign}${Math.abs(totalPnl).toFixed(4)}
          </span>
        </div>
        {peakBalance !== null && (
          <div className="col-span-2 flex justify-between">
            <span className="text-gray-400 text-sm">Peak Balance</span>
            <span className="text-gray-200">${peakBalance.toFixed(2)}</span>
          </div>
        )}
      </div>
    </div>
  )
}

function Metric({ label, value, color = 'text-gray-200' }: { label: string; value: string; color?: string }) {
  return (
    <div>
      <div className="text-xs text-gray-500">{label}</div>
      <div className={`font-semibold ${color}`}>{value}</div>
    </div>
  )
}
