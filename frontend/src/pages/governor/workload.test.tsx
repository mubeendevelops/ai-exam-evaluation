import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { governorSession, workloadRowOf } from '../../test/governorFixtures'
import { renderApp } from '../../test/render'

afterEach(() => vi.unstubAllGlobals())

const smes = [
  workloadRowOf(),
  workloadRowOf({
    user_id: 'sme-2',
    display_name: 'Ravi Kumar',
    status: 'idle',
    open_units: 0,
    overdue_units: 0,
    booklets_pending: 0,
    handed_in: 2,
    on_time_rate: 100,
    average_turnaround_days: 2,
  }),
  workloadRowOf({
    user_id: 'sme-3',
    display_name: 'Meera Iyer',
    status: 'suspended',
    open_units: 1,
    submitted_units: 0,
    frozen_units: 0,
    overdue_units: 0,
    booklets_pending: 120,
    heavy_load: true,
    handed_in: 0,
    on_time_rate: null,
    average_turnaround_days: null,
  }),
]

function names(): string[] {
  const table = screen.getByRole('table', { name: 'SME workload' })
  return within(table)
    .getAllByRole('row')
    .slice(1, -1)
    .map((r) => (r.querySelector('td span')?.textContent ?? '').trim())
}

describe('governor: SME Workload (P41)', () => {
  it('lists every SME with status, overdue, heavy load and totals', async () => {
    governorSession({
      'GET /api/v1/governor/workload': {
        json: {
          smes,
          totals: {
            open_units: 3,
            submitted_units: 2,
            frozen_units: 6,
            overdue_units: 1,
            booklets_pending: 160,
            handed_in: 6,
            on_time_rate: 83.3,
            average_turnaround_days: 5,
          },
        },
      },
    })
    renderApp('/governor/workload')
    const table = await screen.findByRole('table', { name: 'SME workload' })
    expect(names()).toEqual(['Asha Rao', 'Meera Iyer', 'Ravi Kumar'])
    const rows = within(table).getAllByRole('row')
    expect(rows[1]).toHaveTextContent('Active')
    expect(rows[1]).toHaveTextContent('75.0 % of 4')
    expect(rows[1]).toHaveTextContent('6.5 days')
    expect(rows[2]).toHaveTextContent('Suspended')
    expect(rows[2]).toHaveTextContent('Heavy load')
    expect(rows[2]).toHaveTextContent('—')
    expect(within(table).getByLabelText('Totals')).toHaveTextContent('83.3 %')
    expect(table).not.toHaveTextContent(/mean|marks/i)
  })

  it('sorts by a column, empty figures last', async () => {
    governorSession({
      'GET /api/v1/governor/workload': {
        json: {
          smes,
          totals: {
            open_units: 3,
            submitted_units: 2,
            frozen_units: 6,
            overdue_units: 1,
            booklets_pending: 160,
            handed_in: 6,
            on_time_rate: 83.3,
            average_turnaround_days: 5,
          },
        },
      },
    })
    const user = userEvent.setup()
    renderApp('/governor/workload')
    await screen.findByRole('table', { name: 'SME workload' })
    await user.click(screen.getByRole('button', { name: 'Booklets pending' }))
    expect(names()).toEqual(['Meera Iyer', 'Asha Rao', 'Ravi Kumar'])
    expect(screen.getByRole('columnheader', { name: /Booklets pending/ })).toHaveAttribute(
      'aria-sort',
      'descending',
    )
    await user.click(screen.getByRole('button', { name: 'Avg. turnaround' }))
    expect(names()).toEqual(['Asha Rao', 'Ravi Kumar', 'Meera Iyer'])
    await user.click(screen.getByRole('button', { name: 'Avg. turnaround' }))
    expect(names()).toEqual(['Ravi Kumar', 'Asha Rao', 'Meera Iyer'])
    await user.click(screen.getByRole('button', { name: 'SME' }))
    expect(names()).toEqual(['Asha Rao', 'Meera Iyer', 'Ravi Kumar'])
  })

  it('says so when the college has no SME', async () => {
    governorSession({
      'GET /api/v1/governor/workload': {
        json: {
          smes: [],
          totals: {
            open_units: 0,
            submitted_units: 0,
            frozen_units: 0,
            overdue_units: 0,
            booklets_pending: 0,
            handed_in: 0,
            on_time_rate: null,
            average_turnaround_days: null,
          },
        },
      },
    })
    renderApp('/governor/workload')
    expect(await screen.findByText('No SME yet')).toBeVisible()
  })
})
