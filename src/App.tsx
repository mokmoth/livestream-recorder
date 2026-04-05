import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import RegionSelector from './components/RegionOverlay/RegionSelector'
import RecordingBorder from './components/StreamPanel/RecordingBorder'
import RecordingHistory from './components/RecordingHistory/RecordingHistory'
import StreamPanel from './components/StreamPanel/StreamPanel'
import SessionDetail from './components/SessionDetail/SessionDetail'
import { useSessionStore } from './stores/sessionStore'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 3,
      retryDelay: (attempt: number) => Math.min(1000 * 2 ** attempt, 5000),
      refetchOnWindowFocus: false,
    },
  },
})

function AppContent() {
  const pathname =
    typeof window !== 'undefined' ? window.location.pathname : ''

  if (pathname === '/region-selector') {
    return <RegionSelector />
  }

  if (pathname === '/recording-border') {
    return <RecordingBorder />
  }

  const currentView = useSessionStore((s) => s.currentView)

  if (typeof currentView === 'object' && currentView.type === 'session-detail') {
    return <SessionDetail dirName={currentView.dirName} seekTo={currentView.seekTo} />
  }

  return (
    <main className="min-h-screen bg-gray-950 text-gray-100">
      <header className="border-b border-gray-800 px-6 py-4">
        <h1 className="text-xl font-semibold tracking-tight">
          LiveStream Recorder
        </h1>
      </header>
      <div className="p-6 flex flex-col gap-6">
        <StreamPanel />
        <RecordingHistory />
      </div>
    </main>
  )
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AppContent />
    </QueryClientProvider>
  )
}
