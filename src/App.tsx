import RegionSelector from './components/RegionOverlay/RegionSelector'

function App() {
  // Check if this window is the region selector overlay
  const isRegionSelector =
    typeof window !== 'undefined' &&
    window.location.pathname === '/region-selector'

  if (isRegionSelector) {
    return <RegionSelector />
  }

  return (
    <main className="min-h-screen bg-gray-950 text-gray-100">
      <header className="border-b border-gray-800 px-6 py-4">
        <h1 className="text-xl font-semibold tracking-tight">
          LiveStream Recorder
        </h1>
      </header>
      <div className="p-6">
        {/* StreamPanel placeholder — implemented below in Plan 03 Task 2 */}
        <p className="text-gray-500 text-sm">
          Stream monitoring panels will appear here.
        </p>
      </div>
    </main>
  )
}

export default App
