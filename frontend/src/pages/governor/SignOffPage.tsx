import { useState } from 'react'
import { Link } from 'react-router'
import { PageBanner } from '../../components/app/PageBanner'
import { FormError } from '../../components/public/fields'
import { SelectInput } from '../../components/schema/controls'
import { Badge, EmptyState, GlassPanel } from '../../components/ui'
import { sectionTitle } from '../admin/controls'
import { UNIT_STATE, unitLabel, useUnits, type WorkUnit } from '../admin/data'

type StateFilter = '' | 'submitted' | 'frozen'

function when(iso: string): string {
  return new Date(iso).toLocaleString()
}

const reviewLink =
  'rounded-lg border border-purple-500/40 px-3 py-1.5 text-xs font-semibold text-purple-200 hover:bg-purple-950/40'

function UnitRow({ unit }: { unit: WorkUnit }) {
  const unmarked = unit.submission?.unmarked.length ?? 0
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 py-3 text-xs">
      <div className="min-w-0 space-y-1">
        <p className="flex flex-wrap items-center gap-2 text-sm font-semibold text-white">
          {unitLabel(unit)} <Badge tone={UNIT_STATE[unit.state].tone}>{stateLabel(unit)}</Badge>
        </p>
        <p className="text-gray-400">
          {unit.paper.title} · {unit.subject.name} · {unit.owner.name} · {unit.counts.completed} of{' '}
          {unit.counts.total} booklets marked
          {unmarked > 0 ? ` · ${unmarked} not marked (with a reason)` : ''}
        </p>
        {unit.state === 'submitted' && unit.submission && (
          <p className="text-gray-400">Submitted {when(unit.submission.submitted_at)}</p>
        )}
        {unit.frozen && (
          <p className="text-gray-400">
            Frozen and signed off by {unit.frozen.frozen_by.name}, {when(unit.frozen.frozen_at)}
          </p>
        )}
      </div>
      <Link
        to={`/governor/units/${unit.id}`}
        className={reviewLink}
        aria-label={`${unit.state === 'submitted' ? 'Review' : 'View'} ${unit.code}`}
      >
        {unit.state === 'submitted' ? 'Review for sign-off' : 'View marks'}
      </Link>
    </li>
  )
}

function stateLabel(unit: WorkUnit): string {
  return unit.state === 'frozen' ? 'Frozen and signed off' : 'Waiting for sign-off'
}

function oldestSubmissionFirst(a: WorkUnit, b: WorkUnit): number {
  return (a.submission?.submitted_at ?? '').localeCompare(b.submission?.submitted_at ?? '')
}

function newestFreezeFirst(a: WorkUnit, b: WorkUnit): number {
  return (b.frozen?.frozen_at ?? '').localeCompare(a.frozen?.frozen_at ?? '')
}

function UnitGroup({ title, units, empty }: { title: string; units: WorkUnit[]; empty: string }) {
  return (
    <GlassPanel as="section" aria-label={title} className="space-y-2 p-6">
      <h2 className={sectionTitle}>{title}</h2>
      {units.length === 0 ? (
        <p className="text-xs text-gray-400">{empty}</p>
      ) : (
        <ul className="divide-y divide-gray-800">
          {units.map((u) => (
            <UnitRow key={u.id} unit={u} />
          ))}
        </ul>
      )}
    </GlassPanel>
  )
}

/**
 * Sign-off (P40, D251): the units SMEs have submitted, oldest submission first, each opening
 * its review; the frozen units below, newest first. Filters by subject, student year and state.
 * The freeze is the publication (D253): a whole unit at once, final.
 */
export default function SignOffPage() {
  const units = useUnits()
  const [subject, setSubject] = useState('')
  const [year, setYear] = useState('')
  const [state, setState] = useState<StateFilter>('')
  const all = units.data ?? []
  const subjects = [...new Map(all.map((u) => [u.subject.id, u.subject.name])).entries()].sort(
    (a, b) => a[1].localeCompare(b[1]),
  )
  const years = [...new Set(all.map((u) => u.year))].sort()
  const kept = all.filter(
    (u) => (!subject || u.subject.id === subject) && (!year || u.year === year),
  )
  const submitted = kept.filter((u) => u.state === 'submitted').sort(oldestSubmissionFirst)
  const frozen = kept.filter((u) => u.state === 'frozen').sort(newestFreezeFirst)
  return (
    <div className="space-y-6">
      <PageBanner
        icon="fa-solid fa-stamp"
        iconTone="text-purple-400"
        title="Sign-off"
        description="Units submitted by their SMEs wait here. Review each unit's marks, then freeze and sign it off, or send it back to the SME with a note."
      />
      {units.isPending && <p className="text-xs text-gray-400">Loading the units…</p>}
      {units.isError && <FormError message="The units could not be loaded. Reload the page." />}
      {units.data && all.length === 0 && (
        <EmptyState icon="fa-solid fa-inbox" title="No unit is waiting for your sign-off">
          An SME submits a unit once every booklet is marked or has a reason.
        </EmptyState>
      )}
      {all.length > 0 && (
        <>
          <GlassPanel
            as="section"
            aria-label="Filters"
            className="grid gap-3 p-4 sm:grid-cols-3 md:max-w-3xl"
          >
            <SelectInput
              label="Subject"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
            >
              <option value="">All subjects</option>
              {subjects.map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </SelectInput>
            <SelectInput
              label="Student year"
              value={year}
              onChange={(e) => setYear(e.target.value)}
            >
              <option value="">All years</option>
              {years.map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </SelectInput>
            <SelectInput
              label="State"
              value={state}
              onChange={(e) => setState(e.target.value as StateFilter)}
            >
              <option value="">Waiting and frozen</option>
              <option value="submitted">Waiting for sign-off</option>
              <option value="frozen">Frozen and signed off</option>
            </SelectInput>
          </GlassPanel>
          {state !== 'frozen' && (
            <UnitGroup
              title="Waiting for sign-off, oldest first"
              units={submitted}
              empty="No unit is waiting for your sign-off."
            />
          )}
          {state !== 'submitted' && (
            <UnitGroup
              title="Frozen and signed off"
              units={frozen}
              empty="No unit has been frozen yet."
            />
          )}
        </>
      )}
    </div>
  )
}
