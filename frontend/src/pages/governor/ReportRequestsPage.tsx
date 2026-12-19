import { useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import { NETWORK_PROBLEM, problemOf } from '../../api/errors'
import { PageBanner } from '../../components/app/PageBanner'
import {
  NOTE_MAX,
  PURPOSE_LABEL,
  REPORT_STATE,
  SCOPE_MAX,
  TITLE_MAX,
  dayOf,
  statusLine,
  useReportRequests,
  type ReportPurpose,
  type ReportRequest,
} from '../../components/app/reportRequests'
import { FormError } from '../../components/public/fields'
import { SelectInput, TextArea, TextInput } from '../../components/schema/controls'
import { Badge, EmptyState, GlassPanel, Modal, useToast } from '../../components/ui'
import {
  CancelButton,
  ConfirmDialog,
  PrimaryButton,
  RowButton,
  SubmitInDialog,
  sectionTitle,
} from '../admin/controls'

function NewRequestDialog({ onClose }: { onClose: () => void }) {
  const toast = useToast()
  const queryClient = useQueryClient()
  const [title, setTitle] = useState('')
  const [purpose, setPurpose] = useState<ReportPurpose>('naac')
  const [scope, setScope] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [neededBy, setNeededBy] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const periodWrong = Boolean(from && to && from > to)
  const ready = Boolean(title.trim() && scope.trim() && from && to && !periodWrong)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!ready || busy) return
    setBusy(true)
    setError(null)
    try {
      const { data, error: err } = await api.POST('/api/v1/report-requests', {
        body: {
          title: title.trim(),
          purpose,
          scope: scope.trim(),
          period_from: from,
          period_to: to,
          needed_by: neededBy || null,
          note: note.trim(),
        },
      })
      if (data) {
        toast.show('Request sent: the admin was notified and emailed.')
        await Promise.all([
          queryClient.invalidateQueries({ queryKey: ['report-requests'] }),
          queryClient.invalidateQueries({ queryKey: ['governor'] }),
        ])
        onClose()
      } else setError(problemOf(err, 'Could not send the request.').message)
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
      eyebrow="Report Requests"
      title="Ask the admin for a report"
      description="The admin files it offline and records who it was passed to. Do not name students here."
      footer={
        <div className="flex justify-end gap-2">
          <CancelButton onClick={onClose}>Cancel</CancelButton>
          <SubmitInDialog form="report-request-form" busy={busy} disabled={!ready}>
            Send request
          </SubmitInDialog>
        </div>
      }
    >
      <form id="report-request-form" onSubmit={submit} className="space-y-4">
        <TextInput
          label="Title"
          value={title}
          required
          maxLength={TITLE_MAX}
          placeholder="e.g. NAAC criterion 2 results, 2025-26"
          onChange={(e) => setTitle(e.target.value)}
        />
        <SelectInput
          label="For"
          value={purpose}
          onChange={(e) => setPurpose(e.target.value as ReportPurpose)}
        >
          {(Object.keys(PURPOSE_LABEL) as ReportPurpose[]).map((p) => (
            <option key={p} value={p}>
              {PURPOSE_LABEL[p]}
            </option>
          ))}
        </SelectInput>
        <TextArea
          label="What it should cover"
          value={scope}
          required
          rows={3}
          maxLength={SCOPE_MAX}
          placeholder="Subjects, exams, years"
          onChange={(e) => setScope(e.target.value)}
        />
        <div className="grid gap-4 sm:grid-cols-3">
          <TextInput
            label="Period from"
            type="date"
            value={from}
            required
            onChange={(e) => setFrom(e.target.value)}
          />
          <TextInput
            label="Period to"
            type="date"
            value={to}
            required
            onChange={(e) => setTo(e.target.value)}
          />
          <TextInput
            label="Needed by (optional)"
            type="date"
            value={neededBy}
            onChange={(e) => setNeededBy(e.target.value)}
          />
        </div>
        {periodWrong && <FormError message="The period ends before it starts." />}
        <TextArea
          label="Note to the admin (optional)"
          value={note}
          rows={2}
          maxLength={NOTE_MAX}
          onChange={(e) => setNote(e.target.value)}
        />
        <FormError message={error} />
      </form>
    </Modal>
  )
}

function RequestCard({
  request: r,
  onWithdraw,
}: {
  request: ReportRequest
  onWithdraw: (r: ReportRequest) => void
}) {
  const state = REPORT_STATE[r.state]
  return (
    <li
      aria-label={`Request ${r.title}`}
      className="space-y-2 rounded-xl border border-gray-800 bg-gray-900/60 p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-semibold text-white">
          {r.title} <span className="font-normal text-gray-400">· {PURPOSE_LABEL[r.purpose]}</span>
        </p>
        <Badge tone={state.tone}>{state.label}</Badge>
      </div>
      <p className="text-xs text-gray-400">
        Period {dayOf(r.period_from)} – {dayOf(r.period_to)}
        {r.needed_by ? ` · needed by ${dayOf(r.needed_by)}` : ''} · asked {dayOf(r.requested_at)}
      </p>
      <p className="text-xs whitespace-pre-line text-gray-200">{r.scope}</p>
      <p className="text-xs font-semibold text-cyan-200">{statusLine(r)}</p>
      {r.decline_note && (
        <p className="text-xs whitespace-pre-line text-red-300">
          The admin&apos;s note: {r.decline_note}
        </p>
      )}
      {r.state === 'requested' && <RowButton onClick={() => onWithdraw(r)}>Withdraw</RowButton>}
    </li>
  )
}

/**
 * `/governor/reports` (P43, D255): the Governor's report requests and their status ("Initiated,
 * passed to X (role) on date"), a New request dialog, and Withdraw while a request waits.
 */
export default function ReportRequestsPage() {
  const requests = useReportRequests()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [asking, setAsking] = useState(false)
  const [withdrawing, setWithdrawing] = useState<ReportRequest | null>(null)

  async function withdraw(r: ReportRequest) {
    setWithdrawing(null)
    try {
      const { data, error } = await api.POST(
        '/api/v1/report-requests/{report_request_id}/withdraw',
        {
          params: { path: { report_request_id: r.id } },
          body: { expected_version: r.version },
        },
      )
      if (data) toast.show(`“${r.title}” withdrawn.`)
      else toast.show(problemOf(error, 'Could not withdraw the request.').message, 'red')
    } catch {
      toast.show(NETWORK_PROBLEM, 'red')
    }
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['report-requests'] }),
      queryClient.invalidateQueries({ queryKey: ['governor'] }),
    ])
  }

  return (
    <div className="space-y-6">
      <PageBanner
        icon="fa-solid fa-file-signature"
        iconTone="text-emerald-400"
        title="Report Requests"
        description="Ask the admin to file a report (NAAC, NIRF, university) and follow it."
      />
      <GlassPanel as="section" aria-labelledby="requests-title" className="space-y-4 p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="requests-title" className={sectionTitle}>
            <i className="fa-solid fa-list-check text-cyan-400" aria-hidden="true" /> Your requests
          </h2>
          <PrimaryButton onClick={() => setAsking(true)}>
            <i className="fa-solid fa-plus" aria-hidden="true" /> New request
          </PrimaryButton>
        </div>
        {requests.isPending && <p className="text-xs text-gray-400">Loading requests…</p>}
        {requests.isError && <FormError message="Could not load the requests. Reload the page." />}
        {requests.data?.length === 0 && (
          <EmptyState icon="fa-solid fa-file-signature" title="No report requests yet">
            Ask the admin for a report with New request; its status shows here.
          </EmptyState>
        )}
        <ul className="space-y-3">
          {requests.data?.map((r) => (
            <RequestCard key={r.id} request={r} onWithdraw={setWithdrawing} />
          ))}
        </ul>
      </GlassPanel>
      {asking && <NewRequestDialog onClose={() => setAsking(false)} />}
      <ConfirmDialog
        open={withdrawing !== null}
        title="Withdraw this request?"
        confirmLabel="Withdraw"
        onConfirm={() => withdrawing && void withdraw(withdrawing)}
        onClose={() => setWithdrawing(null)}
      >
        {`The admin will see “${withdrawing?.title ?? ''}” as withdrawn and will not file it.`}
      </ConfirmDialog>
    </div>
  )
}
