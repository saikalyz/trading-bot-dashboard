interface Props {
  tradeId: string | null
  direction: string | null
  entryPrice: number | null
  quantity: number | null
  unrealisedPnl: number | null
  symbol: string
}

export default function ActiveTrade({ tradeId, direction, entryPrice, quantity, unrealisedPnl, symbol }: Props) {
  if (!tradeId) return null

  const pnlColor = (unrealisedPnl ?? 0) >= 0 ? 'text-green-400' : 'text-red-400'
  const dirColor = direction === 'LONG' ? 'text-green-400' : 'text-red-400'
  const sign = (unrealisedPnl ?? 0) >= 0 ? '+' : ''

  return (
    <div className="card border border-yellow-500/30 bg-yellow-950/10">
      <div className="flex justify-between items-center mb-3">
        <span className="text-xs text-yellow-400 uppercase tracking-wider">Active Trade</span>
        <span className={`font-bold text-sm ${dirColor}`}>{direction}</span>
      </div>
      <div className="grid grid-cols-2 gap-y-2 gap-x-4 text-sm">
        <div>
          <div className="text-xs text-gray-500">Symbol</div>
          <div className="text-gray-200 font-semibold">{symbol}</div>
        </div>
        <div>
          <div className="text-xs text-gray-500">Entry Price</div>
          <div className="text-gray-200">${entryPrice?.toLocaleString('en-US', { minimumFractionDigits: 2 }) ?? '—'}</div>
        </div>
        <div>
          <div className="text-xs text-gray-500">Quantity</div>
          <div className="text-gray-200">{quantity?.toFixed(4) ?? '—'}</div>
        </div>
        <div>
          <div className="text-xs text-gray-500">Unrealised P&L</div>
          <div className={`font-bold ${pnlColor}`}>
            {unrealisedPnl !== null ? `${sign}$${Math.abs(unrealisedPnl).toFixed(4)}` : '—'}
          </div>
        </div>
      </div>
    </div>
  )
}
