import { useQuery } from '@tanstack/react-query'
import { fetchReport, ReportResponse } from '../lib/api'

export function useSessionReport(dirName: string | null): {
  report: ReportResponse | undefined
  isLoading: boolean
  error: Error | null
} {
  const { data, isLoading, error } = useQuery<ReportResponse, Error>({
    queryKey: ['session-report', dirName],
    queryFn: () => fetchReport(dirName!),
    enabled: dirName !== null && dirName !== '',
  })

  return {
    report: data,
    isLoading,
    error: error ?? null,
  }
}
