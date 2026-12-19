import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { adminSession } from '../../test/adminFixtures'
import { governorSession } from '../../test/governorFixtures'
import { stageHNoticeOf } from '../../test/reportFixtures'
import { renderApp } from '../../test/render'
import { sentenceOf, targetOf } from './notifications'

afterEach(() => vi.unstubAllGlobals())

const SUBMITTED = stageHNoticeOf()
const FROZEN = stageHNoticeOf({
  id: 'n-2',
  kind: 'unit_frozen',
  unit_id: 'unit-2',
  unit_code: 'U-0002',
})
const ASKED = stageHNoticeOf({
  id: 'n-3',
  kind: 'report_requested',
  unit_id: null,
  unit_code: '',
  report_request_id: 'rr-1',
  purpose: 'naac',
})
const INITIATED = {
  ...ASKED,
  id: 'n-4',
  kind: 'report_initiated' as const,
  purpose: 'nirf' as const,
}
const DECLINED = {
  ...ASKED,
  id: 'n-5',
  kind: 'report_declined' as const,
  purpose: 'other' as const,
}

function list(items: unknown[]) {
  return { json: { items, total: items.length, unread: items.length, limit: 20, offset: 0 } }
}

describe("the admin's and the Governor's bells (P43, D256)", () => {
  it('words and targets each new kind for its portal', () => {
    const today = '2026-12-04'
    expect(sentenceOf(SUBMITTED, today, 'governor')).toBe(
      'Unit U-0001 was submitted and waits for your sign-off.',
    )
    expect(sentenceOf(SUBMITTED, today, 'admin')).toBe('Unit U-0001 was submitted to the Governor.')
    expect(sentenceOf(FROZEN, today, 'sme')).toBe(
      'Unit U-0002 was frozen and signed off by the Governor.',
    )
    expect(sentenceOf(ASKED, today, 'admin')).toBe('The Governor asked for a NAAC report.')
    expect(sentenceOf(INITIATED, today, 'governor')).toBe(
      'Your request for a NIRF report was initiated by the admin.',
    )
    expect(sentenceOf(DECLINED, today, 'governor')).toMatch(
      /^Your request for a report was declined/,
    )
    expect(targetOf(SUBMITTED, 'governor')).toBe('/governor/units/unit-1')
    expect(targetOf(SUBMITTED, 'admin')).toBe('/admin/upload/units/unit-1')
    expect(targetOf(FROZEN, 'sme')).toBe('/sme/units/unit-2')
    expect(targetOf(ASKED, 'admin')).toBe('/admin/reports')
    expect(targetOf(INITIATED, 'governor')).toBe('/governor/reports')
  })

  it("the Governor's bell lists the notices and opens the unit for sign-off", async () => {
    const mock = governorSession({
      'GET /api/v1/notifications/unread-count': { json: { unread: 2 } },
      'GET /api/v1/notifications': list([SUBMITTED, INITIATED]),
      'POST /api/v1/notifications/n-1/read': {
        json: { ...SUBMITTED, read_at: '2026-12-04T10:00:00Z' },
      },
      'GET /api/v1/units/unit-1/marks': { status: 404, json: { detail: 'Not found.' } },
      'GET /api/v1/units/unit-1': { status: 404, json: { detail: 'Not found.' } },
    })
    const user = userEvent.setup()
    renderApp('/governor')
    const bell = await screen.findByRole('button', { name: 'Notifications, 2 unread' })
    await user.click(bell)
    const panel = await screen.findByRole('dialog', { name: 'Notifications' })
    const items = await within(panel).findAllByRole('listitem')
    expect(items[0]).toHaveTextContent('Unit U-0001 was submitted and waits for your sign-off.')
    expect(items[1]).toHaveTextContent('Your request for a NIRF report was initiated by the admin.')
    await user.click(within(items[0]!).getByRole('button'))
    expect(mock.callsTo('POST /api/v1/notifications/n-1/read')).toHaveLength(1)
    expect(screen.queryByRole('dialog', { name: 'Notifications' })).toBeNull()
  })

  it("the admin's bell sits in the top bar and opens the report requests", async () => {
    const mock = adminSession({
      'GET /api/v1/notifications/unread-count': { json: { unread: 1 } },
      'GET /api/v1/notifications': list([ASKED, FROZEN]),
      'POST /api/v1/notifications/n-3/read': {
        json: { ...ASKED, read_at: '2026-12-04T10:00:00Z' },
      },
    })
    const user = userEvent.setup()
    renderApp('/admin')
    const banner = await screen.findByRole('banner')
    await user.click(await within(banner).findByRole('button', { name: 'Notifications, 1 unread' }))
    const panel = await screen.findByRole('dialog', { name: 'Notifications' })
    const items = await within(panel).findAllByRole('listitem')
    expect(items[0]).toHaveTextContent('The Governor asked for a NAAC report.')
    expect(items[1]).toHaveTextContent('Unit U-0002 was frozen and signed off.')
    await user.click(within(items[0]!).getByRole('button'))
    expect(
      await screen.findByRole('heading', { name: 'Audit & External Reports', level: 1 }),
    ).toBeVisible()
    expect(mock.callsTo('POST /api/v1/notifications/n-3/read')).toHaveLength(1)
  })
})
