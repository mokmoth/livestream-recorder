interface SessionDetailPageProps {
  sessionId: string
}

export default function SessionDetailPage({ sessionId }: SessionDetailPageProps) {
  return (
    <div data-testid="session-detail-page">
      <h2 className="text-lg font-semibold text-gray-100">Session: {sessionId}</h2>
    </div>
  )
}
