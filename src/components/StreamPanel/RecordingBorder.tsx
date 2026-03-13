/**
 * RecordingBorder — rendered inside a transparent Tauri overlay window
 * positioned exactly over the captured region.
 *
 * This component is a full-window div with a dashed border to visually
 * indicate the active capture region. It is non-interactive (click-through
 * is configured via `ignore_cursor_events: true` in the Tauri window config,
 * set by CaptureControls when spawning the window).
 */
export default function RecordingBorder() {
  return (
    <div
      className="fixed inset-0 pointer-events-none"
      style={{ background: 'transparent' }}
    >
      <div className="w-full h-full border-2 border-dashed border-cyan-400/60" />
    </div>
  )
}
