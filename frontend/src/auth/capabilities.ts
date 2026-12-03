import type { components } from '../api/schema'

type Me = components['schemas']['MeOut']
export type Capability = Me['capabilities'][number]
export type Role = Me['user']['role']

/** What a persona may do comes from the server (`/auth/me`, D177): the screens never decide
 * from the role name alone. */
export function can(me: Me, capability: Capability): boolean {
  return me.capabilities.includes(capability)
}

/** Where a signed-in person lands: the admin on the admin page, an SME on My Assignments
 * (P31, D215), the Governor on the Governor's dashboard (P39, D247). */
export function homeOf(me: Me): string {
  if (can(me, 'manage_smes')) return '/admin'
  if (can(me, 'view_own_work')) return '/sme'
  return '/governor'
}

/** How a role is written in the UI ("SME", never "teacher"; D176). */
export const roleLabel: Record<Role, string> = {
  admin: 'Admin',
  sme: 'SME',
  governor: 'Governor',
}
