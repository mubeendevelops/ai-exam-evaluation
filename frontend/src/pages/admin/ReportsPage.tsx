import { useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import { NETWORK_PROBLEM, problemOf } from '../../api/errors'
import { PageBanner } from '../../components/app/PageBanner'
import {
  NAME_MAX,
  NOTE_MAX,
  PURPOSE_LABEL,
  REPORT_STATE,
  dayOf,
  statusLine,
  useReportRequests,
  type ReportRequest,
  type ReportState,
} from '../../components/app/reportRequests'
import { FormError } from '../../components/public/fields'
import { SelectInput, TextArea, TextInput } from '../../components/schema/controls'
import { Badge, EmptyState, GlassPanel, Modal, useToast } from '../../components/ui'
import { CancelButton, RowButton, SubmitInDialog, sectionTitle } from './controls'

type Dialog = { kind: 'initiate' | 'decline'; request: ReportRequest } | null

function AnswerDialog({
  kind,
  request,
  onClose,
}: {
  kind: 'initiate' | 'decline'
  request: ReportRequest
  onClose: () => void
}) {
  const toast = useToast()
  const queryClient = useQueryClient()
  const [name, setName] = useState('')
  const [role, setRole] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const ready = kind === 'initiate' ? Boolean(name.trim()) : Boolean(note.trim())
  const formId = `${kind}-form`

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!ready || busy) return
    setBusy(true)
    setError(null)
    const path = { params: { path: { report_request_id: request.id } } }
    try {
      const { data, error: err } =
        kind === 'initiate'
          ? await api.POST('/api/v1/report-requests/{report_request_id}/initiate', {
              ...path,
              body: {
                passed_to_name: name.trim(),
                passed_to_role: role.trim() || null,
                expected_version: request.version,
              },
            })
          : await api.POST('/api/v1/report-requests/{report_request_id}/decline', {
              ...path,
              body: { note: note.trim(), expected_version: request.version },
            })
      if (data) {
        toast.show(
          kind === 'initiate'
            ? `“${request.title}” marked initiated; the Governor was notified.`
            : `“${request.title}” declined; the Governor was notified.`,
        )
        await queryClient.invalidateQueries({ queryKey: ['report-requests'] })
        onClose()
      } else setError(problemOf(err, 'Could not answer the request.').message)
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
      eyebrow="Report requests"
      title={
        kind === 'initiate' ? `Mark “${request.title}” initiated` : `Decline “${request.title}”`
      }
      description={
        kind === 'initiate'
          ? 'Record who you passed the filing to (for example the NAAC coordinator). The Governor sees the name and role.'
          : 'The Governor sees your note in their list (it is not emailed).'
      }
      footer={
        <div className="flex justify-end gap-2">
          <CancelButton onClick={onClose}>Cancel</CancelButton>
          <SubmitInDialog form={formId} busy={busy} disabled={!ready}>
            {kind === 'initiate' ? 'Mark initiated' : 'Decline request'}
          </SubmitInDialog>
        </div>
      }
    >
      <form id={formId} onSubmit={submit} className="space-y-4">
        {kind === 'initiate' ? (
          <>
            <TextInput
              label="Passed to (name)"
              value={name}
              required
              maxLength={NAME_MAX}
              onChange={(e) => setName(e.target.value)}
            />
            <TextInput
              label="Their role (optional)"
              value={role}
              maxLength={NAME_MAX}
              placeholder="e.g. NAAC coordinator"
              onChange={(e) => setRole(e.target.value)}
            />
          </>
        ) : (
          <TextArea
            label="Note to the Governor"
            value={note}
            required
            rows={3}
            maxLength={NOTE_MAX}
            onChange={(e) => setNote(e.target.value)}
          />
        )}
        <FormError message={error} />
      </form>
    </Modal>
  )
}

/**
 * `/admin/reports` (Audit & External Reports; P43, D255): the Governor's report requests, the
 * waiting ones first. The admin files a report offline and records who it was passed to, or
 * declines it with a note. Generating reports comes later (Stage I, D168).
 */
export default function ReportsPage() {
  const [state, setState] = useState<ReportState | ''>('')
  const requests = useReportRequests(state || undefined)
  const [dialog, setDialog] = useState<Dialog>(null)

  return (
    <div className="space-y-6">
      <PageBanner
        icon="fa-solid fa-file-circle-check"
        iconTone="text-indigo-400"
        title="Audit & External Reports"
        description="The Governor's requests for reports to external bodies. You file them offline and record who you passed each one to."
      />
      <GlassPanel as="section" aria-labelledby="report-inbox-title" className="space-y-4 p-6">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="report-inbox-title" className={sectionTitle}>
            <i className="fa-solid fa-inbox text-cyan-400" aria-hidden="true" /> Report requests
          </h2>
          <div className="w-48">
            <SelectInput
              label="Show"
              value={state}
              onChange={(e) => setState(e.target.value as ReportState | '')}
            >
              <option value="">All requests</option>
              <option value="requested">Waiting</option>
              <option value="initiated">Initiated</option>
              <option value="declined">Declined</option>
              <option value="withdrawn">Withdrawn</option>
            </SelectInput>
          </div>
        </div>
        {requests.isPending && <p className="text-xs text-gray-400">Loading requests…</p>}
        {requests.isError && <FormError message="Could not load the requests. Reload the page." />}
        {requests.data?.length === 0 && (
          <EmptyState icon="fa-solid fa-file-circle-check" title="No report requests">
            When the Governor asks for a report, it appears here.
          </EmptyState>
        )}
        <ul className="space-y-3">
          {requests.data?.map((r) => {
            const tone = REPORT_STATE[r.state]
            return (
              <li
                key={r.id}
                aria-label={`Request ${r.title}`}
                className="space-y-2 rounded-xl border border-gray-800 bg-gray-900/60 p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-sm font-semibold text-white">
                    {r.title}{' '}
                    <span className="font-normal text-gray-400">· {PURPOSE_LABEL[r.purpose]}</span>
                  </p>
                  <Badge tone={tone.tone}>{tone.label}</Badge>
                </div>
                <p className="text-xs text-gray-400">
                  Asked by {r.requested_by.name} on {dayOf(r.requested_at)} · period{' '}
                  {dayOf(r.period_from)} – {dayOf(r.period_to)}
                  {r.needed_by ? ` · needed by ${dayOf(r.needed_by)}` : ''}
                </p>
                <p className="text-xs whitespace-pre-line text-gray-200">{r.scope}</p>
                {r.note && (
                  <p className="text-xs whitespace-pre-line text-gray-300">
                    The Governor&apos;s note: {r.note}
                  </p>
                )}
                {r.state !== 'requested' && (
                  <p className="text-xs font-semibold text-cyan-200">{statusLine(r)}</p>
                )}
                {r.decline_note && (
                  <p className="text-xs text-red-300">Your note: {r.decline_note}</p>
                )}
                {r.state === 'requested' && (
                  <div className="flex gap-2">
                    <RowButton onClick={() => setDialog({ kind: 'initiate', request: r })}>
                      Mark initiated
                    </RowButton>
                    <RowButton onClick={() => setDialog({ kind: 'decline', request: r })}>
                      Decline
                    </RowButton>
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      </GlassPanel>
      {dialog && (
        <AnswerDialog kind={dialog.kind} request={dialog.request} onClose={() => setDialog(null)} />
      )}
    </div>
  )
}
