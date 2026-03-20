import type { SummaryResult } from '../../lib/api'

interface SummaryTabProps {
  summary: SummaryResult | null
  summaryStatus?: string
}

export default function SummaryTab({ summary, summaryStatus }: SummaryTabProps) {
  if (!summary) {
    const statusMessages: Record<string, string> = {
      processing: 'Summary is being generated...',
      error: 'Summary generation failed.',
      none: 'Summary not available.',
    }
    const message = statusMessages[summaryStatus ?? 'none'] ?? 'Summary not available.'
    return (
      <div className="py-12 text-center text-gray-500">
        {message}
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-semibold text-gray-100">{summary.title}</h2>

      {summary.chapters.map((chapter, i) => (
        <div key={i} className="space-y-2">
          <div className="flex items-center gap-3">
            <h3 className="text-base font-medium text-gray-200">
              {chapter.heading}
            </h3>
            <span className="rounded bg-gray-800 px-2 py-0.5 text-xs text-gray-400">
              {chapter.time_range}
            </span>
          </div>
          <p className="text-sm text-gray-300 leading-relaxed">
            {chapter.summary}
          </p>
          {chapter.audience_feedback ? (
            <p className="text-sm text-gray-500 italic">
              {chapter.audience_feedback}
            </p>
          ) : null}
        </div>
      ))}

      <div className="rounded-lg border border-gray-700 bg-gray-900/50 p-4">
        <p className="text-sm text-gray-400">
          <span className="font-medium text-gray-300">Overall tone: </span>
          {summary.overall_tone}
        </p>
      </div>
    </div>
  )
}
