import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Call } from '../../test/mockApi'
import { analyticsOptions, governorSession, groupOf, groupsOf } from '../../test/governorFixtures'
import { renderApp } from '../../test/render'

afterEach(() => vi.unstubAllGlobals())

const law = groupOf({
  key: 'sub-law',
  label: 'Business Law',
  code: 'LAW',
  marked: 3,
  unmarked: 0,
  mean_percent: 50,
  small_group: true,
})
const paper = groupOf({ key: 'paper-1', label: 'Accounts end-term', code: 'ACC-END' })
const years = [
  groupOf({ key: '2024-25', label: '2024-25', code: '', mean_percent: 53.5, pass_rate: 62.5 }),
  groupOf({ key: '2025-26', label: '2025-26', code: '', mean_percent: 60, pass_rate: 100 }),
]

function analyticsSession(over: Record<string, unknown> = {}) {
  let percent = 40
  return governorSession({
    'GET /api/v1/analytics/options': { json: analyticsOptions },
    'GET /api/v1/analytics/groups': (call: Call) => {
      const by = call.query.get('by') as 'subject' | 'paper' | 'year'
      const rows = { subject: [groupOf(), law], paper: [paper], year: years }[by]
      return { json: groupsOf(by, rows, { pass_percent: percent }) }
    },
    'GET /api/v1/analytics/trend': { json: groupsOf('year', years) },
    'GET /api/v1/analytics/agreement': {
      json: {
        filter: { year: null, subject_id: null, exam_code: null },
        subjects: [
          {
            subject_id: 'sub-acc',
            subject_name: 'Accounts',
            subject_code: 'ACC',
            compared: 14,
            mean_gap_percent: 1.4,
            changed_share: 14.3,
            small_group: false,
          },
        ],
      },
    },
    'GET /api/v1/analytics/papers/paper-1/questions': (call: Call) => ({
      json: {
        paper_id: 'paper-1',
        version: Number(call.query.get('version') ?? 2),
        versions: [2, 1],
        title: 'Accounts end-term',
        exam_code: 'ACC-END',
        slots: [
          {
            label: '1',
            question_code: 'Q1',
            max_marks: 10,
            answers: 3,
            mean_percent: 63.3,
            zero_share: 0,
            compared: 3,
            changed_share: 0,
            small_group: true,
          },
          {
            label: '10',
            question_code: 'Q10',
            max_marks: 10,
            answers: 3,
            mean_percent: 46.7,
            zero_share: 33.3,
            compared: 3,
            changed_share: 33.3,
            small_group: true,
          },
        ],
      },
    }),
    'GET /api/v1/college/pass-percent': () => ({ json: { pass_percent: percent, default: 40 } }),
    'PUT /api/v1/college/pass-percent': (call: Call) => {
      const asked = (call.body as { pass_percent: number }).pass_percent
      if (asked === 99) return { status: 422, json: { detail: 'Not allowed here.' } }
      percent = asked
      return { json: { pass_percent: percent, default: 40 } }
    },
    ...over,
  })
}

describe('governor: Analytics (P41)', () => {
  it('shows the tables with figures, small groups and distribution bars', async () => {
    analyticsSession()
    renderApp('/governor/analytics')
    const bySubject = await screen.findByRole('table', { name: 'By subject' })
    const rows = within(bySubject).getAllByRole('row')
    expect(rows[1]).toHaveTextContent('Accounts')
    expect(rows[1]).toHaveTextContent('59.7 %')
    expect(rows[1]).toHaveTextContent('80.0 %')
    expect(rows[2]).toHaveTextContent('Small group')
    expect(
      within(rows[1] as HTMLElement).getByRole('img', {
        name: /Distribution of Accounts: 0–10 %: 0/,
      }),
    ).toBeInTheDocument()
    expect(await screen.findByRole('table', { name: 'By paper' })).toHaveTextContent(
      'ACC-END — Accounts end-term',
    )
    expect(await screen.findByRole('table', { name: 'By year' })).toHaveTextContent('2025-26')
    expect(await screen.findByRole('table', { name: 'Agreement' })).toHaveTextContent('14.3 %')
    expect(screen.getAllByText(/Pass rate at 40 % or more/).length).toBeGreaterThan(0)
  })

  it('sends the filters from the URL and changes them', async () => {
    const api = analyticsSession()
    const user = userEvent.setup()
    renderApp('/governor/analytics?year=2024-25&exam=ACC-END')
    await screen.findByRole('table', { name: 'By subject' })
    expect(screen.getByLabelText('Year')).toHaveValue('2024-25')
    expect(screen.getByLabelText('Exam code')).toHaveValue('ACC-END')
    const first = api.callsTo('GET /api/v1/analytics/groups')[0]
    expect(first?.query.get('year')).toBe('2024-25')
    expect(first?.query.get('exam_code')).toBe('ACC-END')

    await user.selectOptions(screen.getByLabelText('Subject'), 'Business Law')
    await waitFor(() =>
      expect(
        api
          .callsTo('GET /api/v1/analytics/agreement')
          .some(
            (c) => c.query.get('subject_id') === 'sub-law' && c.query.get('year') === '2024-25',
          ),
      ).toBe(true),
    )
    await user.click(screen.getByRole('button', { name: 'Clear filters' }))
    expect(screen.getByLabelText('Year')).toHaveValue('')
    expect(screen.getByLabelText('Subject')).toHaveValue('')
  })

  it('opens a paper’s question analysis and switches its version', async () => {
    const api = analyticsSession()
    const user = userEvent.setup()
    renderApp('/governor/analytics')
    await user.click(
      await screen.findByRole('button', { name: 'Questions of ACC-END — Accounts end-term' }),
    )
    const table = await screen.findByRole('table', { name: 'Questions' })
    const rows = within(table).getAllByRole('row')
    expect(rows.map((r) => r.textContent)).toEqual([
      expect.stringContaining('Question'),
      expect.stringContaining('Q1'),
      expect.stringContaining('Q10'),
    ])
    expect(rows[2]).toHaveTextContent('33.3 %')
    await user.selectOptions(screen.getByLabelText('Paper version'), 'Version 1')
    await waitFor(() =>
      expect(
        api
          .callsTo('GET /api/v1/analytics/papers/paper-1/questions')
          .some((c) => c.query.get('version') === '1'),
      ).toBe(true),
    )
    await user.click(screen.getByRole('button', { name: 'Close' }))
    expect(screen.queryByRole('table', { name: 'Questions' })).not.toBeInTheDocument()
  })

  it('draws the trend of a subject across years with a legend and a table', async () => {
    const api = analyticsSession()
    const user = userEvent.setup()
    renderApp('/governor/analytics')
    await user.selectOptions(await screen.findByLabelText('Trend of'), 'Accounts')
    const chart = await screen.findByRole('img', { name: /Trend across years/ })
    expect(chart.getAttribute('aria-label')).toContain('2024-25 mean 53.5 %, pass rate 62.5 %')
    expect(screen.getByLabelText('Legend')).toHaveTextContent('Mean')
    expect(screen.getByLabelText('Legend')).toHaveTextContent('Pass rate')
    expect(screen.getByRole('table', { name: 'Trend table' })).toHaveTextContent('60.0 %')
    expect(api.callsTo('GET /api/v1/analytics/trend')[0]?.query.get('subject_id')).toBe('sub-acc')
  })

  it('sets the pass percentage and shows a refusal', async () => {
    const api = analyticsSession()
    const user = userEvent.setup()
    renderApp('/governor/analytics')
    await waitFor(() => expect(screen.getByLabelText('Pass percentage')).toHaveValue(40))
    const field = screen.getByLabelText('Pass percentage')
    await user.clear(field)
    await user.type(field, '0')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('Enter a whole number from 1 to 100.')).toBeVisible()
    expect(api.callsTo('PUT /api/v1/college/pass-percent')).toHaveLength(0)

    await user.clear(field)
    await user.type(field, '99')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('Not allowed here.')).toBeVisible()

    await user.clear(screen.getByLabelText('Pass percentage'))
    await user.type(screen.getByLabelText('Pass percentage'), '60')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findAllByText(/Pass rate at 60 % or more/)).not.toHaveLength(0)
    expect(api.callsTo('PUT /api/v1/college/pass-percent').at(-1)?.body).toEqual({
      pass_percent: 60,
    })
  })

  it('says so when nothing is frozen yet, and keeps the pass percentage', async () => {
    analyticsSession({
      'GET /api/v1/analytics/options': { json: { years: [], subjects: [], exam_codes: [] } },
    })
    renderApp('/governor/analytics')
    expect(await screen.findByText('No frozen unit yet')).toBeVisible()
    expect(screen.getByLabelText('Pass percentage')).toBeInTheDocument()
  })
})
