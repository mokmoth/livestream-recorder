import { useQuery } from '@tanstack/react-query'
import { fetchSessions, SessionSummaryInfo } from '../lib/api'

export function useSessionHistory(): {
  sessions: SessionSummaryInfo[]
  isLoading: boolean
  error: Error | null
  refetch: () => void
} {
  const { data, isLoading, error, refetch } = useQuery<SessionSummaryInfo[], Error>({
    queryKey: ['sessions'],
    queryFn: fetchSessions,
    refetchOnWindowFocus: true,
  })

  return {
    sessions: data ?? [],
    isLoading,
    error: error ?? null,
    refetch,
  }
}
