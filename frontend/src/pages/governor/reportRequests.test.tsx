import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { governorSession } from '../../test/governorFixtures'
import { reportRequestOf } from '../../test/reportFixtures'
import { renderApp } from '../../test/render'

afterEach(() => vi.unstubAllGlobals())

const WAITING = reportRequestOf()
const INITIATED = reportRequestOf({
  id: 'rr-2',
  title: 'NIRF teaching figures',
  purpose: 'nirf',
  state: 'initiated',
  passed_to_name: 'Dr. Rao',
  passed_to_role: 'NIRF coordinator',
  closed_by: { id: 'a-1', name: 'Admin' },
  closed_at: '2026-12-03T10:00:00Z',
  version: 2,
})
const DECLINED = reportRequestOf({
  id: 'rr-3',
  title: 'University audit',
  purpose: 'university',
  state: 'declined',
  decline_note: 'Filed last month already',
  closed_by: { id: 'a-1', name: 'Admin' },
  closed_at: '2026-12-02T10:00:00Z',
  version: 2,
})

describe('Report Requests (Governor, P43)', () => {
  it('lists the requests with their status line', async () => {
    governorSession({ 'GET /api/v1/report-requests': { json: [WAITING, INITIATED, DECLINED] } })
    renderApp('/governor/reports')
    const initiated = await screen.findByRole('listitem', { name: 'Request NIRF teaching figures' })
    const day = new Date('2026-12-03T10:00:00Z').toLocaleDateString()
    expect(initiated).toHaveTextContent(`Initiated, passed to Dr. Rao (NIRF coordinator) on ${day}`)
    expect(within(initiated).queryByRole('button', { name: 'Withdraw' })).toBeNull()
    const declined = screen.getByRole('listitem', { name: 'Request University audit' })
    expect(declined).toHaveTextContent('Filed last month already')
    const waiting = screen.getByRole('listitem', { name: 'Request NAAC criterion 2 results' })
    expect(waiting).toHaveTextContent('Waiting for the admin')
    expect(within(waiting).getByRole('button', { name: 'Withdraw' })).toBeInTheDocument()
  })

  it('sends a new request', async () => {
    const mock = governorSession({
      'POST /api/v1/report-requests': { status: 201, json: WAITING },
    })
    const user = userEvent.setup()
    renderApp('/governor/reports')
    expect(await screen.findByText('No report requests yet')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /New request/ }))
    const dialog = await screen.findByRole('dialog', { name: 'Ask the admin for a report' })
    const send = within(dialog).getByRole('button', { name: 'Send request' })
    expect(send).toBeDisabled()
    await user.type(within(dialog).getByLabelText('Title'), 'NAAC criterion 2 results')
    await user.selectOptions(within(dialog).getByLabelText('For'), 'nirf')
    await user.type(within(dialog).getByLabelText('What it should cover'), 'Every subject')
    await user.type(within(dialog).getByLabelText('Period from'), '2026-12-31')
    await user.type(within(dialog).getByLabelText('Period to'), '2026-07-01')
    expect(within(dialog).getByText('The period ends before it starts.')).toBeInTheDocument()
    expect(send).toBeDisabled()
    await user.clear(within(dialog).getByLabelText('Period from'))
    await user.type(within(dialog).getByLabelText('Period from'), '2026-01-01')
    await user.click(send)
    expect(await screen.findByText(/Request sent/)).toBeInTheDocument()
    expect(mock.callsTo('POST /api/v1/report-requests')[0]?.body).toEqual({
      title: 'NAAC criterion 2 results',
      purpose: 'nirf',
      scope: 'Every subject',
      period_from: '2026-01-01',
      period_to: '2026-07-01',
      needed_by: null,
      note: '',
    })
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('withdraws a waiting request after asking', async () => {
    const mock = governorSession({
      'GET /api/v1/report-requests': { json: [WAITING] },
      'POST /api/v1/report-requests/rr-1/withdraw': {
        json: { ...WAITING, state: 'withdrawn', version: 2 },
      },
    })
    const user = userEvent.setup()
    renderApp('/governor/reports')
    const card = await screen.findByRole('listitem', { name: 'Request NAAC criterion 2 results' })
    await user.click(within(card).getByRole('button', { name: 'Withdraw' }))
    const confirm = await screen.findByRole('dialog', { name: 'Withdraw this request?' })
    await user.click(within(confirm).getByRole('button', { name: 'Withdraw' }))
    expect(await screen.findByText(/withdrawn\./)).toBeInTheDocument()
    expect(mock.callsTo('POST /api/v1/report-requests/rr-1/withdraw')[0]?.body).toEqual({
      expected_version: 1,
    })
  })

  it('says why a withdrawal was refused', async () => {
    governorSession({
      'GET /api/v1/report-requests': { json: [WAITING] },
      'POST /api/v1/report-requests/rr-1/withdraw': {
        status: 409,
        json: { detail: 'This request has been answered or withdrawn already.' },
      },
    })
    const user = userEvent.setup()
    renderApp('/governor/reports')
    const card = await screen.findByRole('listitem', { name: 'Request NAAC criterion 2 results' })
    await user.click(within(card).getByRole('button', { name: 'Withdraw' }))
    const confirm = await screen.findByRole('dialog', { name: 'Withdraw this request?' })
    await user.click(within(confirm).getByRole('button', { name: 'Withdraw' }))
    expect(await screen.findByText(/answered or withdrawn already/)).toBeInTheDocument()
  })
})
