import { useQuery } from '@tanstack/react-query'
import { fetchAiStats } from '../lib/api'
import { AiStatsResponse } from '../stores/sessionStore'

/**
 * TanStack Query hook for polling AI processing stats.
 *
 * Polls the /session/{id}/ai-stats endpoint every 2 seconds when a session
 * is active. Stops polling when sessionId is null.
 */
export function useAiStats(sessionId: string | null): {
  data: AiStatsResponse | undefined
  isLoading: boolean
  error: Error | null
} {
  const { data, isLoading, error } = useQuery<AiStatsResponse, Error>({
    queryKey: ['ai-stats', sessionId],
    queryFn: () => fetchAiStats(sessionId!),
    enabled: sessionId !== null,
    refetchInterval: 2000,
    retry: false,
  })

  return { data, isLoading, error: error ?? null }
}
