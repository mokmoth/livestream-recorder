import { useQuery } from '@tanstack/react-query'
import { fetchSessionStatus } from '../lib/api'
import type { SessionStatusResponse } from '../stores/sessionStore'

interface UseSessionStatusResult {
  data: SessionStatusResponse | null | undefined
  isLoading: boolean
  error: Error | null
}

export function useSessionStatus(
  sessionId: string | null
): UseSessionStatusResult {
  const query = useQuery({
    queryKey: ['session-status', sessionId],
    queryFn: () => {
      if (!sessionId) throw new Error('No session ID')
      return fetchSessionStatus(sessionId)
    },
    enabled: !!sessionId,
    refetchInterval: 2000,
    staleTime: 1000,
  })

  return {
    data: query.data ?? null,
    isLoading: query.isLoading,
    error: query.error,
  }
}
