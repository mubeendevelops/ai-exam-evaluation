import type { ReactNode } from 'react'
import { matchPath, useLocation } from 'react-router'
import { useAssignmentSummary, useMySubjects } from '../../pages/sme/data'
import { PortalLayout, type PortalGroup } from '../app/PortalLayout'
import { GlobalSearch } from './GlobalSearch'
import { NotificationBell } from '../app/NotificationBell'

/** The SME mock's sidebar (newrequirements/sme_portal.html), in its order and words; the icons
 * are FontAwesome stand-ins for its outline ones (D215). */
export const smeGroups: readonly PortalGroup[] = [
  {
    label: 'Workspace',
    items: [
      { to: '/sme', label: 'My Assignments', icon: 'fa-solid fa-clipboard-list', end: true },
      { to: '/sme/papers', label: 'Manage Question Papers', icon: 'fa-solid fa-box-archive' },
      { to: '/sme/schemas', label: 'Manage Schema', icon: 'fa-solid fa-table-cells-large' },
    ],
  },
  {
    label: 'Account & Insights',
    items: [
      { to: '/sme/profile', label: 'My Profile', icon: 'fa-solid fa-user' },
      { to: '/sme/reports', label: 'My Reports', icon: 'fa-solid fa-file-lines' },
    ],
  },
]

/** The header's tab title for each screen the SME frame holds. */
const TITLES: readonly [string, string][] = [
  ['/sme', 'My Assignments'],
  ['/sme/papers', 'Manage Question Papers'],
  ['/sme/papers/:blueprintId', 'Manage Question Papers'],
  ['/sme/schemas', 'Manage Schema'],
  ['/sme/schemas/:blueprintId', 'Manage Schema'],
  ['/sme/profile', 'My Profile'],
  ['/sme/reports', 'My Reports'],
  ['/sme/questions', 'Questions'],
  ['/sme/questions/:questionId', 'Questions'],
  ['/sme/units/:unitId', 'My Assignments'],
  ['/sme/units/:unitId/booklets/:bookletId', 'My Assignments'],
  ['/evaluate', 'Evaluation'],
]

export function titleOf(pathname: string): string {
  return TITLES.find(([path]) => matchPath(path, pathname))?.[1] ?? 'My Assignments'
}

/**
 * The SME portal frame (P31, D215), on the shared `PortalLayout`: the mock's groups with the
 * SME's name and first subject at the sidebar's foot, and a header with the tab title, search,
 * bell and the user menu (the drawer below 768 px is the frame's).
 */
export function SmeLayout({
  onProfile,
  onRecoveryCodes,
  children,
}: {
  onProfile: () => void
  onRecoveryCodes: () => void
  children: ReactNode
}) {
  const location = useLocation()
  const summary = useAssignmentSummary()
  const subjects = useMySubjects()
  const firstSubject = subjects.data?.[0]?.name
  const active = summary.data?.active ?? 0

  return (
    <PortalLayout
      groups={smeGroups}
      navLabel="SME sections"
      portalName="SME Operations Portal"
      title={titleOf(location.pathname)}
      roleLine={firstSubject ? `${firstSubject} SME` : 'SME'}
      badgeOf={(item) =>
        item.to === '/sme' &&
        active > 0 && (
          <span className="ml-auto rounded-full bg-cyan-950/80 px-2 py-0.5 text-[10px] text-cyan-300">
            {active} Active
          </span>
        )
      }
      tools={
        <>
          <GlobalSearch />
          <NotificationBell />
        </>
      }
      onProfile={onProfile}
      onRecoveryCodes={onRecoveryCodes}
    >
      {children}
    </PortalLayout>
  )
}
