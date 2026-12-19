import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { unitOf } from '../../test/adminFixtures'
import { governorSession, governorSummaryOf, unitMarksOf } from '../../test/governorFixtures'
import { renderApp } from '../../test/render'

afterEach(() => vi.unstubAllGlobals())

function figure(label: string): HTMLElement {
  const dt = screen.getByText(label, { selector: 'dt' })
  return dt.parentElement as HTMLElement
}

describe('Governor dashboard (P39, D261)', () => {
  it('shows the figures from frozen units this academic year', async () => {
    governorSession()
    renderApp('/governor')
    await screen.findByText('Waiting for sign-off', { selector: 'dt' })
    for (const [label, value] of [
      ['Waiting for sign-off', '2'],
      ['Frozen this year', '3'],
      ['Booklets marked', '118'],
      ['College mean', '61.4 %'],
      ['Pass rate', '87.3 %'],
      ['Overdue units', '1'],
      ['Open report requests', '0'],
    ]) {
      expect(figure(label as string)).toHaveTextContent(value as string)
    }
    expect(figure('Frozen this year')).toHaveTextContent('Academic year 2026-27')
    expect(figure('Pass rate')).toHaveTextContent('At 40 % or more')
    expect(figure('Booklets marked')).toHaveTextContent('4 not marked')
    expect(screen.getByText(/submitted units are not counted until you freeze/)).toBeVisible()
  })

  it('lists submitted units oldest first, then overdue ones, and opens the review', async () => {
    governorSession({
      'GET /api/v1/units/unit-1/marks': {
        json: unitMarksOf(unitOf({ state: 'submitted', version: 3 })),
      },
    })
    const user = userEvent.setup()
    renderApp('/governor')
    const panel = await screen.findByRole('region', { name: 'Needs your attention' })
    const waiting = within(panel).getByRole('list', { name: 'Waiting for sign-off' })
    const rows = within(waiting).getAllByRole('listitem')
    expect(rows.map((r) => r.textContent)).toEqual([
      expect.stringContaining('U-0001'),
      expect.stringContaining('U-0002'),
    ])
    expect(rows[0]).toHaveTextContent('Submitted by Asha Rao on 18 Nov 2026')
    const overdue = within(panel).getByRole('list', { name: 'Overdue units' })
    expect(overdue).toHaveTextContent('U-0003')
    expect(overdue).toHaveTextContent('Deleted paper')
    expect(overdue).toHaveTextContent('Meera Iyer · due 1 Nov 2026')
    expect(within(overdue).getByText('Overdue')).toBeVisible()
    await user.click(within(rows[0] as HTMLElement).getByRole('link', { name: /Review U-0001/ }))
    expect(await screen.findByRole('heading', { name: /U-0001 · PHY-2026-MID/ })).toBeVisible()
  })

  it('reads well with nothing frozen and nothing waiting', async () => {
    governorSession({
      'GET /api/v1/governor/summary': {
        json: governorSummaryOf({
          units_waiting: 0,
          overdue_units: 0,
          frozen_this_year: 0,
          booklets_marked: 0,
          booklets_unmarked: 0,
          mean_percent: null,
          pass_rate: null,
          attention: [],
        }),
      },
    })
    renderApp('/governor')
    expect(await screen.findByText(/Nothing waits for you/)).toBeVisible()
    expect(figure('College mean')).toHaveTextContent('—')
    expect(figure('Pass rate')).toHaveTextContent('—')
  })

  it('says so when the figures cannot be loaded', async () => {
    governorSession({
      'GET /api/v1/governor/summary': { status: 500, json: { detail: 'Server error.' } },
    })
    renderApp('/governor')
    expect(await screen.findByText(/Could not load the figures/)).toBeVisible()
  })
})
