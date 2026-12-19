import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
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

export type GroupsOut = components['schemas']['GroupsOut']
export type Group = GroupsOut['groups'][number]
export type GroupBy = GroupsOut['by']
export type AnalyticsOptions = components['schemas']['AnalyticsOptionsOut']
export type QuestionAnalysis = components['schemas']['QuestionAnalysisOut']
export type Agreement = components['schemas']['AgreementListOut']
export type Workload = components['schemas']['WorkloadOut']
export type WorkloadRow = Workload['smes'][number]

/** The analytics filters (D265), kept in the URL. Empty strings mean "any". */
export interface AnalyticsFilter {
  year: string
  subject_id: string
  exam_code: string
}

function filterQuery(f: AnalyticsFilter) {
  return {
    year: f.year || undefined,
    subject_id: f.subject_id || undefined,
    exam_code: f.exam_code || undefined,
  }
}

async function must<T>(call: Promise<{ data?: T; response: Response }>, what: string): Promise<T> {
  const { data, response } = await call
  if (!data) throw new Error(`${what} unavailable (${response.status})`)
  return data
}

export function useAnalyticsOptions() {
  return useQuery({
    queryKey: ['governor', 'analytics', 'options'],
    queryFn: () => must(api.GET('/api/v1/analytics/options'), 'options'),
  })
}

export function useGroups(by: GroupBy, filter: AnalyticsFilter) {
  return useQuery({
    queryKey: ['governor', 'analytics', 'groups', by, filter],
    queryFn: () =>
      must(
        api.GET('/api/v1/analytics/groups', { params: { query: { by, ...filterQuery(filter) } } }),
        'groups',
      ),
  })
}

/** ``trend`` is ``subject:<id>`` or ``exam:<code>``; empty: nothing asked. */
export function useTrend(trend: string) {
  const [kind, value] = [trend.slice(0, trend.indexOf(':')), trend.slice(trend.indexOf(':') + 1)]
  return useQuery({
    queryKey: ['governor', 'analytics', 'trend', trend],
    enabled: (kind === 'subject' || kind === 'exam') && value !== '',
    queryFn: () =>
      must(
        api.GET('/api/v1/analytics/trend', {
          params: {
            query: kind === 'subject' ? { subject_id: value } : { exam_code: value },
          },
        }),
        'trend',
      ),
  })
}

export function useQuestionAnalysis(paperId: string, version: number | null) {
  return useQuery({
    queryKey: ['governor', 'analytics', 'questions', paperId, version],
    enabled: paperId !== '',
    retry: false,
    queryFn: () =>
      must(
        api.GET('/api/v1/analytics/papers/{blueprint_id}/questions', {
          params: {
            path: { blueprint_id: paperId },
            query: { version: version ?? undefined },
          },
        }),
        'question analysis',
      ),
  })
}

export function useAgreement(filter: AnalyticsFilter) {
  return useQuery({
    queryKey: ['governor', 'analytics', 'agreement', filter],
    queryFn: () =>
      must(
        api.GET('/api/v1/analytics/agreement', { params: { query: filterQuery(filter) } }),
        'agreement',
      ),
  })
}

export function usePassPercent() {
  return useQuery({
    queryKey: ['governor', 'pass-percent'],
    queryFn: () => must(api.GET('/api/v1/college/pass-percent'), 'pass percentage'),
  })
}

export function useWorkload() {
  return useQuery({
    queryKey: ['governor', 'workload'],
    queryFn: () => must(api.GET('/api/v1/governor/workload'), 'workload'),
  })
}

/** A one-decimal percentage, or a dash when there is none. */
export function percentText(value: number | null | undefined): string {
  return value === null || value === undefined ? '—' : `${value.toFixed(1)} %`
}

export type AuditEvent = components['schemas']['AuditEventOut']
export type AuditOptions = components['schemas']['AuditOptionsOut']
export type AuditGroup = AuditOptions['groups'][number]['key']

/** The audit log filters (D254), kept in the URL. Empty strings mean "any"; dates are UTC. */
export interface AuditFilter {
  group: AuditGroup | ''
  actor: string
  unit_code: string
  from: string
  to: string
}

export function useAuditOptions() {
  return useQuery({
    queryKey: ['governor', 'audit', 'options'],
    queryFn: () => must(api.GET('/api/v1/audit-events/options'), 'audit options'),
  })
}

/** The log, newest first, 50 a page; ``fetchNextPage`` continues after the last row (keyset). */
export function useAuditEvents(filter: AuditFilter) {
  return useInfiniteQuery({
    queryKey: ['governor', 'audit', 'events', filter],
    initialPageParam: '',
    queryFn: ({ pageParam }) =>
      must(
        api.GET('/api/v1/audit-events', {
          params: {
            query: {
              group: filter.group || undefined,
              actor: filter.actor || undefined,
              unit_code: filter.unit_code || undefined,
              from: filter.from || undefined,
              to: filter.to || undefined,
              before: pageParam || undefined,
            },
          },
        }),
        'audit log',
      ),
    getNextPageParam: (last) => last.next ?? undefined,
    retry: false,
  })
}
