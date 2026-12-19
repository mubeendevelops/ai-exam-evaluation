import { useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router'
import { PageBanner } from '../../components/app/PageBanner'
import { FormError } from '../../components/public/fields'
import { SelectInput, TextInput } from '../../components/schema/controls'
import { Badge, EmptyState, GlassPanel, type Tone } from '../../components/ui'
import { PrimaryButton, RowButton, sectionTitle } from '../admin/controls'
import {
  useAuditEvents,
  useAuditOptions,
  type AuditEvent,
  type AuditFilter,
  type AuditGroup,
} from './data'

const GROUP_TONE: Record<AuditGroup, Tone> = {
  access: 'indigo',
  units: 'cyan',
  marking: 'emerald',
  content: 'amber',
  reports: 'purple',
  system: 'gray',
}

const ROLE_WORD: Record<NonNullable<AuditEvent['actor_role']>, string> = {
  admin: 'Admin',
  sme: 'SME',
  governor: 'Governor',
}

const th = 'px-2 py-2 font-semibold text-gray-400'
const td = 'px-2 py-2 align-top text-gray-200'

/** "2026-12-04 10:30" in UTC: the date filters are UTC dates too. */
export function utcText(iso: string): string {
  return `${iso.slice(0, 10)} ${iso.slice(11, 16)}`
}

function Actor({ event }: { event: AuditEvent }) {
  if (event.actor_kind === 'system') return <span className="text-gray-400">System</span>
  if (event.actor_kind === 'operator') return <span className="text-gray-400">Tarn operator</span>
  if (!event.actor_name) return <span className="text-gray-500">Former account</span>
  return (
    <>
      <span className="font-semibold text-white">{event.actor_name}</span>{' '}
      {event.actor_role && <Badge tone="gray">{ROLE_WORD[event.actor_role]}</Badge>}
    </>
  )
}

/**
 * The Governor's Audit Log (P42, D254): who did what and when in the college, newest first, 50
 * a page ("Load more" continues after the last row). A row shows the time (UTC), the action in
 * the screen's words, the actor, the unit's code and the code of the question, paper or subject
 * of a content event. Never the details inside an event: no student, roll number, mark or note.
 * Filters live in the URL and apply with the button.
 */
export default function AuditPage() {
  const [params, setParams] = useSearchParams()
  const options = useAuditOptions()
  const filter: AuditFilter = {
    group: (params.get('group') ?? '') as AuditFilter['group'],
    actor: params.get('actor') ?? '',
    unit_code: params.get('unit') ?? '',
    from: params.get('from') ?? '',
    to: params.get('to') ?? '',
  }
  const [draft, setDraft] = useState(filter)
  const events = useAuditEvents(filter)
  const rows = events.data?.pages.flatMap((p) => p.events) ?? []
  const filtered = Object.values(filter).some(Boolean)
  const groupLabel = new Map(options.data?.groups.map((g) => [g.key, g.label]))
  const badDates = draft.from !== '' && draft.to !== '' && draft.from > draft.to

  function apply(next: AuditFilter) {
    const query = new URLSearchParams()
    if (next.group) query.set('group', next.group)
    if (next.actor) query.set('actor', next.actor)
    if (next.unit_code.trim()) query.set('unit', next.unit_code.trim())
    if (next.from) query.set('from', next.from)
    if (next.to) query.set('to', next.to)
    setParams(query, { replace: true })
  }

  function submit(e: FormEvent) {
    e.preventDefault()
    if (!badDates) apply(draft)
  }

  function clear() {
    const empty: AuditFilter = { group: '', actor: '', unit_code: '', from: '', to: '' }
    setDraft(empty)
    apply(empty)
  }

  return (
    <div className="space-y-6">
      <PageBanner
        icon="fa-solid fa-clock-rotate-left"
        iconTone="text-purple-400"
        title="Audit Log"
        description="Who did what and when in the college, newest first. It shows the action, the person and the unit, never what is inside an event: no student names, roll numbers, marks or notes."
      />
      <GlassPanel as="section" aria-label="Filters" className="p-4">
        <form className="flex flex-wrap items-end gap-3" onSubmit={submit}>
          <div className="w-52">
            <SelectInput
              label="Kind of action"
              value={draft.group}
              onChange={(e) =>
                setDraft({ ...draft, group: e.target.value as AuditFilter['group'] })
              }
            >
              <option value="">All actions</option>
              {options.data?.groups.map((g) => (
                <option key={g.key} value={g.key}>
                  {g.label}
                </option>
              ))}
            </SelectInput>
          </div>
          <div className="w-56">
            <SelectInput
              label="Done by"
              value={draft.actor}
              onChange={(e) => setDraft({ ...draft, actor: e.target.value })}
            >
              <option value="">Anyone</option>
              {options.data?.actors.map((a) => (
                <option key={a.key} value={a.key}>
                  {a.role ? `${a.name} (${ROLE_WORD[a.role]})` : a.name}
                </option>
              ))}
            </SelectInput>
          </div>
          <div className="w-36">
            <TextInput
              label="Unit code"
              value={draft.unit_code}
              maxLength={50}
              placeholder="U-0001"
              onChange={(e) => setDraft({ ...draft, unit_code: e.target.value })}
            />
          </div>
          <div className="w-40">
            <TextInput
              label="From (UTC)"
              type="date"
              value={draft.from}
              onChange={(e) => setDraft({ ...draft, from: e.target.value })}
            />
          </div>
          <div className="w-40">
            <TextInput
              label="To (UTC)"
              type="date"
              value={draft.to}
              onChange={(e) => setDraft({ ...draft, to: e.target.value })}
            />
          </div>
          <PrimaryButton type="submit" disabled={badDates}>
            Apply filters
          </PrimaryButton>
          {(filtered || Object.values(draft).some(Boolean)) && (
            <RowButton onClick={clear}>Clear filters</RowButton>
          )}
        </form>
        {badDates && (
          <p role="alert" className="mt-2 text-xs text-red-300">
            The first date is after the last.
          </p>
        )}
      </GlassPanel>
      {events.isPending && <p className="text-xs text-gray-400">Loading the audit log…</p>}
      {events.isError && <FormError message="Could not load the audit log. Reload the page." />}
      {events.data && rows.length === 0 && (
        <EmptyState icon="fa-solid fa-clock-rotate-left" title="Nothing found">
          {filtered ? 'No event matches these filters.' : 'The college has no audited event yet.'}
        </EmptyState>
      )}
      {events.data && rows.length > 0 && (
        <GlassPanel as="section" aria-labelledby="audit-title" className="space-y-3 p-6">
          <h2 id="audit-title" className={sectionTitle}>
            <i className="fa-solid fa-clock-rotate-left text-purple-400" aria-hidden="true" />{' '}
            Events
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs" aria-label="Audit log">
              <thead>
                <tr className="border-b border-gray-800">
                  <th className={th}>Time (UTC)</th>
                  <th className={th}>Action</th>
                  <th className={th}>Done by</th>
                  <th className={th}>Unit</th>
                  <th className={th}>Content</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-800">
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td className={`${td} whitespace-nowrap font-mono text-gray-400`}>
                      <time dateTime={r.at}>{utcText(r.at)}</time>
                    </td>
                    <td className={td}>
                      {r.label}{' '}
                      <Badge tone={GROUP_TONE[r.group]}>{groupLabel.get(r.group) ?? r.group}</Badge>
                    </td>
                    <td className={td}>
                      <Actor event={r} />
                    </td>
                    <td className={`${td} font-mono`}>{r.unit_code ?? '—'}</td>
                    <td className={`${td} font-mono`}>{r.content_code ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between">
            <p className="text-[11px] text-gray-500">
              {rows.length} event{rows.length === 1 ? '' : 's'} shown
              {events.hasNextPage ? '' : ' · end of the log'}
            </p>
            {events.hasNextPage && (
              <RowButton
                onClick={() => void events.fetchNextPage()}
                disabled={events.isFetchingNextPage}
              >
                {events.isFetchingNextPage ? 'Loading…' : 'Load more'}
              </RowButton>
            )}
          </div>
          {events.isFetchNextPageError && <FormError message="Could not load more. Try again." />}
        </GlassPanel>
      )}
    </div>
  )
}
