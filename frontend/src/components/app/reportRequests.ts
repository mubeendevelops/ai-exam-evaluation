import { useQuery } from '@tanstack/react-query'
import { api } from '../../api/client'
import type { components } from '../../api/schema'
import type { Tone } from '../ui'

/** Report requests (P43, D255): the Governor asks, the admin answers; both read them all. */
export type ReportRequest = components['schemas']['ReportRequestOut']
export type ReportPurpose = ReportRequest['purpose']
export type ReportState = ReportRequest['state']

export const TITLE_MAX = 120
export const SCOPE_MAX = 500
export const NOTE_MAX = 500
export const NAME_MAX = 120

export const PURPOSE_LABEL: Record<ReportPurpose, string> = {
  naac: 'NAAC',
  nirf: 'NIRF',
  university: 'University',
  other: 'Other',
}

export const REPORT_STATE: Record<ReportState, { label: string; tone: Tone }> = {
  requested: { label: 'Waiting for the admin', tone: 'amber' },
  initiated: { label: 'Initiated', tone: 'emerald' },
  declined: { label: 'Declined', tone: 'red' },
  withdrawn: { label: 'Withdrawn', tone: 'gray' },
}

/** A date or a time as the person's own short date. */
export function dayOf(iso: string): string {
  return new Date(iso.length === 10 ? `${iso}T00:00:00` : iso).toLocaleDateString()
}

/** The request's status in words: "Initiated, passed to X (role) on date" (D168, D255). */
export function statusLine(r: ReportRequest): string {
  const on = r.closed_at ? ` on ${dayOf(r.closed_at)}` : ''
  switch (r.state) {
    case 'requested':
      return `Waiting for the admin since ${dayOf(r.requested_at)}`
    case 'initiated':
      return `Initiated, passed to ${r.passed_to_name ?? ''}${
        r.passed_to_role ? ` (${r.passed_to_role})` : ''
      }${on}`
    case 'declined':
      return `Declined${on}`
    case 'withdrawn':
      return `Withdrawn${on}`
  }
}

export function useReportRequests(state?: ReportState) {
  return useQuery({
    queryKey: ['report-requests', state ?? 'all'],
    queryFn: async () => {
      const { data } = await api.GET('/api/v1/report-requests', {
        params: { query: state ? { state } : {} },
      })
      if (!data) throw new Error('report requests unavailable')
      return data
    },
  })
}
