import { useQuery } from '@tanstack/react-query'
import { api } from '../../api/client'
import type { components } from '../../api/schema'

export type GovernorSummary = components['schemas']['GovernorSummaryOut']
export type AttentionItem = GovernorSummary['attention'][number]

/** The Governor's dashboard (P39, D261): figures from frozen records and the attention list. */
export function useGovernorSummary() {
  return useQuery({
    queryKey: ['governor', 'summary'],
    queryFn: async () => {
      const { data } = await api.GET('/api/v1/governor/summary')
      if (!data) throw new Error('summary unavailable')
      return data
    },
  })
}
