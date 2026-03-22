import { useWebSocket } from './hooks/useWebSocket'
import BotControls from './components/BotControls'
import BalanceCard from './components/BalanceCard'
import PerformanceCard from './components/PerformanceCard'
import PnLChart from './components/PnLChart'
import ActiveTrade from './components/ActiveTrade'
import TradeHistory from './components/TradeHistory'
import RiskStatus from './components/RiskStatus'
import SignalPanel from './components/SignalPanel'
import LogViewer from './components/LogViewer'

export default function App() {
  const { botState, connected } = useWebSocket()

  const lastTrade = botState.trade_history.length > 0
    ? botState.trade_history[botState.trade_history.length - 1]
    : null

  return (
    <div className="min-h-screen bg-gray-950 text-gray-100">
      {/* Top bar */}
      <header className="border-b border-gray-800 px-6 py-3 flex items-center justify-between sticky top-0 bg-gray-950 z-10">
        <div className="flex items-center gap-3">
          <span className="text-xl font-bold text-blue-400">⚡ Binance Bot</span>
          <span className="text-xs text-gray-500 hidden sm:block">AI-Assisted Futures Trading</span>
        </div>
        <div className="flex items-center gap-3">
          {/* WS connection indicator */}
          <div className="flex items-center gap-1.5">
            <div className={`w-2 h-2 rounded-full ${connected ? 'bg-green-400 animate-pulse' : 'bg-red-500'}`} />
            <span className="text-xs text-gray-500">{connected ? 'Live' : 'Disconnected'}</span>
          </div>
        </div>
      </header>

      <main className="px-4 sm:px-6 py-5 max-w-7xl mx-auto space-y-5">

        {/* Bot Controls — full width */}
        <BotControls
          botStatus={botState.bot_status}
          tradingMode={botState.trading_mode}
          onAction={() => {}}
        />

        {/* Active trade banner (only when open) */}
        {botState.trade_id && (
          <ActiveTrade
            tradeId={botState.trade_id}
            direction={botState.direction}
            entryPrice={botState.entry_price}
            quantity={botState.quantity}
            unrealisedPnl={botState.unrealised_pnl}
            symbol={botState.current_symbol}
          />
        )}

        {/* Cards row */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <BalanceCard
            balance={botState.balance}
            equity={botState.equity}
            currentPrice={botState.current_price}
            symbol={botState.current_symbol}
          />
          <PerformanceCard
            totalTrades={botState.total_trades}
            winningTrades={botState.winning_trades}
            losingTrades={botState.losing_trades}
            winRate={botState.win_rate}
            totalPnl={botState.total_pnl}
            maxDrawdown={botState.max_drawdown}
            peakBalance={botState.peak_balance}
          />
          <SignalPanel
            lastSignal={botState.last_signal}
            lastAiProbability={botState.last_ai_probability}
            lastSignalTime={botState.last_signal_time}
          />
          <RiskStatus
            consecutiveLosses={botState.consecutive_losses}
            dailyLoss={botState.daily_loss}
            dailyLossCapHit={botState.daily_loss_cap_hit}
            cooldownUntil={botState.cooldown_until}
            tradingAllowed={botState.trading_allowed}
            balance={botState.balance}
          />
        </div>

        {/* P&L Chart — full width */}
        <PnLChart tradeHistory={botState.trade_history} initialBalance={1000} />

        {/* Trade history + logs — two columns */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <TradeHistory latestTrade={lastTrade} />
          <LogViewer logs={botState.recent_logs} />
        </div>

        {/* Footer */}
        <footer className="text-center text-xs text-gray-700 pb-4">
          Binance Futures Bot · TESTNET safe by default · Use at your own risk
        </footer>
      </main>
    </div>
  )
}
