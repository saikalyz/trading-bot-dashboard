interface Props {
  balance: number | null
  equity: number | null
  currentPrice: number | null
  symbol: string
}

export default function BalanceCard({ balance, equity, currentPrice, symbol }: Props) {
  const fmt = (v: number | null) =>
    v !== null ? `$${v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : '—'

  return (
    <div className="card">
      <div className="text-xs text-gray-400 uppercase tracking-wider mb-3">Account</div>
      <div className="space-y-3">
        <div className="flex justify-between items-center">
          <span className="text-gray-400 text-sm">Balance</span>
          <span className="text-white font-bold text-lg">{fmt(balance)}</span>
        </div>
        <div className="flex justify-between items-center">
          <span className="text-gray-400 text-sm">Equity</span>
          <span className="text-gray-200">{fmt(equity ?? balance)}</span>
        </div>
        <div className="border-t border-gray-700 pt-3 flex justify-between items-center">
          <span className="text-gray-400 text-sm">{symbol}</span>
          <span className="text-blue-400 font-mono font-bold">
            {currentPrice !== null
              ? `$${currentPrice.toLocaleString('en-US', { minimumFractionDigits: 2 })}`
              : '—'}
          </span>
        </div>
      </div>
    </div>
  )
}
