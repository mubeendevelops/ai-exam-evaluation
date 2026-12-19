import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { adminSession } from '../../test/adminFixtures'
import { reportRequestOf } from '../../test/reportFixtures'
import { renderApp } from '../../test/render'

afterEach(() => vi.unstubAllGlobals())

const WAITING = reportRequestOf({ note: 'The principal wants it early' })
const WITHDRAWN = reportRequestOf({
  id: 'rr-2',
  title: 'Old request',
  state: 'withdrawn',
  closed_by: { id: 'g-1', name: 'Dr. Governor' },
  closed_at: '2026-12-02T10:00:00Z',
  version: 2,
})

describe('Audit & External Reports (admin, P43)', () => {
  it('shows the inbox and filters by state', async () => {
    const mock = adminSession({ 'GET /api/v1/report-requests': { json: [WAITING, WITHDRAWN] } })
    const user = userEvent.setup()
    renderApp('/admin/reports')
    const waiting = await screen.findByRole('listitem', {
      name: 'Request NAAC criterion 2 results',
    })
    expect(waiting).toHaveTextContent('Asked by Dr. Governor')
    expect(waiting).toHaveTextContent('The principal wants it early')
    expect(within(waiting).getByRole('button', { name: 'Mark initiated' })).toBeInTheDocument()
    const old = screen.getByRole('listitem', { name: 'Request Old request' })
    expect(within(old).queryByRole('button', { name: 'Decline' })).toBeNull()
    expect(old).toHaveTextContent('Withdrawn on')
    await user.selectOptions(screen.getByLabelText('Show'), 'requested')
    const calls = mock.callsTo('GET /api/v1/report-requests')
    expect(calls[calls.length - 1]?.query.get('state')).toBe('requested')
  })

  it('marks a request initiated with the name and role', async () => {
    const mock = adminSession({
      'GET /api/v1/report-requests': { json: [WAITING] },
      'POST /api/v1/report-requests/rr-1/initiate': {
        json: { ...WAITING, state: 'initiated', passed_to_name: 'Dr. Rao', version: 2 },
      },
    })
    const user = userEvent.setup()
    renderApp('/admin/reports')
    const card = await screen.findByRole('listitem', { name: 'Request NAAC criterion 2 results' })
    await user.click(within(card).getByRole('button', { name: 'Mark initiated' }))
    const dialog = await screen.findByRole('dialog', {
      name: 'Mark “NAAC criterion 2 results” initiated',
    })
    const submit = within(dialog).getByRole('button', { name: 'Mark initiated' })
    expect(submit).toBeDisabled()
    await user.type(within(dialog).getByLabelText('Passed to (name)'), 'Dr. Rao')
    await user.type(within(dialog).getByLabelText('Their role (optional)'), 'NAAC coordinator')
    await user.click(submit)
    expect(await screen.findByText(/marked initiated; the Governor was notified/)).toBeVisible()
    expect(mock.callsTo('POST /api/v1/report-requests/rr-1/initiate')[0]?.body).toEqual({
      passed_to_name: 'Dr. Rao',
      passed_to_role: 'NAAC coordinator',
      expected_version: 1,
    })
  })

  it('declines with a note and keeps the dialog open when refused', async () => {
    adminSession({
      'GET /api/v1/report-requests': { json: [WAITING] },
      'POST /api/v1/report-requests/rr-1/decline': {
        status: 409,
        json: { detail: 'The request changed since it was loaded: reload it.' },
      },
    })
    const user = userEvent.setup()
    renderApp('/admin/reports')
    const card = await screen.findByRole('listitem', { name: 'Request NAAC criterion 2 results' })
    await user.click(within(card).getByRole('button', { name: 'Decline' }))
    const dialog = await screen.findByRole('dialog', {
      name: 'Decline “NAAC criterion 2 results”',
    })
    await user.type(within(dialog).getByLabelText('Note to the Governor'), 'Filed already')
    await user.click(within(dialog).getByRole('button', { name: 'Decline request' }))
    expect(await within(dialog).findByText(/changed since it was loaded/)).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Note to the Governor')).toHaveValue('Filed already')
  })
})
