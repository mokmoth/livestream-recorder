import { useSessionStore } from '../../stores/sessionStore'
import type { SearchResultGroup } from '../../lib/api'

function formatTime(seconds: number): string {
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`
}

const SOURCE_LABELS: Record<string, string> = {
  transcript: '语音', ocr: '画面', analysis: '分析',
}

function HighlightSnippet({ text, query }: { text: string; query: string }) {
  const lowerText = text.toLowerCase()
  const lowerQuery = query.toLowerCase()
  const idx = lowerText.indexOf(lowerQuery)
  if (idx === -1) return <span className="text-gray-400">{text.slice(0, 100)}</span>
  const start = Math.max(0, idx - 30)
  const end = Math.min(text.length, idx + query.length + 50)
  const before = (start > 0 ? '...' : '') + text.slice(start, idx)
  const match = text.slice(idx, idx + query.length)
  const after = text.slice(idx + query.length, end) + (end < text.length ? '...' : '')
  return <span className="text-gray-400">{before}<mark className="bg-yellow-500/40 text-yellow-100 rounded px-0.5">{match}</mark>{after}</span>
}

export default function SearchResults({ results, query }: { results: SearchResultGroup[]; query: string }) {
  const navigateTo = useSessionStore((s) => s.navigateTo)
  if (results.length === 0) return <p className="text-sm text-gray-500 py-2">未找到匹配结果</p>
  return (
    <div className="flex flex-col gap-3">
      {results.map((group) => (
        <div key={group.dir_name} className="rounded-lg bg-gray-800/30 p-3">
          <p className="text-sm text-gray-300 font-medium mb-1">
            {group.dir_name}
            <span className="ml-2 text-xs text-gray-500">{group.matches.length} 处匹配</span>
          </p>
          <div className="flex flex-col gap-1">
            {group.matches.slice(0, 10).map((match, i) => (
              <button key={i} onClick={() => navigateTo({ type: 'session-detail', dirName: group.dir_name, seekTo: match.timestamp })}
                className="flex items-start gap-2 text-left px-2 py-1 rounded hover:bg-gray-700/50 transition-colors">
                <span className="text-xs text-gray-500 font-mono shrink-0 mt-0.5">{formatTime(match.timestamp)}</span>
                <span className="text-xs text-purple-400 shrink-0 mt-0.5">[{SOURCE_LABELS[match.source] || match.source}]</span>
                <span className="text-xs"><HighlightSnippet text={match.text} query={query} /></span>
              </button>
            ))}
            {group.matches.length > 10 && <p className="text-xs text-gray-500 px-2">...还有 {group.matches.length - 10} 处匹配</p>}
          </div>
        </div>
      ))}
    </div>
  )
}
