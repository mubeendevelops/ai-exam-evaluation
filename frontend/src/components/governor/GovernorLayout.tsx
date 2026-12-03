import type { ReactNode } from 'react'
import { matchPath, useLocation } from 'react-router'
import { PortalLayout, type PortalGroup } from '../app/PortalLayout'

/** The Governor portal's sidebar (D247): no mock exists, so the order follows the business
 * architecture; the sections not built yet show a short empty state (P40-P43). */
export const governorGroups: readonly PortalGroup[] = [
  {
    label: 'Oversight',
    items: [
      { to: '/governor', label: 'Dashboard', icon: 'fa-solid fa-gauge-high', end: true },
      { to: '/governor/units', label: 'Sign-off', icon: 'fa-solid fa-stamp' },
      { to: '/governor/analytics', label: 'Analytics', icon: 'fa-solid fa-chart-column' },
      { to: '/governor/workload', label: 'SME Workload', icon: 'fa-solid fa-users-gear' },
      { to: '/governor/audit', label: 'Audit Log', icon: 'fa-solid fa-clock-rotate-left' },
      { to: '/governor/reports', label: 'Report Requests', icon: 'fa-solid fa-file-signature' },
    ],
  },
  {
    label: 'Account',
    items: [{ to: '/governor/profile', label: 'My Profile', icon: 'fa-solid fa-user' }],
  },
]

const TITLES: readonly [string, string][] = governorGroups.flatMap((g) =>
  g.items.map((i): [string, string] => [i.to, i.label]),
)

export function governorTitleOf(pathname: string): string {
  return TITLES.find(([path]) => matchPath(path, pathname))?.[1] ?? 'Dashboard'
}

/** The bell until the Governor's notices come (P43, D256, D260). */
function BellPlaceholder() {
  return (
    <button
      type="button"
      disabled
      aria-label="Notifications"
      title="Notices of submitted units and report requests come in a later update."
      className="rounded-lg p-2 text-gray-500"
    >
      <i className="fa-solid fa-bell" aria-hidden="true" />
    </button>
  )
}

/** The Governor portal frame (P39, D247), on the shared `PortalLayout`. */
export function GovernorLayout({
  onProfile,
  onRecoveryCodes,
  children,
}: {
  onProfile: () => void
  onRecoveryCodes: () => void
  children: ReactNode
}) {
  const location = useLocation()
  return (
    <PortalLayout
      groups={governorGroups}
      navLabel="Governor sections"
      portalName="Governor Portal"
      title={governorTitleOf(location.pathname)}
      roleLine="Governor"
      tools={<BellPlaceholder />}
      onProfile={onProfile}
      onRecoveryCodes={onRecoveryCodes}
    >
      {children}
    </PortalLayout>
  )
}
