import type { components } from '../api/schema'

type ReportRequest = components['schemas']['ReportRequestOut']
type Notice = components['schemas']['NotificationOut']

/** A report request (P43), waiting unless changed. */
export function reportRequestOf(over: Partial<ReportRequest> = {}): ReportRequest {
  return {
    id: 'rr-1',
    title: 'NAAC criterion 2 results',
    purpose: 'naac',
    scope: 'Every subject of the second year',
    period_from: '2026-07-01',
    period_to: '2026-12-31',
    needed_by: '2027-01-15',
    note: '',
    state: 'requested',
    requested_by: { id: 'g-1', name: 'Dr. Governor' },
    requested_at: '2026-12-01T09:00:00Z',
    passed_to_name: null,
    passed_to_role: null,
    decline_note: null,
    closed_by: null,
    closed_at: null,
    version: 1,
    ...over,
  }
}

/** A notice in the admin's or the Governor's bell (P43, D256). */
export function stageHNoticeOf(over: Partial<Notice> = {}): Notice {
  return {
    id: 'n-1',
    kind: 'unit_submitted',
    unit_id: 'unit-1',
    unit_code: 'U-0001',
    report_request_id: null,
    purpose: null,
    due_date: null,
    request_id: null,
    note: null,
    returned_by: null,
    created_at: '2026-12-01T09:00:00Z',
    read_at: null,
    ...over,
  }
}
