import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import RegionSelector from './components/RegionOverlay/RegionSelector'
import RecordingBorder from './components/StreamPanel/RecordingBorder'
import StreamPanel from './components/StreamPanel/StreamPanel'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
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

  return (
    <main className="min-h-screen bg-gray-950 text-gray-100">
      <header className="border-b border-gray-800 px-6 py-4">
        <h1 className="text-xl font-semibold tracking-tight">
          LiveStream Recorder
        </h1>
      </header>
      <div className="p-6">
        <StreamPanel />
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
