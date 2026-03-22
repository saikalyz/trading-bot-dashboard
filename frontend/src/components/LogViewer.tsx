import { useRef, useEffect } from 'react'
import { LogEntry } from '../hooks/useWebSocket'

interface Props {
  logs: LogEntry[]
}

const levelColor: Record<string, string> = {
  INFO:     'text-blue-400',
  WARNING:  'text-yellow-400',
  ERROR:    'text-red-400',
  CRITICAL: 'text-red-500 font-bold',
  DEBUG:    'text-gray-500',
}

const levelBg: Record<string, string> = {
  WARNING:  'bg-yellow-900/10',
  ERROR:    'bg-red-900/10',
  CRITICAL: 'bg-red-900/20',
}

export default function LogViewer({ logs }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [logs.length])

  return (
    <div className="card flex flex-col">
      <div className="text-xs text-gray-400 uppercase tracking-wider mb-3">System Logs</div>
      <div className="overflow-y-auto h-64 space-y-0.5 font-mono text-xs pr-1">
        {logs.length === 0 ? (
          <div className="text-gray-600 text-center py-8">No logs yet</div>
        ) : (
          logs.map((log, i) => (
            <div key={i} className={`flex gap-2 px-1 py-0.5 rounded ${levelBg[log.level] || ''}`}>
              <span className="text-gray-600 shrink-0">
                {new Date(log.timestamp).toLocaleTimeString('en-US', {
                  hour: '2-digit', minute: '2-digit', second: '2-digit'
                })}
              </span>
              <span className={`shrink-0 w-16 ${levelColor[log.level] || 'text-gray-300'}`}>{log.level}</span>
              <span className="text-gray-500 shrink-0 max-w-[120px] truncate">{log.module.split('.').pop()}</span>
              <span className="text-gray-300 break-all">{log.message}</span>
            </div>
          ))
        )}
        <div ref={bottomRef} />
      </div>
    </div>
  )
}
