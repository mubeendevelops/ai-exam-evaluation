import { useState } from 'react'
import { useMe } from '../../auth/AuthProvider'
import { ChangePasswordForm } from '../../components/app/ChangePasswordForm'
import { PageBanner } from '../../components/app/PageBanner'
import { RecoveryCodesModal } from '../../components/app/RecoveryCodesModal'
import { initialsOf } from '../../components/app/UserMenu'
import { GlassPanel } from '../../components/ui'

/** My Profile for the Governor (P39, D247): name, email, the password change and recovery codes.
 * The account is set up by Tarn (D180), so there is nothing else to edit. */
export default function GovernorProfilePage() {
  const me = useMe()
  const [codes, setCodes] = useState(false)
  const { user } = me
  return (
    <div className="space-y-6">
      <PageBanner
        icon="fa-solid fa-user"
        iconTone="text-emerald-400"
        title="My Profile"
        description="Your account, your password and your recovery codes."
      />
      <GlassPanel
        as="section"
        aria-labelledby="details-heading"
        className="max-w-2xl space-y-5 p-6"
      >
        <div className="flex items-center gap-4">
          <div
            aria-hidden="true"
            className="flex h-16 w-16 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-xl font-bold text-white ring-4 ring-indigo-500/20"
          >
            {initialsOf(user.display_name)}
          </div>
          <div className="min-w-0">
            <h2 id="details-heading" className="truncate text-lg font-bold text-white">
              {user.display_name}
            </h2>
            <p className="text-xs text-indigo-400">Governor of {me.college_name}</p>
          </div>
        </div>
        <dl className="grid grid-cols-1 gap-4 border-t border-gray-800 pt-4 text-xs sm:grid-cols-2">
          <div>
            <dt className="block text-gray-500">Name</dt>
            <dd className="mt-0.5 font-medium text-gray-200">{user.display_name}</dd>
          </div>
          <div>
            <dt className="block text-gray-500">Email Address</dt>
            <dd className="mt-0.5 font-medium text-gray-200">{user.email}</dd>
          </div>
        </dl>
      </GlassPanel>

      <div className="grid max-w-5xl gap-6 lg:grid-cols-2">
        <GlassPanel as="section" aria-label="Password" className="p-6">
          <ChangePasswordForm />
        </GlassPanel>
        <GlassPanel as="section" aria-labelledby="codes-heading" className="space-y-3 p-6">
          <h3
            id="codes-heading"
            className="text-sm font-bold tracking-wider text-purple-400 uppercase"
          >
            Recovery codes
          </h3>
          <p className="text-xs text-gray-300">
            One-time codes let you set a new password if you forget it.{' '}
            <strong className="text-white">
              {me.recovery_codes_left} unused code{me.recovery_codes_left === 1 ? '' : 's'}
            </strong>
            . New codes replace the old ones and are shown once.
          </p>
          <button
            type="button"
            onClick={() => setCodes(true)}
            className="inline-flex items-center gap-2 rounded-xl border border-gray-700 bg-gray-800 px-4 py-2 text-xs font-semibold text-gray-200 hover:bg-gray-700"
          >
            <i className="fa-solid fa-key" aria-hidden="true" /> Create new recovery codes
          </button>
        </GlassPanel>
      </div>
      <RecoveryCodesModal open={codes} onClose={() => setCodes(false)} />
    </div>
  )
}
