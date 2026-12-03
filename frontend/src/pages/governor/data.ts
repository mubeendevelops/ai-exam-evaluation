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

export type UnitMarks = components['schemas']['UnitMarksOut']
export type MarksRow = UnitMarks['rows'][number]
export type MarksOutcome = MarksRow['outcome']
export type MarksSummary = UnitMarks['summary']

/** Rows per page on the review (D251). */
export const MARKS_PAGE_SIZE = 25

export interface MarksFilter {
  q: string
  outcome: MarksOutcome | ''
  page: number
}

/** A submitted unit's preview of the frozen record, or a frozen unit's record (P40, D251). */
export function useUnitMarks(unitId: string, filter: MarksFilter) {
  return useQuery({
    queryKey: ['governor', 'marks', unitId, filter],
    queryFn: async () => {
      const { data, response } = await api.GET('/api/v1/units/{unit_id}/marks', {
        params: {
          path: { unit_id: unitId },
          query: {
            q: filter.q || undefined,
            outcome: filter.outcome || undefined,
            offset: filter.page * MARKS_PAGE_SIZE,
            limit: MARKS_PAGE_SIZE,
          },
        },
      })
      if (!data) throw new Error(`marks unavailable (${response.status})`)
      return data
    },
    retry: false,
  })
}
