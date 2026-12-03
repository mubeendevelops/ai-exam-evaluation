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

type UnitMarks = components['schemas']['UnitMarksOut']
type MarksRow = UnitMarks['rows'][number]
type WorkUnit = components['schemas']['UnitOut']

export function marksRowOf(over: Partial<MarksRow> = {}): MarksRow {
  return {
    booklet_id: 'bk-1',
    student_id: 'st-1',
    name: 'Ananya Sharma',
    roll_number: '1XX21CS001',
    outcome: 'approved',
    reason: null,
    note: '',
    total: 32,
    max_marks: 50,
    percent: 64,
    sheets: [
      {
        version: 1,
        total: 30,
        max_marks: 50,
        issued_at: '2026-11-10T10:00:00Z',
        pdf_url: '/api/v1/units/unit-1/booklets/bk-1/sheets/1/pdf',
      },
      {
        version: 2,
        total: 32,
        max_marks: 50,
        issued_at: '2026-11-12T10:00:00Z',
        pdf_url: '/api/v1/units/unit-1/booklets/bk-1/sheets/2/pdf',
      },
    ],
    answers: [
      {
        slot_label: '1a',
        question_code: 'Q-PHY-1',
        max_marks: 10,
        ai_mark: 6,
        sme_mark: 8,
        counted: true,
      },
      {
        slot_label: '2',
        question_code: 'Q-PHY-2',
        max_marks: 10,
        ai_mark: 7,
        sme_mark: 7,
        counted: true,
      },
    ],
    ...over,
  }
}

/** A submitted unit's preview: one marked booklet (amended to v2) and one absent. */
export function unitMarksOf(unit: WorkUnit, over: Partial<UnitMarks> = {}): UnitMarks {
  return {
    unit,
    preview: unit.state === 'submitted',
    summary: {
      booklets: 2,
      marked: 1,
      unmarked: { absent: 1, unreadable: 0, other: 0 },
      mean_percent: 64,
      pass_rate: 100,
      pass_percent: 40,
      distribution: [0, 0, 0, 0, 0, 0, 1, 0, 0, 0],
      answers_compared: 2,
      answers_changed: 1,
      changed_share: 50,
    },
    rows: [
      marksRowOf(),
      marksRowOf({
        booklet_id: 'bk-2',
        student_id: 'st-2',
        name: 'Rahul Verma',
        roll_number: '1XX21CS002',
        outcome: 'unmarked',
        reason: 'other',
        note: 'Pages torn',
        total: null,
        percent: null,
        sheets: [],
        answers: [],
      }),
    ],
    matching: 2,
    offset: 0,
    limit: 25,
    ...over,
  }
}
