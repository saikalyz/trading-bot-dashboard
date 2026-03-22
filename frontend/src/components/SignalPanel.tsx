interface Props {
  lastSignal: string | null
  lastAiProbability: number | null
  lastSignalTime: string | null
}

export default function SignalPanel({ lastSignal, lastAiProbability, lastSignalTime }: Props) {
  const signalColor: Record<string, string> = {
    BUY:  'text-green-400 bg-green-900/30',
    SELL: 'text-red-400 bg-red-900/30',
    NONE: 'text-gray-400 bg-gray-800',
  }
  const signalClass = signalColor[lastSignal ?? 'NONE'] || signalColor['NONE']

  const probaColor = () => {
    if (lastAiProbability === null) return 'text-gray-400'
    if (lastAiProbability >= 0.6) return 'text-green-400'
    if (lastAiProbability <= 0.4) return 'text-red-400'
    return 'text-yellow-400'
  }

  const timeStr = lastSignalTime
    ? new Date(lastSignalTime).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
    : '—'

  return (
    <div className="card">
      <div className="text-xs text-gray-400 uppercase tracking-wider mb-3">Signal</div>
      <div className="space-y-3">
        <div className="flex justify-between items-center">
          <span className="text-gray-400 text-sm">Last Signal</span>
          <span className={`font-bold text-lg px-3 py-1 rounded ${signalClass}`}>
            {lastSignal ?? 'NONE'}
          </span>
        </div>
        <div className="flex justify-between items-center">
          <span className="text-gray-400 text-sm">AI Probability</span>
          <div className="flex items-center gap-2">
            <div className="w-24 h-2 bg-gray-700 rounded-full overflow-hidden">
              <div
                className={`h-full rounded-full transition-all ${
                  (lastAiProbability ?? 0) >= 0.6 ? 'bg-green-500' :
                  (lastAiProbability ?? 0) <= 0.4 ? 'bg-red-500' : 'bg-yellow-500'
                }`}
                style={{ width: `${(lastAiProbability ?? 0.5) * 100}%` }}
              />
            </div>
            <span className={`font-mono font-semibold ${probaColor()}`}>
              {lastAiProbability !== null ? `${(lastAiProbability * 100).toFixed(1)}%` : '—'}
            </span>
          </div>
        </div>
        <div className="flex justify-between items-center">
          <span className="text-gray-400 text-sm">At</span>
          <span className="text-gray-300 font-mono text-xs">{timeStr}</span>
        </div>
      </div>
    </div>
  )
}
