import { useQueryClient } from '@tanstack/react-query'
import { Fragment, useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { api } from '../../api/client'
import { NETWORK_PROBLEM, problemOf } from '../../api/errors'
import { DownloadSheetButton, sheetFileName } from '../../components/evaluated/DownloadSheetButton'
import { FormError } from '../../components/public/fields'
import { SelectInput, TextArea, TextInput } from '../../components/schema/controls'
import { Badge, EmptyState, GlassPanel, Modal, useToast } from '../../components/ui'
import { formatMark } from '../../lib/review'
import {
  CancelButton,
  PrimaryButton,
  RowButton,
  SubmitInDialog,
  sectionTitle,
} from '../admin/controls'
import { UNIT_STATE, unitLabel, type WorkUnit } from '../admin/data'
import { REASON_MAX } from '../admin/TransferDialog'
import {
  MARKS_PAGE_SIZE,
  useUnitMarks,
  type MarksOutcome,
  type MarksRow,
  type MarksSummary,
  type UnitMarks,
} from './data'

const REASON: Record<string, string> = {
  absent: 'Absent',
  unreadable: 'Unreadable',
  other: 'Other',
}

const OUTCOMES: Record<MarksOutcome, string> = { approved: 'Marked', unmarked: 'Not marked' }

function outcomeOf(value: string | null): MarksOutcome | '' {
  return value === 'approved' || value === 'unmarked' ? value : ''
}

function pageOf(value: string | null): number {
  const n = Number(value)
  return Number.isInteger(n) && n > 1 ? n - 1 : 0
}

function percentText(value: number | null): string {
  return value === null ? '—' : `${value.toFixed(1)} %`
}

function mark(value: number | null): string {
  return value === null ? '—' : formatMark(value)
}

const link =
  'inline-flex items-center gap-1.5 rounded-lg border border-gray-700 bg-gray-800 px-2.5 py-1 text-[11px] font-semibold text-gray-200 hover:bg-gray-700'

// --- the summary ---------------------------------------------------------------------------

function Figure({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-xl border border-gray-800 bg-gray-900/40 p-3">
      <dt className="text-[10px] font-semibold tracking-wider text-gray-400 uppercase">{label}</dt>
      <dd className="mt-1 text-xl font-bold text-white">{value}</dd>
      {hint && <dd className="mt-0.5 text-[11px] text-gray-500">{hint}</dd>}
    </div>
  )
}

function unmarkedHint(summary: MarksSummary): string {
  const parts = (['absent', 'unreadable', 'other'] as const)
    .filter((r) => summary.unmarked[r] > 0)
    .map((r) => `${summary.unmarked[r]} ${REASON[r]?.toLowerCase()}`)
  return parts.length ? parts.join(', ') : 'Every booklet marked'
}

/** The unit's figures; shown on the page and again in the freeze dialog. */
export function SummaryFigures({ summary }: { summary: MarksSummary }) {
  const unmarked = summary.unmarked.absent + summary.unmarked.unreadable + summary.unmarked.other
  return (
    <div className="space-y-3">
      <dl
        className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6"
        aria-label="Unit figures"
      >
        <Figure label="Booklets" value={String(summary.booklets)} />
        <Figure label="Marked" value={String(summary.marked)} />
        <Figure label="Not marked" value={String(unmarked)} hint={unmarkedHint(summary)} />
        <Figure label="Mean" value={percentText(summary.mean_percent)} hint="Marked booklets" />
        <Figure
          label="Pass rate"
          value={percentText(summary.pass_rate)}
          hint={`At ${summary.pass_percent} % or more`}
        />
        <Figure
          label="Changed by the SME"
          value={percentText(summary.changed_share)}
          hint={`${summary.answers_changed} of ${summary.answers_compared} answers`}
        />
      </dl>
      <table className="w-full max-w-xl text-left text-[11px]" aria-label="Distribution">
        <caption className="pb-1 text-left text-[10px] font-semibold tracking-wider text-gray-400 uppercase">
          Distribution of marked booklets
        </caption>
        <thead>
          <tr className="text-gray-400">
            {summary.distribution.map((_, i) => (
              <th key={i} scope="col" className="px-1 font-normal">
                {i * 10}–{i * 10 + 10} %
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr className="text-gray-100">
            {summary.distribution.map((n, i) => (
              <td key={i} className="px-1 font-mono">
                {n}
              </td>
            ))}
          </tr>
        </tbody>
      </table>
    </div>
  )
}

// --- the rows -------------------------------------------------------------------------------

function Answers({ row }: { row: MarksRow }) {
  return (
    <div className="space-y-2 bg-gray-950/40 p-3">
      {row.outcome === 'unmarked' && (
        <p className="text-xs text-amber-200">
          Not marked: {REASON[row.reason ?? ''] ?? row.reason}
          {row.note && ` — ${row.note}`}
        </p>
      )}
      {row.answers.length === 0 ? (
        <p className="text-xs text-gray-400">No answers were read from this booklet.</p>
      ) : (
        <table className="w-full text-left text-xs" aria-label={`Marks of ${row.roll_number}`}>
          <thead className="text-[10px] tracking-wider text-gray-400 uppercase">
            <tr>
              <th className="py-1 pr-3">Question</th>
              <th className="py-1 pr-3">AI mark</th>
              <th className="py-1 pr-3">SME mark</th>
              <th className="py-1 pr-3">Max</th>
              <th className="py-1">Counted</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-800 text-gray-200">
            {row.answers.map((a) => (
              <tr key={a.slot_label}>
                <td className="py-1 pr-3">
                  {a.slot_label}
                  {a.question_code && (
                    <span className="ml-1 font-mono text-gray-500">{a.question_code}</span>
                  )}
                </td>
                <td className="py-1 pr-3">{mark(a.ai_mark)}</td>
                <td
                  className={`py-1 pr-3 ${a.sme_mark !== null && a.ai_mark !== null && a.sme_mark !== a.ai_mark ? 'font-semibold text-amber-200' : ''}`}
                >
                  {mark(a.sme_mark)}
                </td>
                <td className="py-1 pr-3">{formatMark(a.max_marks)}</td>
                <td className="py-1">{a.counted ? 'Yes' : 'No'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {row.sheets.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {[...row.sheets].reverse().map((s) => (
            <DownloadSheetButton
              key={s.version}
              url={s.pdf_url}
              filename={sheetFileName(row.roll_number, s.version)}
              label={`Result sheet v${s.version} (PDF)`}
              tone={s.version === row.sheets.length ? 'purple' : 'gray'}
            />
          ))}
        </div>
      )}
    </div>
  )
}

function Rows({ rows }: { rows: MarksRow[] }) {
  const [open, setOpen] = useState<string | null>(null)
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-xs" aria-label="Students and totals">
        <thead className="text-[10px] tracking-wider text-gray-400 uppercase">
          <tr>
            <th className="py-2 pr-3">Roll no.</th>
            <th className="py-2 pr-3">Student</th>
            <th className="py-2 pr-3">Outcome</th>
            <th className="py-2 pr-3">Total</th>
            <th className="py-2 pr-3">Percent</th>
            <th className="py-2 pr-3">Sheets</th>
            <th className="py-2">
              <span className="sr-only">Details</span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-800 text-gray-200">
          {rows.map((row) => {
            const expanded = open === row.booklet_id
            return (
              <Fragment key={row.booklet_id}>
                <tr>
                  <td className="py-2 pr-3 font-mono">{row.roll_number}</td>
                  <td className="py-2 pr-3">{row.name}</td>
                  <td className="py-2 pr-3">
                    <Badge tone={row.outcome === 'approved' ? 'emerald' : 'amber'}>
                      {row.outcome === 'approved'
                        ? OUTCOMES.approved
                        : `${OUTCOMES.unmarked}: ${REASON[row.reason ?? ''] ?? row.reason}`}
                    </Badge>
                  </td>
                  <td className="py-2 pr-3">
                    {row.total === null
                      ? '—'
                      : `${formatMark(row.total)} of ${formatMark(row.max_marks)}`}
                  </td>
                  <td className="py-2 pr-3">{percentText(row.percent)}</td>
                  <td className="py-2 pr-3">
                    {row.sheets.length ? row.sheets.map((s) => `v${s.version}`).join(', ') : '—'}
                  </td>
                  <td className="py-2 text-right">
                    <RowButton
                      aria-expanded={expanded}
                      aria-label={`${expanded ? 'Hide' : 'Show'} marks of ${row.roll_number}`}
                      onClick={() => setOpen(expanded ? null : row.booklet_id)}
                    >
                      {expanded ? 'Hide' : 'Marks'}
                    </RowButton>
                  </td>
                </tr>
                {expanded && (
                  <tr>
                    <td colSpan={7}>
                      <Answers row={row} />
                    </td>
                  </tr>
                )}
              </Fragment>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

// --- the dialogs ----------------------------------------------------------------------------

function FreezeDialog({ marks, onClose }: { marks: UnitMarks; onClose: () => void }) {
  const toast = useToast()
  const queryClient = useQueryClient()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const unit = marks.unit

  async function freeze() {
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      const { data, error: err } = await api.POST('/api/v1/units/{unit_id}/freeze', {
        params: { path: { unit_id: unit.id } },
        body: { expected_version: unit.version },
      })
      if (data) {
        toast.show(`${unit.code} frozen and signed off.`)
        await Promise.all([
          queryClient.invalidateQueries({ queryKey: ['units'] }),
          queryClient.invalidateQueries({ queryKey: ['governor'] }),
        ])
        onClose()
      } else setError(problemOf(err, 'Could not freeze the unit.').message)
    } catch {
      setError(NETWORK_PROBLEM)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      eyebrow="Freeze and sign off"
      title={`Freeze and sign off ${unit.code}?`}
      description="This is final and publishes the results: nothing in the unit can change afterwards, and it can no longer be sent back to the SME. The marks are kept in the frozen record."
      footer={
        <div className="flex justify-end gap-2">
          <CancelButton onClick={onClose}>Cancel</CancelButton>
          <button
            type="button"
            disabled={busy}
            onClick={() => void freeze()}
            className="rounded-xl bg-red-600 px-4 py-2 text-xs font-bold text-white hover:bg-red-500 disabled:opacity-60"
          >
            {busy ? 'Working…' : 'Freeze and sign off'}
          </button>
        </div>
      }
    >
      <div className="space-y-3">
        <p className="text-sm text-gray-300">{unitLabel(unit)}</p>
        <SummaryFigures summary={marks.summary} />
        <FormError message={error} />
      </div>
    </Modal>
  )
}

function SendBackDialog({ unit, onClose }: { unit: WorkUnit; onClose: () => void }) {
  const toast = useToast()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy || !note.trim()) return
    setBusy(true)
    setError(null)
    try {
      const { data, error: err } = await api.POST('/api/v1/units/{unit_id}/return', {
        params: { path: { unit_id: unit.id } },
        body: { note: note.trim(), expected_version: unit.version },
      })
      if (data) {
        toast.show(`${unit.code} sent back; ${unit.owner.name} was notified and emailed your note.`)
        await Promise.all([
          queryClient.invalidateQueries({ queryKey: ['units'] }),
          queryClient.invalidateQueries({ queryKey: ['governor'] }),
        ])
        onClose()
        void navigate('/governor/units')
      } else setError(problemOf(err, 'Could not send the unit back.').message)
    } catch {
      setError(NETWORK_PROBLEM)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      eyebrow="Send back to SME"
      title={`Send ${unit.code} back to ${unit.owner.name}`}
      description="The unit opens again for its SME, who is notified and emailed your note. They submit it again when done; you can freeze it only after that."
      footer={
        <div className="flex justify-end gap-2">
          <CancelButton onClick={onClose}>Cancel</CancelButton>
          <SubmitInDialog form="send-back-form" busy={busy} disabled={!note.trim()}>
            Send back
          </SubmitInDialog>
        </div>
      }
    >
      <form id="send-back-form" onSubmit={submit} className="space-y-4">
        <TextArea
          label="Note to the SME"
          value={note}
          required
          rows={3}
          maxLength={REASON_MAX}
          placeholder="e.g. recheck question 3 in every booklet"
          onChange={(e) => setNote(e.target.value)}
        />
        <FormError message={error} />
      </form>
    </Modal>
  )
}

// --- the page -------------------------------------------------------------------------------

function Header({
  marks,
  onFreeze,
  onSendBack,
}: {
  marks: UnitMarks
  onFreeze: () => void
  onSendBack: () => void
}) {
  const unit = marks.unit
  return (
    <GlassPanel as="section" aria-labelledby="unit-title" className="space-y-3 p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1
            id="unit-title"
            className="flex flex-wrap items-center gap-2 text-xl font-bold text-white"
          >
            {unitLabel(unit)}
            <Badge tone={UNIT_STATE[unit.state].tone}>
              {unit.state === 'frozen' ? 'Frozen and signed off' : 'Waiting for sign-off'}
            </Badge>
          </h1>
          <p className="text-xs text-gray-400">
            {unit.paper.title} · {unit.subject.name} · SME {unit.owner.name}
            {unit.submission &&
              ` · submitted by ${unit.submission.submitted_by.name} on ${new Date(unit.submission.submitted_at).toLocaleString()}`}
          </p>
          {marks.preview ? (
            <p className="text-xs text-amber-200">
              These are the marks as they will be frozen: nothing is saved until you freeze the
              unit.
            </p>
          ) : (
            unit.frozen && (
              <p className="text-xs text-emerald-200">
                Frozen and signed off by {unit.frozen.frozen_by.name} on{' '}
                {new Date(unit.frozen.frozen_at).toLocaleString()}. These marks are final.
              </p>
            )
          )}
        </div>
        {unit.state === 'submitted' && (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={onSendBack}
              className="inline-flex items-center gap-2 rounded-xl border border-amber-500/50 px-4 py-2.5 text-xs font-bold tracking-wider text-amber-200 uppercase hover:bg-amber-950/40"
            >
              <i className="fa-solid fa-rotate-left" aria-hidden="true" /> Send back to SME
            </button>
            <PrimaryButton onClick={onFreeze}>
              <i className="fa-solid fa-stamp" aria-hidden="true" /> Freeze and sign off
            </PrimaryButton>
          </div>
        )}
      </div>
    </GlassPanel>
  )
}

/**
 * The Governor's review of one unit (P40, D251): for a submitted unit the marks as the freeze
 * will keep them (a preview, nothing saved), for a frozen unit its frozen record. Summary,
 * students with their totals (a row expands to the AI and SME mark per question and the result
 * sheet PDFs), a filter by name or roll number and by outcome, 25 a page (in the address).
 * "Freeze and sign off" publishes the whole unit, final (D253); "Send back to SME" reopens it
 * with a note (D252). Never page images, answer text, remarks or tags.
 */
export default function UnitReviewPage() {
  const { unitId = '' } = useParams()
  const [params, setParams] = useSearchParams()
  const q = params.get('q') ?? ''
  const outcome = outcomeOf(params.get('outcome'))
  const page = pageOf(params.get('page'))
  const [text, setText] = useState(q)
  const marks = useUnitMarks(unitId, { q, outcome, page })
  const [dialog, setDialog] = useState<'freeze' | 'back' | null>(null)

  function update(change: { q?: string; outcome?: MarksOutcome | ''; page?: number }) {
    setParams(
      (old) => {
        const next = new URLSearchParams(old)
        for (const [key, value] of Object.entries(change)) {
          if (value === '' || value === 0 || value === undefined) next.delete(key)
          else next.set(key, key === 'page' ? String(Number(value) + 1) : String(value))
        }
        if (change.page === undefined) next.delete('page')
        return next
      },
      { replace: true },
    )
  }

  useEffect(() => {
    if (text.trim() === q.trim()) return
    const timer = setTimeout(() => update({ q: text.trim() }), 300)
    return () => clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `update` is rebuilt each render
  }, [text, q])

  const breadcrumb = (
    <nav aria-label="Breadcrumb" className="text-xs text-gray-400">
      <Link to="/governor/units" className="hover:text-white">
        Sign-off
      </Link>{' '}
      › <span className="text-gray-200">{marks.data?.unit.code ?? 'Unit'}</span>
    </nav>
  )

  if (marks.isError) {
    return (
      <div className="space-y-6">
        {breadcrumb}
        <EmptyState
          icon="fa-solid fa-layer-group"
          title="Unit not found"
          action={
            <Link to="/governor/units" className={link}>
              Back to Sign-off
            </Link>
          }
        >
          It is not waiting for your sign-off or frozen: it may have been sent back to its SME.
        </EmptyState>
      </div>
    )
  }
  const found = marks.data
  if (!found) return <p className="text-xs text-gray-400">Loading the unit…</p>

  const first = found.matching === 0 ? 0 : page * MARKS_PAGE_SIZE + 1
  const last = page * MARKS_PAGE_SIZE + found.rows.length
  const pages = Math.max(1, Math.ceil(found.matching / MARKS_PAGE_SIZE))

  return (
    <div className="space-y-6">
      {breadcrumb}
      <Header
        marks={found}
        onFreeze={() => setDialog('freeze')}
        onSendBack={() => setDialog('back')}
      />
      {dialog === 'freeze' && <FreezeDialog marks={found} onClose={() => setDialog(null)} />}
      {dialog === 'back' && <SendBackDialog unit={found.unit} onClose={() => setDialog(null)} />}

      <GlassPanel as="section" aria-labelledby="summary-title" className="space-y-3 p-6">
        <h2 id="summary-title" className={sectionTitle}>
          <i className="fa-solid fa-chart-simple text-purple-400" aria-hidden="true" /> Summary
        </h2>
        <SummaryFigures summary={found.summary} />
      </GlassPanel>

      <GlassPanel as="section" aria-labelledby="students-title" className="space-y-4 p-6">
        <div className="flex flex-col justify-between gap-3 md:flex-row md:items-end">
          <h2 id="students-title" className={sectionTitle}>
            <i className="fa-solid fa-users text-cyan-400" aria-hidden="true" /> Students
          </h2>
          <div className="grid gap-3 sm:grid-cols-2 md:w-[30rem]">
            <TextInput
              label="Search student name or roll no."
              type="search"
              value={text}
              maxLength={80}
              onChange={(e) => setText(e.target.value)}
            />
            <SelectInput
              label="Outcome"
              value={outcome}
              onChange={(e) => update({ outcome: outcomeOf(e.target.value) })}
            >
              <option value="">All outcomes</option>
              <option value="approved">{OUTCOMES.approved}</option>
              <option value="unmarked">{OUTCOMES.unmarked}</option>
            </SelectInput>
          </div>
        </div>
        {found.matching === 0 ? (
          <EmptyState
            icon="fa-solid fa-filter-circle-xmark"
            title="No student matches"
            action={
              <RowButton
                onClick={() => {
                  setText('')
                  update({ q: '', outcome: '' })
                }}
              >
                Clear the filter
              </RowButton>
            }
          />
        ) : (
          <Rows rows={found.rows} />
        )}
        {found.matching > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-gray-300">
            <span>
              Showing {first}–{last} of {found.matching} students
            </span>
            <div className="flex items-center gap-2">
              <RowButton disabled={page === 0} onClick={() => update({ page: page - 1 })}>
                Prev
              </RowButton>
              <span aria-live="polite">
                Page {page + 1} of {pages}
              </span>
              <RowButton disabled={page + 1 >= pages} onClick={() => update({ page: page + 1 })}>
                Next
              </RowButton>
            </div>
          </div>
        )}
      </GlassPanel>
    </div>
  )
}
