import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import RegionSelector from './components/RegionOverlay/RegionSelector'
import RecordingBorder from './components/StreamPanel/RecordingBorder'
import MultiStreamContainer from './components/MultiStreamContainer'
import SessionHistoryPage from './pages/SessionHistoryPage'
import SessionDetailPage from './pages/SessionDetailPage'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
})

function NavHeader({ showBack }: { showBack?: boolean }) {
  return (
    <header className="border-b border-gray-800 px-6 py-4 flex items-center gap-4">
      {showBack ? (
        <button
          onClick={() => { window.location.href = '/history' }}
          className="text-sm text-blue-400 hover:text-blue-300"
        >
          &larr; Back
        </button>
      ) : null}
      <h1 className="text-xl font-semibold tracking-tight">
        LiveStream Recorder
      </h1>
      {!showBack ? (
        <a
          href="/history"
          className="ml-auto text-sm text-blue-400 hover:text-blue-300"
        >
          History
        </a>
      ) : null}
    </header>
  )
}

function extractSessionId(pathname: string): string | null {
  const prefix = '/history/'
  if (pathname.startsWith(prefix) && pathname.length > prefix.length) {
    return decodeURIComponent(pathname.slice(prefix.length))
  }
  return null
}

function AppContent() {
  const pathname =
    typeof window !== 'undefined' ? window.location.pathname : ''

  if (pathname === '/region-selector') {
    return <RegionSelector />
  }

  if (pathname === '/recording-border') {
    return <RecordingBorder />
  }

  const sessionId = extractSessionId(pathname)
  if (sessionId) {
    return (
      <main className="min-h-screen bg-gray-950 text-gray-100">
        <NavHeader showBack />
        <div className="p-6">
          <SessionDetailPage sessionId={sessionId} />
        </div>
      </main>
    )
  }

  if (pathname === '/history') {
    return (
      <main className="min-h-screen bg-gray-950 text-gray-100">
        <NavHeader showBack />
        <div className="p-6">
          <SessionHistoryPage />
        </div>
      </main>
    )
  }

  return (
    <main className="min-h-screen bg-gray-950 text-gray-100">
      <NavHeader />
      <div className="p-6">
        <MultiStreamContainer />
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
