import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { auditEventOf, auditOptions, governorSession } from '../../test/governorFixtures'
import { renderApp } from '../../test/render'

afterEach(() => vi.unstubAllGlobals())

const LOG = 'GET /api/v1/audit-events'
const OPTIONS = 'GET /api/v1/audit-events/options'

const first = [
  auditEventOf(),
  auditEventOf({
    id: 'ev-2',
    at: '2026-12-04T10:30:15.123456Z',
    action: 'booklet.processed',
    label: 'Booklet pages cleaned',
    group: 'system',
    actor_kind: 'system',
    actor_id: null,
    actor_name: null,
    actor_role: null,
  }),
  auditEventOf({
    id: 'ev-3',
    at: '2026-12-03T08:00:00Z',
    action: 'content.edited',
    label: 'Content edited',
    group: 'content',
    actor_id: 'sme-1',
    actor_name: 'Asha Rao',
    actor_role: 'sme',
    unit_code: null,
    content_code: 'Q-PHY-1',
  }),
  auditEventOf({
    id: 'ev-4',
    at: '2026-12-02T08:00:00Z',
    action: 'tenant.suspended',
    label: 'College suspended',
    group: 'system',
    actor_kind: 'operator',
    actor_id: null,
    actor_name: null,
    actor_role: null,
    unit_code: null,
  }),
  auditEventOf({
    id: 'ev-5',
    at: '2026-12-01T08:00:00Z',
    action: 'auth.login',
    label: 'Signed in',
    group: 'access',
    actor_id: 'gone-1',
    actor_name: null,
    actor_role: null,
    unit_code: null,
  }),
]

function rowsOf(): HTMLElement[] {
  return within(screen.getByRole('table', { name: 'Audit log' }))
    .getAllByRole('row')
    .slice(1)
}

describe('governor: Audit Log (P42)', () => {
  it('lists the events: time in UTC, words, actor, unit and content codes', async () => {
    governorSession({
      [OPTIONS]: { json: auditOptions },
      [LOG]: { json: { events: first, next: null } },
    })
    renderApp('/governor/audit')
    expect(await screen.findByRole('heading', { name: 'Audit Log', level: 1 })).toBeVisible()
    await screen.findByRole('table', { name: 'Audit log' })
    const rows = rowsOf()
    expect(rows).toHaveLength(5)
    expect(rows[0]).toHaveTextContent('2026-12-04 10:30')
    expect(rows[0]).toHaveTextContent('Unit created')
    expect(rows[0]).toHaveTextContent('Admin User')
    expect(rows[0]).toHaveTextContent('Admin')
    expect(rows[0]).toHaveTextContent('U-0001')
    expect(rows[1]).toHaveTextContent('System')
    expect(rows[2]).toHaveTextContent('Q-PHY-1')
    expect(rows[2]).toHaveTextContent('SME')
    expect(rows[3]).toHaveTextContent('Tarn operator')
    expect(rows[4]).toHaveTextContent('Former account')
    expect(screen.getByText(/5 events shown · end of the log/)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Load more' })).toBeNull()
    // The action group shows in the options' words.
    expect(rows[0]).toHaveTextContent('Units and uploads')
  })

  it('sends the filters it is given, keeps them in the URL and clears them', async () => {
    const api = governorSession({
      [OPTIONS]: { json: auditOptions },
      [LOG]: { json: { events: first.slice(0, 1), next: null } },
    })
    const user = userEvent.setup()
    renderApp('/governor/audit')
    await screen.findByRole('table', { name: 'Audit log' })
    expect(api.callsTo(LOG)[0]?.query.toString()).toBe('')

    await user.selectOptions(screen.getByLabelText('Kind of action'), 'Marking')
    await user.selectOptions(screen.getByLabelText('Done by'), 'Asha Rao (SME)')
    await user.type(screen.getByLabelText('Unit code'), ' U-0007 ')
    await user.type(screen.getByLabelText('From (UTC)'), '2026-12-01')
    await user.type(screen.getByLabelText('To (UTC)'), '2026-12-03')
    // Nothing is asked until the filters are applied.
    expect(api.callsTo(LOG)).toHaveLength(1)
    await user.click(screen.getByRole('button', { name: 'Apply filters' }))
    await screen.findByRole('table', { name: 'Audit log' })
    const query = api.callsTo(LOG).at(-1)?.query
    expect(Object.fromEntries(query ?? [])).toEqual({
      group: 'marking',
      actor: 'sme-1',
      unit_code: 'U-0007',
      from: '2026-12-01',
      to: '2026-12-03',
    })

    await user.click(screen.getByRole('button', { name: 'Clear filters' }))
    await screen.findByRole('table', { name: 'Audit log' })
    expect(api.callsTo(LOG).at(-1)?.query.toString()).toBe('')
    expect(screen.getByLabelText('Unit code')).toHaveValue('')
    expect(screen.getByLabelText('Kind of action')).toHaveValue('')
  })

  it('starts from the filters in the URL', async () => {
    const api = governorSession({
      [OPTIONS]: { json: auditOptions },
      [LOG]: { json: { events: [], next: null } },
    })
    renderApp('/governor/audit?group=content&unit=U-0002&from=2026-11-01')
    expect(await screen.findByText('No event matches these filters.')).toBeVisible()
    expect(Object.fromEntries(api.callsTo(LOG)[0]?.query ?? [])).toEqual({
      group: 'content',
      unit_code: 'U-0002',
      from: '2026-11-01',
    })
  })

  it('loads more after the last row, appending without repeats', async () => {
    const second = [
      auditEventOf({ id: 'ev-6', at: '2026-11-30T08:00:00Z', label: 'Unit submitted' }),
    ]
    const api = governorSession({
      [OPTIONS]: { json: auditOptions },
      [LOG]: (call) =>
        call.query.get('before') === 'cursor-1'
          ? { json: { events: second, next: null } }
          : { json: { events: first.slice(0, 2), next: 'cursor-1' } },
    })
    const user = userEvent.setup()
    renderApp('/governor/audit')
    await screen.findByRole('table', { name: 'Audit log' })
    expect(rowsOf()).toHaveLength(2)
    expect(screen.getByText(/2 events shown$/)).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Load more' }))
    await screen.findByText('Unit submitted')
    expect(rowsOf()).toHaveLength(3)
    expect(api.callsTo(LOG).map((c) => c.query.get('before'))).toEqual([null, 'cursor-1'])
    expect(screen.queryByRole('button', { name: 'Load more' })).toBeNull()
    expect(screen.getByText(/3 events shown · end of the log/)).toBeVisible()
  })

  it('refuses dates the wrong way round', async () => {
    const api = governorSession({
      [OPTIONS]: { json: auditOptions },
      [LOG]: { json: { events: first.slice(0, 1), next: null } },
    })
    const user = userEvent.setup()
    renderApp('/governor/audit')
    await screen.findByRole('table', { name: 'Audit log' })
    await user.type(screen.getByLabelText('From (UTC)'), '2026-12-03')
    await user.type(screen.getByLabelText('To (UTC)'), '2026-12-01')
    expect(screen.getByRole('alert')).toHaveTextContent('The first date is after the last.')
    expect(screen.getByRole('button', { name: 'Apply filters' })).toBeDisabled()
    expect(api.callsTo(LOG)).toHaveLength(1)
  })

  it('says so when the log is empty or cannot be loaded', async () => {
    governorSession({
      [OPTIONS]: { json: auditOptions },
      [LOG]: { json: { events: [], next: null } },
    })
    const { unmount } = renderApp('/governor/audit')
    expect(await screen.findByText('The college has no audited event yet.')).toBeVisible()
    unmount()
    governorSession({ [OPTIONS]: { json: auditOptions }, [LOG]: { status: 500 } })
    renderApp('/governor/audit')
    expect(await screen.findByText(/Could not load the audit log/)).toBeVisible()
  })

  it('shows no detail of an event and sits under Audit Log in the sidebar', async () => {
    governorSession({
      [OPTIONS]: { json: auditOptions },
      [LOG]: { json: { events: first, next: null } },
    })
    renderApp('/governor/audit')
    const table = await screen.findByRole('table', { name: 'Audit log' })
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((h) => h.textContent),
    ).toEqual(['Time (UTC)', 'Action', 'Done by', 'Unit', 'Content'])
    expect(table).not.toHaveTextContent(/roll|mark|note|before|after/i)
    expect(
      within(screen.getByRole('navigation', { name: 'Governor sections' })).getByRole('link', {
        name: 'Audit Log',
      }),
    ).toHaveAttribute('aria-current', 'page')
  })
})
