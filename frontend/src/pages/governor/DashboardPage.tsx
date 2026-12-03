import { Link } from 'react-router'
import { PageBanner } from '../../components/app/PageBanner'
import { FormError } from '../../components/public/fields'
import { Badge, GlassPanel } from '../../components/ui'
import { sectionTitle } from '../admin/controls'
import { useGovernorSummary, type AttentionItem, type GovernorSummary } from './data'

function Figure({
  label,
  value,
  hint,
  tone,
}: {
  label: string
  value: string
  hint?: string
  tone?: string
}) {
  return (
    <div className="rounded-xl border border-gray-800 bg-gray-900/40 p-4">
      <dt className="text-[10px] font-semibold tracking-wider text-gray-400 uppercase">{label}</dt>
      <dd className={`mt-1 text-2xl font-bold ${tone ?? 'text-white'}`}>{value}</dd>
      {hint && <dd className="mt-1 text-[11px] text-gray-500">{hint}</dd>}
    </div>
  )
}

function percentText(value: number | null): string {
  return value === null ? '—' : `${value.toFixed(1)} %`
}

function day(iso: string): string {
  return new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  })
}

function Figures({ found }: { found: GovernorSummary }) {
  const year = found.academic_year.label
  return (
    <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4" aria-label="Figures">
      <Figure
        label="Waiting for sign-off"
        value={String(found.units_waiting)}
        tone={found.units_waiting > 0 ? 'text-amber-300' : undefined}
        hint="Submitted units"
      />
      <Figure
        label="Frozen this year"
        value={String(found.frozen_this_year)}
        hint={`Academic year ${year}`}
      />
      <Figure
        label="Booklets marked"
        value={String(found.booklets_marked)}
        hint={
          found.booklets_unmarked > 0
            ? `${found.booklets_unmarked} not marked (absent, unreadable) left out`
            : 'In units frozen this year'
        }
      />
      <Figure
        label="College mean"
        value={percentText(found.mean_percent)}
        hint="Frozen units this year"
      />
      <Figure
        label="Pass rate"
        value={percentText(found.pass_rate)}
        hint={`At ${found.pass_percent} % or more`}
      />
      <Figure
        label="Overdue units"
        value={String(found.overdue_units)}
        tone={found.overdue_units > 0 ? 'text-red-300' : undefined}
        hint="Open past their due date"
      />
      <Figure label="Open report requests" value={String(found.open_report_requests)} />
    </dl>
  )
}

function AttentionRow({ item }: { item: AttentionItem }) {
  const what = [item.paper_title ?? 'Deleted paper', item.subject_name, item.year]
    .filter(Boolean)
    .join(' · ')
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 py-3">
      <div className="min-w-0">
        <p className="text-sm font-semibold text-white">
          {item.code} <span className="font-normal text-gray-400">— {what}</span>
        </p>
        <p className="text-xs text-gray-400">
          {item.kind === 'submitted'
            ? `Submitted by ${item.owner_name}${item.submitted_at ? ` on ${day(item.submitted_at)}` : ''}`
            : `${item.owner_name} · due ${day(item.due_date)}`}
        </p>
      </div>
      {item.kind === 'submitted' ? (
        <Link
          to={`/governor/units/${item.unit_id}`}
          className="rounded-lg border border-purple-500/40 px-3 py-1.5 text-xs font-semibold text-purple-200 hover:bg-purple-950/40"
          aria-label={`Review ${item.code} for sign-off`}
        >
          Review for sign-off
        </Link>
      ) : (
        <Badge tone="red">Overdue</Badge>
      )}
    </li>
  )
}

function Attention({ found }: { found: GovernorSummary }) {
  const submitted = found.attention.filter((a) => a.kind === 'submitted')
  const overdue = found.attention.filter((a) => a.kind === 'overdue')
  return (
    <GlassPanel as="section" aria-labelledby="attention-title" className="space-y-4 p-6">
      <h2 id="attention-title" className={sectionTitle}>
        <i className="fa-solid fa-bell text-amber-400" aria-hidden="true" /> Needs your attention
      </h2>
      {found.attention.length === 0 && (
        <p className="text-xs text-gray-400">
          Nothing waits for you: no unit is submitted or overdue.
        </p>
      )}
      {submitted.length > 0 && (
        <div>
          <h3 className="text-xs font-semibold text-gray-300">
            Waiting for your sign-off, oldest first
          </h3>
          <ul aria-label="Waiting for sign-off" className="divide-y divide-gray-800">
            {submitted.map((a) => (
              <AttentionRow key={a.unit_id} item={a} />
            ))}
          </ul>
        </div>
      )}
      {overdue.length > 0 && (
        <div>
          <h3 className="text-xs font-semibold text-gray-300">Overdue units</h3>
          <ul aria-label="Overdue units" className="divide-y divide-gray-800">
            {overdue.map((a) => (
              <AttentionRow key={a.unit_id} item={a} />
            ))}
          </ul>
        </div>
      )}
    </GlassPanel>
  )
}

/** The Governor's dashboard (P39, D247, D261): units waiting and overdue, and this academic
 * year's figures from frozen units only (D249, D250). */
export default function GovernorDashboardPage() {
  const summary = useGovernorSummary()
  const found = summary.data
  return (
    <div className="space-y-6">
      <PageBanner
        icon="fa-solid fa-gauge-high"
        iconTone="text-purple-400"
        title="Dashboard"
        description="The college at a glance: what waits for your sign-off and how students did in the units frozen this academic year."
      />
      {summary.isPending && <p className="text-xs text-gray-400">Loading the figures…</p>}
      {summary.isError && (
        <FormError message="Could not load the figures. Reload the page to try again." />
      )}
      {found && (
        <>
          <Figures found={found} />
          <p className="text-[11px] text-gray-500">
            Marks come from frozen units only: submitted units are not counted until you freeze
            them. Dates are UTC.
          </p>
          <Attention found={found} />
        </>
      )}
    </div>
  )
}
