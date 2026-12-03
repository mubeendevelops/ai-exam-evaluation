import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { adminSession } from '../../test/adminFixtures'
import { governorSession } from '../../test/governorFixtures'
import { renderApp } from '../../test/render'
import { smeSession } from '../../test/smeFixtures'

afterEach(() => vi.unstubAllGlobals())

const GROUPS: [string, string[]][] = [
  [
    'Oversight',
    ['Dashboard', 'Sign-off', 'Analytics', 'SME Workload', 'Audit Log', 'Report Requests'],
  ],
  ['Account', ['My Profile']],
]

describe('Governor portal frame (P39, D247)', () => {
  it('lands on the dashboard with the sidebar in its order and no top-bar tabs', async () => {
    governorSession()
    renderApp('/')
    expect(await screen.findByRole('heading', { name: 'Dashboard', level: 1 })).toBeInTheDocument()
    const sidebar = screen.getByRole('navigation', { name: 'Governor sections' })
    expect(
      within(sidebar)
        .getAllByRole('group')
        .map((g) => g.getAttribute('aria-label')),
    ).toEqual(GROUPS.map(([label]) => label))
    for (const [label, items] of GROUPS) {
      const group = within(sidebar).getByRole('group', { name: label })
      expect(
        within(group)
          .getAllByRole('link')
          .map((l) => l.textContent?.trim()),
      ).toEqual(items)
    }
    expect(within(sidebar).getByRole('link', { name: 'Dashboard' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(screen.getAllByText('Dr. Governor').length).toBeGreaterThan(0)
    expect(screen.queryByRole('navigation', { name: 'Main' })).toBeNull()
    expect(screen.queryByRole('navigation', { name: 'SME sections' })).toBeNull()
    expect(screen.queryByRole('navigation', { name: 'Admin sections' })).toBeNull()
  })

  it('has a header with the tab title, the bell placeholder and the user menu', async () => {
    governorSession()
    const user = userEvent.setup()
    renderApp('/governor')
    const banner = await screen.findByRole('banner')
    expect(within(banner).getByText('Dashboard')).toBeInTheDocument()
    expect(within(banner).getByRole('button', { name: 'Notifications' })).toBeDisabled()
    expect(within(banner).queryByRole('combobox', { name: /Search/ })).toBeNull()
    const menu = within(banner).getByRole('button', { name: /Account menu for Dr. Governor/ })
    await user.click(menu)
    await user.click(await screen.findByRole('menuitem', { name: /Profile/ }))
    expect(await screen.findByRole('heading', { name: 'My Profile', level: 1 })).toBeVisible()
    expect(within(banner).getByText('My Profile')).toBeInTheDocument()
  })

  it.each([
    ['Analytics', 'Analytics'],
    ['SME Workload', 'SME workload is on its way'],
    ['Audit Log', 'The audit log is on its way'],
    ['Report Requests', 'No report requests yet'],
  ])('shows a short empty state for %s', async (link, empty) => {
    governorSession()
    const user = userEvent.setup()
    renderApp('/governor')
    const sidebar = await screen.findByRole('navigation', { name: 'Governor sections' })
    await user.click(within(sidebar).getByRole('link', { name: link }))
    expect(await screen.findByRole('heading', { name: link, level: 1 })).toBeVisible()
    expect(screen.getAllByText(new RegExp(empty)).length).toBeGreaterThan(0)
    expect(within(screen.getByRole('banner')).getByText(link)).toBeInTheDocument()
  })

  it('keeps the P28 sign-off page under Sign-off', async () => {
    governorSession()
    renderApp('/governor/units')
    expect(await screen.findByRole('heading', { name: /Governor portal/ })).toBeVisible()
    expect(
      within(screen.getByRole('navigation', { name: 'Governor sections' })).getByRole('link', {
        name: 'Sign-off',
      }),
    ).toHaveAttribute('aria-current', 'page')
  })

  it('shows name, email, the password change and recovery codes on My Profile', async () => {
    governorSession()
    renderApp('/governor/profile')
    const details = await screen.findByRole('region', { name: 'Dr. Governor' })
    expect(details).toHaveTextContent('Name')
    expect(details).toHaveTextContent('Email Address')
    expect(screen.getByRole('region', { name: 'Password' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Create new recovery codes/ })).toBeEnabled()
  })

  it('opens the sidebar from the menu button and gives focus back on Escape', async () => {
    governorSession()
    const user = userEvent.setup()
    renderApp('/governor')
    const button = await screen.findByRole('button', { name: 'Menu' })
    await user.click(button)
    expect(button).toHaveAttribute('aria-expanded', 'true')
    const sidebar = screen.getByRole('navigation', { name: 'Governor sections' })
    const links = within(sidebar).getAllByRole('link')
    await waitFor(() => expect(links[0]).toHaveFocus())
    await user.tab({ shift: true })
    expect(links.at(-1)).toHaveFocus()
    await user.keyboard('{Escape}')
    expect(button).toHaveAttribute('aria-expanded', 'false')
    expect(button).toHaveFocus()
    // Following a link closes it too.
    await user.click(button)
    await user.click(within(sidebar).getByRole('link', { name: 'My Profile' }))
    expect(await screen.findByRole('heading', { name: 'My Profile', level: 1 })).toBeVisible()
    expect(button).toHaveAttribute('aria-expanded', 'false')
  })

  it('sends an unknown /governor address to the dashboard', async () => {
    governorSession()
    renderApp('/governor/nothing-here')
    expect(await screen.findByRole('heading', { name: 'Dashboard', level: 1 })).toBeInTheDocument()
  })

  it('keeps the admin and the SME out of the Governor portal and unchanged', async () => {
    adminSession()
    renderApp('/governor')
    expect(await screen.findByRole('heading', { name: 'Dashboard Overview' })).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Admin sections' })).toBeInTheDocument()
    expect(screen.queryByRole('navigation', { name: 'Governor sections' })).toBeNull()
  })

  it('sends an SME from /governor to My Assignments in the SME frame', async () => {
    smeSession()
    renderApp('/governor/analytics')
    expect(
      await screen.findByRole('heading', { name: 'My Assignments', level: 1 }),
    ).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'SME sections' })).toBeInTheDocument()
    expect(screen.queryByRole('navigation', { name: 'Governor sections' })).toBeNull()
  })
})
