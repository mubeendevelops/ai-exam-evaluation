import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { unitOf } from '../../test/adminFixtures'
import { governorSession, marksRowOf, unitMarksOf } from '../../test/governorFixtures'
import { renderApp } from '../../test/render'

afterEach(() => vi.unstubAllGlobals())

const submission = {
  id: 'sub-1',
  submitted_by: { id: 't-1', name: 'Asha Rao' },
  submitted_at: '2026-11-18T10:00:00Z',
  unmarked: [{ booklet_id: 'bk-2', reason: 'other' as const, note: 'Pages torn' }],
  returned_at: null,
  returned_by: null,
  returned_by_role: null,
  return_note: '',
}

const submitted = unitOf({ state: 'submitted', version: 3, submission })
const older = unitOf({
  id: 'unit-4',
  code: 'U-0004',
  year: '2025',
  subject: { id: 'sub-maths', code: 'MAT', name: 'Mathematics' },
  state: 'submitted',
  submission: { ...submission, submitted_at: '2026-11-10T10:00:00Z' },
})
const frozen = unitOf({
  id: 'unit-2',
  code: 'U-0002',
  state: 'frozen',
  submission,
  frozen: { frozen_by: { id: 'g-1', name: 'Dr. Governor' }, frozen_at: '2026-11-01T10:00:00Z' },
})

describe('governor: Sign-off list (P40)', () => {
  it('lists submitted units oldest first, frozen below, and filters them', async () => {
    governorSession({ 'GET /api/v1/units': { json: [submitted, frozen, older] } })
    const user = userEvent.setup()
    renderApp('/governor/units')
    const waiting = await screen.findByRole('region', {
      name: 'Waiting for sign-off, oldest first',
    })
    const rows = within(waiting).getAllByRole('listitem')
    expect(rows.map((r) => r.textContent)).toEqual([
      expect.stringContaining('U-0004'),
      expect.stringContaining('U-0001'),
    ])
    expect(rows[1]).toHaveTextContent('1 not marked (with a reason)')
    expect(
      within(rows[1] as HTMLElement).getByRole('link', { name: 'Review U-0001' }),
    ).toHaveAttribute('href', '/governor/units/unit-1')
    const done = screen.getByRole('region', { name: 'Frozen and signed off' })
    expect(done).toHaveTextContent('U-0002')
    expect(done).toHaveTextContent('Frozen and signed off by Dr. Governor')

    await user.selectOptions(screen.getByLabelText('Subject'), 'Mathematics')
    expect(within(waiting).getAllByRole('listitem')).toHaveLength(1)
    expect(waiting).toHaveTextContent('U-0004')
    expect(done).toHaveTextContent('No unit has been frozen yet.')
    await user.selectOptions(screen.getByLabelText('Subject'), '')
    await user.selectOptions(screen.getByLabelText('Student year'), '2024')
    expect(waiting).not.toHaveTextContent('U-0004')
    await user.selectOptions(screen.getByLabelText('State'), 'frozen')
    expect(
      screen.queryByRole('region', { name: 'Waiting for sign-off, oldest first' }),
    ).not.toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Frozen and signed off' })).toHaveTextContent(
      'U-0002',
    )
  })

  it('says so when nothing has been submitted', async () => {
    governorSession()
    renderApp('/governor/units')
    expect(await screen.findByText('No unit is waiting for your sign-off')).toBeVisible()
  })
})

describe('governor: the unit review (P40, D251-D253)', () => {
  it('shows the preview: summary, students, marks per question and the sheet PDFs', async () => {
    const mock = governorSession({
      'GET /api/v1/units/unit-1/marks': { json: unitMarksOf(submitted) },
    })
    const user = userEvent.setup()
    renderApp('/governor/units/unit-1')
    expect(await screen.findByRole('heading', { name: /U-0001 · PHY-2026-MID/ })).toBeVisible()
    expect(screen.getByText(/nothing is saved until you freeze the unit/)).toBeVisible()
    const summary = screen.getByLabelText('Unit figures')
    expect(summary).toHaveTextContent('Booklets2')
    expect(summary).toHaveTextContent('Mean64.0 %')
    expect(summary).toHaveTextContent('1 absent')
    expect(summary).toHaveTextContent('1 of 2 answers')
    expect(screen.getByRole('table', { name: 'Distribution' })).toHaveTextContent('60–70 %')

    const table = screen.getByRole('table', { name: 'Students and totals' })
    expect(table).toHaveTextContent('1XX21CS001')
    expect(table).toHaveTextContent('32 of 50')
    expect(table).toHaveTextContent('v1, v2')
    expect(table).toHaveTextContent('Not marked: Other')
    await user.click(screen.getByRole('button', { name: 'Show marks of 1XX21CS001' }))
    const answers = screen.getByRole('table', { name: 'Marks of 1XX21CS001' })
    expect(answers).toHaveTextContent('1aQ-PHY-1')
    expect(within(answers).getAllByRole('row')).toHaveLength(3)
    expect(screen.getByRole('button', { name: /Result sheet v2 \(PDF\)/ })).toBeVisible()
    expect(screen.getByRole('button', { name: /Result sheet v1 \(PDF\)/ })).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Show marks of 1XX21CS002' }))
    expect(screen.getByText('Not marked: Other — Pages torn')).toBeVisible()
    expect(mock.callsTo('GET /api/v1/units/unit-1/marks')[0]?.query.get('limit')).toBe('25')
  })

  it('filters by name or roll number and by outcome through the API', async () => {
    const mock = governorSession({
      'GET /api/v1/units/unit-1/marks': (call) => ({
        json: unitMarksOf(submitted, {
          rows: call.query.get('outcome') === 'unmarked' ? [] : [marksRowOf()],
          matching: call.query.get('outcome') === 'unmarked' ? 0 : 1,
        }),
      }),
    })
    const user = userEvent.setup()
    renderApp('/governor/units/unit-1')
    await user.type(await screen.findByLabelText('Search student name or roll no.'), '1xx21')
    await waitFor(() =>
      expect(mock.callsTo('GET /api/v1/units/unit-1/marks').at(-1)?.query.get('q')).toBe('1xx21'),
    )
    await user.selectOptions(screen.getByLabelText('Outcome'), 'unmarked')
    expect(await screen.findByText('No student matches')).toBeVisible()
    expect(mock.callsTo('GET /api/v1/units/unit-1/marks').at(-1)?.query.get('outcome')).toBe(
      'unmarked',
    )
  })

  it('freezes after showing the summary again', async () => {
    const mock = governorSession({
      'GET /api/v1/units/unit-1/marks': { json: unitMarksOf(submitted) },
      'POST /api/v1/units/unit-1/freeze': { json: unitOf({ state: 'frozen' }) },
    })
    const user = userEvent.setup()
    renderApp('/governor/units/unit-1')
    await user.click(await screen.findByRole('button', { name: /Freeze and sign off/ }))
    const dialog = await screen.findByRole('dialog')
    expect(dialog).toHaveTextContent('This is final and publishes the results')
    expect(within(dialog).getByLabelText('Unit figures')).toHaveTextContent('Pass rate100.0 %')
    await user.click(within(dialog).getByRole('button', { name: 'Freeze and sign off' }))
    await waitFor(() => expect(mock.callsTo('POST /api/v1/units/unit-1/freeze')).toHaveLength(1))
    expect(mock.callsTo('POST /api/v1/units/unit-1/freeze')[0]?.body).toEqual({
      expected_version: 3,
    })
  })

  it('sends the unit back with a note, required', async () => {
    const mock = governorSession({
      'GET /api/v1/units/unit-1/marks': { json: unitMarksOf(submitted) },
      'POST /api/v1/units/unit-1/return': { json: unitOf({ state: 'open' }) },
      'GET /api/v1/units': { json: [] },
    })
    const user = userEvent.setup()
    renderApp('/governor/units/unit-1')
    await user.click(await screen.findByRole('button', { name: /Send back to SME/ }))
    const dialog = await screen.findByRole('dialog')
    const send = within(dialog).getByRole('button', { name: 'Send back' })
    expect(send).toBeDisabled()
    await user.type(within(dialog).getByLabelText('Note to the SME'), 'Recheck Q2 everywhere')
    await user.click(send)
    await waitFor(() => expect(mock.callsTo('POST /api/v1/units/unit-1/return')).toHaveLength(1))
    expect(mock.callsTo('POST /api/v1/units/unit-1/return')[0]?.body).toEqual({
      note: 'Recheck Q2 everywhere',
      expected_version: 3,
    })
    expect(await screen.findByRole('heading', { name: /Sign-off/ })).toBeVisible()
  })

  it('shows a frozen unit as final, without the buttons', async () => {
    governorSession({
      'GET /api/v1/units/unit-2/marks': { json: unitMarksOf(frozen) },
    })
    renderApp('/governor/units/unit-2')
    expect(await screen.findByText(/These marks are final/)).toBeVisible()
    expect(screen.queryByRole('button', { name: /Freeze and sign off/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Send back to SME/ })).not.toBeInTheDocument()
  })

  it('says so for a unit that is not waiting or frozen', async () => {
    governorSession({
      'GET /api/v1/units/unit-9/marks': { status: 404, json: { detail: 'Not found.' } },
    })
    renderApp('/governor/units/unit-9')
    expect(await screen.findByText('Unit not found')).toBeVisible()
    expect(screen.getByRole('link', { name: 'Back to Sign-off' })).toHaveAttribute(
      'href',
      '/governor/units',
    )
  })
})
