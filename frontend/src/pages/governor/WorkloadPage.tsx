import { useState } from 'react'
import { PageBanner } from '../../components/app/PageBanner'
import { FormError } from '../../components/public/fields'
import { Badge, EmptyState, GlassPanel, type Tone } from '../../components/ui'
import { sectionTitle } from '../admin/controls'
import { percentText, useWorkload, type WorkloadRow } from './data'

type Key =
  | 'display_name'
  | 'status'
  | 'open_units'
  | 'submitted_units'
  | 'frozen_units'
  | 'overdue_units'
  | 'booklets_pending'
  | 'on_time_rate'
  | 'average_turnaround_days'

const COLUMNS: { key: Key; label: string }[] = [
  { key: 'display_name', label: 'SME' },
  { key: 'status', label: 'Status' },
  { key: 'open_units', label: 'Open' },
  { key: 'submitted_units', label: 'Submitted' },
  { key: 'frozen_units', label: 'Frozen' },
  { key: 'overdue_units', label: 'Overdue' },
  { key: 'booklets_pending', label: 'Booklets pending' },
  { key: 'on_time_rate', label: 'On time' },
  { key: 'average_turnaround_days', label: 'Avg. turnaround' },
]

const STATUS: Record<WorkloadRow['status'], { label: string; tone: Tone }> = {
  active: { label: 'Active', tone: 'emerald' },
  idle: { label: 'Idle', tone: 'gray' },
  suspended: { label: 'Suspended', tone: 'red' },
}

function days(value: number | null): string {
  return value === null ? '—' : `${value.toFixed(1)} days`
}

function compare(a: WorkloadRow, b: WorkloadRow, key: Key): number {
  const x = a[key]
  const y = b[key]
  if (typeof x === 'string' && typeof y === 'string') return x.localeCompare(y)
  // Empty figures (no unit handed in yet) sort last either way.
  if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1
  return Number(x) - Number(y)
}

const th = 'px-2 py-2 font-semibold text-gray-400'
const td = 'px-2 py-2 text-gray-200'

/**
 * The Governor's SME Workload (P41, D258, D268): per SME the status, units by state, overdue
 * units, pending booklets, on-time rate and average turnaround, college-wide, with totals.
 * Counts and days only, never marks. Click a column heading to sort.
 */
export default function WorkloadPage() {
  const workload = useWorkload()
  const [sort, setSort] = useState<{ key: Key; down: boolean }>({
    key: 'display_name',
    down: false,
  })
  const rows = [...(workload.data?.smes ?? [])].sort((a, b) => {
    const c = compare(a, b, sort.key)
    const nullLast = a[sort.key] === null || b[sort.key] === null
    return (sort.down && !nullLast ? -c : c) || a.display_name.localeCompare(b.display_name)
  })
  const totals = workload.data?.totals

  function toggle(key: Key) {
    setSort((s) =>
      s.key === key
        ? { key, down: !s.down }
        : { key, down: key !== 'display_name' && key !== 'status' },
    )
  }

  return (
    <div className="space-y-6">
      <PageBanner
        icon="fa-solid fa-users-gear"
        iconTone="text-amber-400"
        title="SME Workload"
        description="Each SME's units as they stand now: what is open, overdue or handed in, and how quickly units come back. A unit counts for its current owner."
      />
      {workload.isPending && <p className="text-xs text-gray-400">Loading the workload…</p>}
      {workload.isError && <FormError message="Could not load the workload. Reload the page." />}
      {workload.data && rows.length === 0 && (
        <EmptyState icon="fa-solid fa-users" title="No SME yet">
          The admin invites SMEs; their work shows here.
        </EmptyState>
      )}
      {workload.data && rows.length > 0 && totals && (
        <GlassPanel as="section" aria-labelledby="workload-title" className="space-y-3 p-6">
          <h2 id="workload-title" className={sectionTitle}>
            <i className="fa-solid fa-users-gear text-amber-400" aria-hidden="true" /> SMEs
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs" aria-label="SME workload">
              <thead>
                <tr className="border-b border-gray-800">
                  {COLUMNS.map((c) => (
                    <th
                      key={c.key}
                      className={th}
                      aria-sort={
                        sort.key === c.key ? (sort.down ? 'descending' : 'ascending') : 'none'
                      }
                    >
                      <button
                        type="button"
                        className="flex items-center gap-1 hover:text-white"
                        onClick={() => toggle(c.key)}
                      >
                        {c.label}
                        {sort.key === c.key && (
                          <i
                            className={`fa-solid ${sort.down ? 'fa-caret-down' : 'fa-caret-up'}`}
                            aria-hidden="true"
                          />
                        )}
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-800">
                {rows.map((r) => (
                  <tr key={r.user_id}>
                    <td className={td}>
                      <span className="font-semibold text-white">{r.display_name}</span>{' '}
                      {r.heavy_load && <Badge tone="amber">Heavy load</Badge>}
                    </td>
                    <td className={td}>
                      <Badge tone={STATUS[r.status].tone}>{STATUS[r.status].label}</Badge>
                    </td>
                    <td className={td}>{r.open_units}</td>
                    <td className={td}>{r.submitted_units}</td>
                    <td className={td}>{r.frozen_units}</td>
                    <td className={r.overdue_units > 0 ? `${td} font-semibold text-red-300` : td}>
                      {r.overdue_units}
                    </td>
                    <td className={td}>{r.booklets_pending}</td>
                    <td className={td}>
                      {percentText(r.on_time_rate)}
                      {r.handed_in > 0 && <span className="text-gray-500"> of {r.handed_in}</span>}
                    </td>
                    <td className={td}>{days(r.average_turnaround_days)}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="border-t border-gray-700 font-semibold" aria-label="Totals">
                  <td className={td}>All SMEs</td>
                  <td className={td} />
                  <td className={td}>{totals.open_units}</td>
                  <td className={td}>{totals.submitted_units}</td>
                  <td className={td}>{totals.frozen_units}</td>
                  <td className={td}>{totals.overdue_units}</td>
                  <td className={td}>{totals.booklets_pending}</td>
                  <td className={td}>{percentText(totals.on_time_rate)}</td>
                  <td className={td}>{days(totals.average_turnaround_days)}</td>
                </tr>
              </tfoot>
            </table>
          </div>
          <p className="text-[11px] text-gray-500">
            On time: handed in on or before the due date (UTC). Turnaround: from receiving the unit
            (its creation or the last transfer) to its latest submission. Overdue: open past its due
            date. No marks are shown per SME.
          </p>
        </GlassPanel>
      )}
    </div>
  )
}
