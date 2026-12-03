import type { components } from '../api/schema'
import { healthy, meOf, tokenOf } from './fixtures'
import { mockApi } from './mockApi'

type Summary = components['schemas']['GovernorSummaryOut']
type Attention = Summary['attention'][number]

export function attentionOf(over: Partial<Attention> = {}): Attention {
  return {
    kind: 'submitted',
    unit_id: 'unit-1',
    code: 'U-0001',
    year: '2026',
    paper_title: 'Physics mid-term',
    subject_name: 'Physics',
    owner_name: 'Asha Rao',
    due_date: '2026-11-20',
    submitted_at: '2026-11-18T10:00:00Z',
    ...over,
  }
}

/** The Governor's dashboard on a plausible college. */
export function governorSummaryOf(over: Partial<Summary> = {}): Summary {
  return {
    academic_year: { start: '2026-07-01', end: '2027-07-01', label: '2026-27' },
    units_waiting: 2,
    overdue_units: 1,
    frozen_this_year: 3,
    booklets_marked: 118,
    booklets_unmarked: 4,
    mean_percent: 61.4,
    pass_rate: 87.3,
    pass_percent: 40,
    open_report_requests: 0,
    attention: [
      attentionOf(),
      attentionOf({
        unit_id: 'unit-2',
        code: 'U-0002',
        paper_title: 'Algebra final',
        subject_name: 'Mathematics',
        owner_name: 'Ravi Kumar',
        submitted_at: '2026-11-19T09:00:00Z',
      }),
      attentionOf({
        kind: 'overdue',
        unit_id: 'unit-3',
        code: 'U-0003',
        paper_title: null,
        subject_name: 'Chemistry',
        owner_name: 'Meera Iyer',
        due_date: '2026-11-01',
        submitted_at: null,
      }),
    ],
    ...over,
  }
}

/** A signed-in Governor: the refresh cookie works, /auth/me answers, the dashboard loads. */
export function governorSession(extra: Parameters<typeof mockApi>[0] = {}) {
  return mockApi({
    'POST /api/v1/auth/refresh': { json: tokenOf({ role: 'governor' }) },
    'GET /api/v1/auth/me': { json: meOf({ role: 'governor', display_name: 'Dr. Governor' }) },
    'GET /api/v1/health': { json: healthy },
    'GET /api/v1/governor/summary': { json: governorSummaryOf() },
    'GET /api/v1/units': { json: [] },
    ...extra,
  })
}
