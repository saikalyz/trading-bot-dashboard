interface Props {
  consecutiveLosses: number
  dailyLoss: number
  dailyLossCapHit: boolean
  cooldownUntil: string | null
  tradingAllowed: boolean
  balance: number | null
}

const MAX_CONSEC = 3
const DAILY_CAP_PCT = 5

export default function RiskStatus({
  consecutiveLosses, dailyLoss, dailyLossCapHit, cooldownUntil, tradingAllowed, balance
}: Props) {
  const dailyCapUsed = balance && balance > 0 ? Math.min((dailyLoss / balance) * 100, 100) : 0
  const consecutiveBar = Math.min((consecutiveLosses / MAX_CONSEC) * 100, 100)

  const cooldownRemaining = (() => {
    if (!cooldownUntil) return null
    const diff = new Date(cooldownUntil).getTime() - Date.now()
    if (diff <= 0) return null
    return Math.ceil(diff / 60000)
  })()

  return (
    <div className="card">
      <div className="flex justify-between items-center mb-3">
        <span className="text-xs text-gray-400 uppercase tracking-wider">Risk Status</span>
        <span className={`text-xs font-bold px-2 py-0.5 rounded-full ${tradingAllowed ? 'bg-green-900 text-green-400' : 'bg-red-900 text-red-400'}`}>
          {tradingAllowed ? 'TRADING OK' : 'BLOCKED'}
        </span>
      </div>

      <div className="space-y-3">
        {/* Consecutive losses */}
        <div>
          <div className="flex justify-between text-xs mb-1">
            <span className="text-gray-400">Consecutive Losses</span>
            <span className={consecutiveLosses >= MAX_CONSEC ? 'text-red-400 font-bold' : 'text-gray-300'}>
              {consecutiveLosses} / {MAX_CONSEC}
            </span>
          </div>
          <div className="h-1.5 bg-gray-700 rounded-full overflow-hidden">
            <div
              className={`h-full rounded-full transition-all ${consecutiveLosses >= MAX_CONSEC ? 'bg-red-500' : consecutiveLosses > 0 ? 'bg-yellow-500' : 'bg-green-500'}`}
              style={{ width: `${consecutiveBar}%` }}
            />
          </div>
        </div>

        {/* Daily loss */}
        <div>
          <div className="flex justify-between text-xs mb-1">
            <span className="text-gray-400">Daily Loss</span>
            <span className={dailyLossCapHit ? 'text-red-400 font-bold' : 'text-gray-300'}>
              ${dailyLoss.toFixed(2)} ({dailyCapUsed.toFixed(1)}% / {DAILY_CAP_PCT}%)
            </span>
          </div>
          <div className="h-1.5 bg-gray-700 rounded-full overflow-hidden">
            <div
              className={`h-full rounded-full transition-all ${dailyCapUsed >= 100 ? 'bg-red-500' : dailyCapUsed > 50 ? 'bg-yellow-500' : 'bg-blue-500'}`}
              style={{ width: `${Math.min(dailyCapUsed / DAILY_CAP_PCT * 100, 100)}%` }}
            />
          </div>
        </div>

        {/* Cooldown */}
        {cooldownRemaining !== null && (
          <div className="flex items-center gap-2 text-yellow-400 text-xs">
            <span>⏳</span>
            <span>Cooldown: {cooldownRemaining}m remaining</span>
          </div>
        )}
        {dailyLossCapHit && (
          <div className="text-red-400 text-xs">⛔ Daily loss cap reached — trading suspended until midnight UTC</div>
        )}
      </div>
    </div>
  )
}
