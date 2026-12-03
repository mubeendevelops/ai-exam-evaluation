import type { Page, Route } from '@playwright/test'

/**
 * The booklet pipeline as the browser tests see it, stubbed next to `FakeApi` (which answers
 * sign-in). One booklet is uploaded and then moves through the machine stages by the clock, as
 * the worker would; once scored it can be opened, its lines corrected and its answer re-scored,
 * and its answers approved, skipped, reopened and amended up to result sheet versions.
 * Follows docs/api/openapi.json. All names and text are invented.
 */
const STAGE_MS = 1200
const RESCORE_MS = 1500
const BOOKLET = '55555555-5555-4555-8555-555555555555'
const BLUEPRINT = '66666666-6666-4666-8666-666666666666'
const UNIT = '88888888-8888-4888-8888-888888888888'
const SUBJECT = '33333333-3333-4333-8333-333333333333'
const SME = { id: '99999999-9999-4999-8999-999999999999', name: 'Prof. Asha Rao' }
const KIRAN = { id: 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', name: 'Prof. Kiran Shah' }
const STUDENT = {
  id: '77777777-7777-4777-8777-777777777777',
  name: 'Test Student One',
  usn: 'TST001',
  class_section: 'A',
}

// A 1 x 1 PNG: the page images are only stretched boxes in these tests.
const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
  'base64',
)

const STAGES = ['uploaded', 'processing', 'reading', 'text_ready', 'segmented', 'scored'] as const

/** The student list's badge of a booklet status (P32). */
function rowStatus(status: string): string {
  if (status === 'scored') return 'ready'
  if (status === 'in_review') return 'in_review'
  if (['approved', 'amendment_in_progress', 'approved_amended'].includes(status)) return 'completed'
  return 'processing'
}
type Stage =
  (typeof STAGES)[number] | 'in_review' | 'approved' | 'amendment_in_progress' | 'approved_amended'

interface Decision {
  version: number
  status: 'suggested' | 'skipped' | 'approved'
  approval: null | {
    ai_mark: number
    teacher_mark: number
    overridden: boolean
    tags: string[]
    remarks: string
  }
  draft: null | { reason: string }
}

interface Sheet {
  version: number
  total: number
  note: string
}

interface Line {
  id: string
  box: number[]
  text: string
  score: number
  flagged: boolean
}

export class FakeBooklets {
  uploaded = false
  /** The unit of work the booklet belongs to (P26); made by the admin, or there already. */
  unitMade: boolean
  unitRequests: Record<string, unknown>[] = []
  /** Who owns the unit now (P27: the admin may transfer it). */
  owner = SME
  unitVersion = 1
  /** Who is looking: the SME sees only the units they own; the Governor the submitted and
   * frozen ones (P28). */
  viewer: 'admin' | 'sme' | 'governor' = 'sme'
  /** P28: open → submitted → (returned: open) → frozen. */
  unitState: 'open' | 'submitted' | 'frozen' = 'open'
  submission: Record<string, unknown> | null = null
  submits: Record<string, unknown>[] = []
  /** Delegation requests (P27), as `DelegationRequestOut` bodies. */
  requests: Record<string, unknown>[] = []
  transfers: Record<string, unknown>[] = []

  constructor(options: { unit?: boolean } = {}) {
    this.unitMade = options.unit ?? true
  }

  private requestOut(r: Record<string, unknown>) {
    const unit = this.unitOut()
    const suggested = [SME, KIRAN].find((s) => s.id === r.suggested_to)
    return {
      ...r,
      suggested: suggested ? { ...suggested, available: suggested.id !== this.owner.id } : null,
      unit: {
        id: unit.id,
        code: unit.code,
        paper_title: unit.paper.title,
        subject: unit.subject,
        year: unit.year,
        due_date: unit.due_date,
        owner: unit.owner,
        counts: unit.counts,
      },
    }
  }

  /** The booklet went through the machine long ago: it is scored. */
  processed() {
    this.uploaded = true
    this.since = Date.now() - 10 * 60_000
  }

  /** The admin has uploaded the booklet (the SME's tests start after that, P26). */
  startUploaded() {
    this.uploaded = true
    this.since = Date.now()
  }

  private unitOut() {
    const b = this.uploaded ? [this.bookletOut()] : []
    const count = (s: string[]) => b.filter((x) => s.includes(x.status)).length
    return {
      id: UNIT,
      code: 'U-0001',
      paper: {
        id: BLUEPRINT,
        version: 1,
        title: 'Mid-term Physics',
        exam_code: 'PHY-2026-MID',
        course_code: 'PHY-101',
        total_marks: 6,
      },
      subject: { id: SUBJECT, code: 'PHY-501', name: 'Physics' },
      year: '2024',
      owner: this.owner,
      due_date: '2030-01-31',
      state: this.unitState,
      submission: this.submission,
      frozen:
        this.unitState === 'frozen'
          ? { frozen_by: { id: 'g-1', name: 'Dr. Governor' }, frozen_at: '2026-10-28T12:00:00Z' }
          : null,
      created_at: '2026-10-28T08:00:00Z',
      version: this.unitVersion,
      pending_request: (() => {
        const r = this.requests.find((x) => x.state === 'pending')
        return r ? { id: r.id, requested_at: r.requested_at } : null
      })(),
      counts: {
        total: b.length,
        processing: count(['uploaded', 'processing', 'reading', 'text_ready', 'segmented']),
        needs_retake: 0,
        failed: 0,
        ready: count(['scored']),
        in_review: count(['in_review']),
        completed: count(['approved', 'amendment_in_progress', 'approved_amended']),
      },
    }
  }
  private since = 0
  private version = 4
  private locked = false
  private pendingUntil = 0
  private suggestion = { id: 'sg-1', mark: 1 }
  private rescored = false
  private final: Stage | null = null
  private sheets: Sheet[] = []
  private readonly decisions: Record<string, Decision> = {
    '1': { version: 2, status: 'suggested', approval: null, draft: null },
    '2': { version: 2, status: 'suggested', approval: null, draft: null },
  }
  /** Every body sent to a decision endpoint, as `"<verb> <label>"` with the body. */
  readonly decided: { call: string; body: Record<string, unknown> }[] = []
  readonly lines: Line[] = [
    {
      id: 'r1',
      box: [100, 120, 900, 180],
      text: 'Lenz law opposes the change',
      score: 0.9,
      flagged: false,
    },
    { id: 'r2', box: [100, 200, 900, 260], text: 'the emf is induced', score: 0.4, flagged: true },
    {
      id: 'r3',
      box: [100, 520, 900, 580],
      text: 'Resonance is when XL equals XC',
      score: 0.88,
      flagged: false,
    },
  ]
  edits: unknown[] = []
  uploadRequests = 0

  async install(page: Page) {
    // Routes registered later run first: this one answers its own paths and hands the rest
    // (sign-in, health, questions) to the FakeApi installed before it.
    await page.route('**/api/v1/**', (route) => this.handle(route))
  }

  /** Start with the booklet already scored, as if it had been uploaded earlier. */
  startScored() {
    this.uploaded = true
    this.since = Date.now() - 60_000
  }

  private stage(): Stage {
    if (this.final) return this.final
    if (this.locked) return 'in_review'
    const k = Math.min(STAGES.length - 1, Math.floor((Date.now() - this.since) / STAGE_MS))
    return STAGES[k] as Stage
  }

  private pending() {
    return Date.now() < this.pendingUntil
  }

  /** `UnitMarksOut` (P40): the booklet as the freeze would keep it. */
  private marksOut() {
    const reasons = (this.submission?.unmarked ?? []) as {
      booklet_id: string
      reason: string
      note?: string
    }[]
    const reason = reasons.find((u) => u.booklet_id === BOOKLET)
    const approved = !reason && Boolean(this.final?.startsWith('approved'))
    const total = approved ? this.total() : null
    const row = {
      booklet_id: BOOKLET,
      student_id: STUDENT.id,
      name: STUDENT.name,
      roll_number: STUDENT.usn,
      outcome: approved ? 'approved' : 'unmarked',
      reason: reason?.reason ?? null,
      note: reason?.note ?? '',
      total,
      max_marks: 6,
      percent: total === null ? null : Math.round((total / 6) * 1000) / 10,
      sheets: approved
        ? this.sheets.map((sh) => ({
            version: sh.version,
            total: sh.total,
            max_marks: 6,
            issued_at: '2026-10-28T09:00:00Z',
            pdf_url: `/api/v1/units/${UNIT}/booklets/${BOOKLET}/sheets/${sh.version}/pdf`,
          }))
        : [],
      answers: ['1', '2'].map((label) => ({
        slot_label: label,
        question_code: `Q-${label}`,
        max_marks: 3,
        ai_mark: label === '1' ? this.suggestion.mark : 1.5,
        sme_mark: approved ? this.mark(label) : null,
        counted: approved,
      })),
    }
    const percent = row.percent
    return {
      unit: this.unitOut(),
      preview: this.unitState === 'submitted',
      summary: {
        booklets: 1,
        marked: approved ? 1 : 0,
        unmarked: {
          absent: reason?.reason === 'absent' ? 1 : 0,
          unreadable: reason?.reason === 'unreadable' ? 1 : 0,
          other: reason?.reason === 'other' ? 1 : 0,
        },
        mean_percent: percent,
        pass_rate: percent === null ? null : percent >= 40 ? 100 : 0,
        pass_percent: 40,
        distribution: Array.from({ length: 10 }, (_, i) =>
          percent !== null && Math.min(9, Math.floor(percent / 10)) === i ? 1 : 0,
        ),
        answers_compared: approved ? 2 : 0,
        answers_changed: 0,
        changed_share: approved ? 0 : null,
      },
      rows: [row],
      matching: 1,
      offset: 0,
      limit: 25,
    }
  }

  private bookletOut() {
    const status = this.stage()
    const done = !['uploaded', 'processing', 'reading', 'text_ready'].includes(status)
    const cleaned =
      status === 'uploaded' ? 0 : done || status === 'reading' || status === 'text_ready' ? 2 : 1
    return {
      id: BOOKLET,
      status,
      student: { id: STUDENT.id, name: STUDENT.name, usn: STUDENT.usn },
      unit: { id: UNIT, code: 'U-0001' },
      unit_state: this.unitState,
      blueprint: { id: BLUEPRINT, version: 1, title: 'Mid-term Physics' },
      uploaded_by: '22222222-2222-4222-8222-222222222222',
      uploaded_at: '2026-10-06T08:00:00Z',
      version: this.version,
      page_count: status === 'uploaded' ? 0 : 2,
      pages_cleaned: cleaned,
      flagged_pages: [],
      pages_read: done || status === 'text_ready' ? 2 : 0,
      needs_text_pages: [],
      failure_reason: null,
      duplicate_of: [],
      row_status: rowStatus(status),
      answers:
        this.viewer === 'sme'
          ? {
              attempted: 2,
              approved: Object.values(this.decisions).filter((d) => d.status === 'approved').length,
            }
          : null,
      result: this.final?.startsWith('approved')
        ? {
            total: this.total(),
            max_marks: 6,
            sheet_version: this.sheets[this.sheets.length - 1]?.version ?? 1,
          }
        : null,
    }
  }

  private pageOut(number: number) {
    const read = !['uploaded', 'processing', 'reading'].includes(this.stage())
    return {
      number,
      cleaned: this.stage() !== 'uploaded',
      width: 1000,
      height: 1400,
      retake_reasons: [],
      use_anyway: false,
      sharpness: 200,
      glare_share: 0,
      rotation_degrees: 0,
      rotation_guessed: false,
      skew_degrees: 0,
      cropped: true,
      perspective_corrected: false,
      neighbour_removed: false,
      page_found: true,
      image_url: `/api/v1/booklets/${BOOKLET}/pages/${number}/image`,
      original_url: null,
      text_read: read,
      needs_text: false,
      ocr_failures: [],
      text_url: read ? `/api/v1/booklets/${BOOKLET}/pages/${number}/text` : null,
    }
  }

  private regionOut(l: Line) {
    return {
      id: l.id,
      kind: 'text_line',
      box: l.box,
      text: l.text,
      chosen: 0,
      content_class: 'cursive',
      line_score: l.score,
      flagged: l.flagged,
      struck_out: false,
      read_by: ['trocr'],
      parent_id: null,
      row: null,
      col: null,
      readings: [],
    }
  }

  private mark(label: string): number {
    const d = this.decisions[label] as Decision
    if (d.approval && !d.draft) return d.approval.teacher_mark
    if (label === '1') return this.rescored && !this.pending() ? 2.5 : this.suggestion.mark
    return 1.5
  }

  private total(): number {
    return this.mark('1') + this.mark('2')
  }

  private answer(label: string, id: string, pending: boolean) {
    const d = this.decisions[label] as Decision
    const mark = label === '1' ? (this.rescored && !pending ? 2.5 : this.suggestion.mark) : 1.5
    return {
      id,
      slot_label: label,
      status: d.status,
      version: d.version,
      rescore_pending: pending,
      attempted: true,
      max_marks: 3,
      question_id: `q-${label}`,
      question_code: `PHY-Q${label}`,
      suggestion: {
        id: `${id}-${mark}`,
        mark,
        mark_step: 0.5,
        flags: [],
        reasons: [],
        relevance: 0.8,
        created_at: '2026-10-06T08:05:00Z',
        criteria: [
          {
            criterion_id: 'c-1',
            criterion_version: 1,
            weight: 1.5,
            credit: 1,
            marks: 1.5,
            scorer: 'list-v1',
            flags: [],
            similarity: null,
            reason: 'Names the effect.',
            matched: ['opposes'],
            missing: [],
          },
        ],
      },
      approval: d.approval && {
        id: `rv-${id}`,
        ai_mark: d.approval.ai_mark,
        teacher_mark: d.approval.teacher_mark,
        overridden: d.approval.overridden,
        tags: d.approval.tags,
        remarks: d.approval.remarks,
        reviewer_id: '22222222-2222-4222-8222-222222222222',
        reviewed_at: '2026-10-06T08:30:00Z',
      },
      draft: d.draft && {
        amendment_id: 'am-1',
        reason: d.draft.reason,
        opened_by: '22222222-2222-4222-8222-222222222222',
        opened_at: '2026-10-06T09:30:00Z',
      },
    }
  }

  private review() {
    const pending = this.pending()
    const status = this.stage()
    const approved = status.startsWith('approved') || status === 'amendment_in_progress'
    const all = Object.values(this.decisions)
    return {
      booklet_id: BOOKLET,
      status,
      version: this.version,
      approved,
      amendment_in_progress: status === 'amendment_in_progress',
      lock: this.locked
        ? {
            holder_id: '22222222-2222-4222-8222-222222222222',
            holder_name: 'Dr. Admin',
            acquired_at: '2026-10-06T08:10:00Z',
            expires_at: '2026-10-06T08:25:00Z',
            mine: true,
          }
        : null,
      can_approve: !approved && all.every((d) => d.status === 'approved') && !pending,
      waiting: ['1', '2'],
      answers: [this.answer('1', 'a1', pending), this.answer('2', 'a2', false)],
      totals: {
        total: this.total(),
        max_marks: 6,
        slots: ['1', '2'].map((label) => ({
          section_label: 'A',
          slot_label: label,
          mark: this.mark(label),
          counted: true,
          outcome: 'counted',
        })),
      },
      sheets: this.sheets.map((sh) => ({
        id: `sheet-${sh.version}`,
        version: sh.version,
        total: sh.total,
        max_marks: 6,
        issued_by: '22222222-2222-4222-8222-222222222222',
        issued_at: '2026-10-06T09:00:00Z',
        note: sh.note,
        lines: [],
      })),
      rescoring: [],
      notices: [],
    }
  }

  /** The answer endpoints (approve, skip, reopen, withdraw); the review view comes back. */
  private decide(
    json: (status: number, data: unknown) => Promise<void>,
    label: string,
    verb: string,
    body: Record<string, unknown>,
  ) {
    const d = this.decisions[label] as Decision
    if (body.expected_version !== d.version) return json(409, { detail: 'The answer changed.' })
    this.decided.push({ call: `${verb} ${label}`, body })
    const amending = this.final === 'amendment_in_progress'
    const bookletApproved = this.final !== null
    d.version++
    if (verb === 'skip') d.status = 'skipped'
    if (verb === 'approve') {
      const ai = label === '1' ? this.suggestion.mark : 1.5
      const given = body.teacher_mark as number | null
      d.status = 'approved'
      d.approval = {
        ai_mark: ai,
        teacher_mark: given ?? ai,
        overridden: given !== null && given !== ai,
        tags: (body.tags as string[]) ?? [],
        remarks: (body.remarks as string) ?? '',
      }
      d.draft = null
      if (amending && Object.values(this.decisions).every((x) => !x.draft)) {
        this.final = 'approved_amended'
        this.sheets.push({
          version: this.sheets.length + 1,
          total: this.total(),
          note: 'Amended answers',
        })
      }
    }
    if (verb === 'reopen') {
      d.status = 'suggested'
      if (bookletApproved) {
        d.draft = { reason: (body.reason as string) ?? '' }
        this.final = 'amendment_in_progress'
      } else {
        d.approval = null
      }
    }
    if (verb === 'withdraw') {
      d.status = 'approved'
      d.draft = null
      this.final = 'approved'
    }
    this.version++
    return json(200, this.review())
  }

  private async handle(route: Route) {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname.replace('/api/v1', '')
    const method = request.method()
    const json = (status: number, data: unknown) =>
      route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(data) })
    const body =
      request.postData() && !path.endsWith('/booklets')
        ? JSON.parse(request.postData() as string)
        : undefined

    if (method === 'GET' && path === '/students') return json(200, [STUDENT])
    if (method === 'GET' && path === '/blueprints') {
      return json(200, [
        {
          id: BLUEPRINT,
          version: 1,
          title: 'Mid-term Physics',
          course_code: 'PHY-101',
          subject_id: '33333333-3333-4333-8333-333333333333',
          subject_name: 'Physics',
          total_marks: 6,
          duration_minutes: 60,
          section_count: 1,
          question_count: 2,
          unlinked_count: 0,
        },
      ])
    }
    if (method === 'GET' && path === `/blueprints/${BLUEPRINT}`) {
      return json(200, {
        id: BLUEPRINT,
        version: 1,
        title: 'Mid-term Physics',
        course_code: 'PHY-101',
        subject_id: '33333333-3333-4333-8333-333333333333',
        subject_name: 'Physics',
        total_marks: 6,
        duration_minutes: 60,
        section_count: 1,
        question_count: 2,
        unlinked_count: 0,
        document: {
          sections: [
            {
              label: 'A',
              items: [
                { type: 'question', label: '1', marks: 3, question_id: 'q-1' },
                { type: 'question', label: '2', marks: 3, question_id: 'q-2' },
              ],
            },
          ],
        },
      })
    }

    // --- units of work (P26) ---
    if (method === 'GET' && path === '/units') {
      const visible =
        this.unitMade &&
        (this.viewer === 'governor'
          ? this.unitState !== 'open'
          : this.viewer === 'admin' || this.owner.id === SME.id)
      return json(200, visible ? [this.unitOut()] : [])
    }
    // --- submit, return, freeze (P28) ---
    if (method === 'POST' && path === `/units/${UNIT}/submit`) {
      if (this.unitState !== 'open')
        return json(409, { detail: 'This unit has been submitted to your admin.' })
      this.submits.push(body)
      this.unitState = 'submitted'
      this.unitVersion++
      this.submission = {
        id: `sub-${this.submits.length}`,
        submitted_by: SME,
        submitted_at: '2026-10-28T10:00:00Z',
        unmarked: body.unmarked,
        returned_at: null,
        returned_by: null,
        returned_by_role: null,
        return_note: '',
      }
      return json(200, this.unitOut())
    }
    if (method === 'POST' && path === `/units/${UNIT}/return`) {
      if (this.unitState !== 'submitted')
        return json(409, { detail: 'Only a submitted unit can be returned or frozen.' })
      this.unitState = 'open'
      this.unitVersion++
      this.submission = {
        ...this.submission,
        returned_at: '2026-10-28T11:00:00Z',
        returned_by:
          this.viewer === 'governor'
            ? { id: 'g-1', name: 'Dr. Governor' }
            : { id: 'a-1', name: 'Admin' },
        returned_by_role: this.viewer === 'governor' ? 'governor' : 'admin',
        return_note: body.note,
      }
      return json(200, this.unitOut())
    }
    if (method === 'POST' && path === `/units/${UNIT}/freeze`) {
      if (this.unitState !== 'submitted')
        return json(409, { detail: 'Only a submitted unit can be returned or frozen.' })
      this.unitState = 'frozen'
      this.unitVersion++
      return json(200, this.unitOut())
    }
    // --- the Governor's review (P40): marks of a submitted or frozen unit, the sheet PDFs ---
    if (method === 'GET' && path === `/units/${UNIT}/marks`) {
      if (this.viewer !== 'governor') return json(403, { detail: 'Your role cannot do this.' })
      if (this.unitState === 'open') return json(404, { detail: 'Not found.' })
      return json(200, this.marksOut())
    }
    if (method === 'GET' && path.startsWith(`/units/${UNIT}/booklets/${BOOKLET}/sheets/`)) {
      if (this.viewer !== 'governor' || this.unitState === 'open')
        return json(404, { detail: 'Not found.' })
      return route.fulfill({ status: 200, contentType: 'application/pdf', body: '%PDF-1.7 fake' })
    }
    // --- transfers and the delegation inbox (P27) ---
    if (method === 'POST' && path === `/units/${UNIT}/delegation-requests`) {
      if (this.requests.some((r) => r.state === 'pending'))
        return json(409, { detail: 'A request to move this unit is waiting already.' })
      const made = {
        id: `req-${this.requests.length + 1}`,
        requested_by: SME,
        reason: body.reason,
        requested_at: '2026-10-28T10:00:00Z',
        state: 'pending',
        closed_at: null,
        note: '',
        suggested_to: body.suggested_to ?? null,
      }
      this.requests.push(made)
      return json(201, this.requestOut(made))
    }
    if (method === 'GET' && path === '/delegation-requests') {
      const state = url.searchParams.get('state')
      return json(
        200,
        this.requests
          .filter((r) => !state || r.state === state)
          .map((r) => this.requestOut(r))
          .reverse(),
      )
    }
    const closing = /^\/delegation-requests\/([^/]+)\/(decline|withdraw)$/.exec(path)
    if (method === 'POST' && closing) {
      const found = this.requests.find((r) => r.id === closing[1])
      if (!found) return json(404, { detail: 'Not found.' })
      if (found.state !== 'pending')
        return json(409, { detail: 'This request has been answered already.' })
      found.state = closing[2] === 'decline' ? 'declined' : 'withdrawn'
      found.closed_at = '2026-10-28T11:00:00Z'
      if (closing[2] === 'decline') found.note = body.note
      return json(200, this.requestOut(found))
    }
    if (method === 'POST' && path === `/units/${UNIT}/transfer`) {
      const target = [SME, KIRAN].find((s) => s.id === body.owner_id)
      if (!target || target.id === this.owner.id || !String(body.reason ?? '').trim())
        return json(422, { detail: "Choose an active SME who has this paper's subject." })
      if (body.expected_version !== undefined && body.expected_version !== this.unitVersion)
        return json(409, { detail: 'The unit changed since it was loaded: reload it.' })
      this.transfers.push(body)
      this.owner = target
      this.unitVersion++
      for (const r of this.requests) if (r.state === 'pending') r.state = 'done'
      return json(200, this.unitOut())
    }
    if (method === 'GET' && path === '/units/papers') {
      const { paper, subject } = this.unitOut()
      return json(200, [{ ...paper, subject }])
    }
    if (method === 'GET' && path === '/units/smes') {
      return json(200, [
        { ...SME, email: 'asha@synthetic.test' },
        { ...KIRAN, email: 'kiran@synthetic.test' },
      ])
    }
    if (method === 'POST' && path === '/units') {
      this.unitRequests.push(body)
      this.unitMade = true
      return json(201, this.unitOut())
    }
    if (method === 'GET' && path === `/units/${UNIT}/delegates`) {
      return json(
        200,
        [SME, KIRAN].filter((s) => s.id !== this.owner.id),
      )
    }
    if (method === 'GET' && path === `/units/${UNIT}`) {
      const q = (url.searchParams.get('q') ?? '').toLowerCase()
      const statuses = url.searchParams.getAll('status')
      const b = (this.uploaded ? [this.bookletOut()] : []).filter(
        (x) =>
          (!q ||
            x.student.name.toLowerCase().includes(q) ||
            x.student.usn.toLowerCase().startsWith(q)) &&
          (statuses.length === 0 || statuses.includes(x.row_status)),
      )
      return json(200, {
        ...this.unitOut(),
        booklets: b,
        matching: b.length,
        waiting: 0,
        max_waiting: 5,
        max_files: 20,
      })
    }
    if (method === 'POST' && path === `/units/${UNIT}/booklets`) {
      this.uploadRequests++
      const names = [...(request.postData() ?? '').matchAll(/filename="([^"]+)"/g)].map(
        (m) => m[1] ?? '',
      )
      const files = names.map((name) => {
        const usn = name.replace(/\.pdf$/i, '').toUpperCase()
        const known = usn === STUDENT.usn && !this.uploaded
        if (known) this.startUploaded()
        return {
          name,
          outcome: known ? 'queued' : 'refused',
          problem: known ? null : 'unknown_usn',
          message: known
            ? null
            : 'No student with this roll number: add or correct it in Students.',
          usn,
          student_id: known ? STUDENT.id : null,
          booklet_id: known ? BOOKLET : null,
        }
      })
      const queued = files.filter((f) => f.outcome === 'queued').length
      return json(200, { files, queued, refused: files.length - queued, not_queued: 0 })
    }
    if (method === 'GET' && path === '/booklets') {
      const items = this.uploaded ? [this.bookletOut()] : []
      return json(200, {
        items,
        total: items.length,
        limit: 100,
        offset: 0,
        waiting: items.filter((b) => ['uploaded', 'processing', 'reading'].includes(b.status))
          .length,
        max_waiting: 5,
      })
    }
    if (!path.startsWith(`/booklets/${BOOKLET}`)) return route.fallback()

    const rest = path.slice(`/booklets/${BOOKLET}`.length)
    if (method === 'GET' && rest === '') {
      return json(200, { ...this.bookletOut(), pages: [this.pageOut(1), this.pageOut(2)] })
    }
    if (method === 'GET' && /^\/pages\/\d\/image$/.test(rest)) {
      return route.fulfill({ status: 200, contentType: 'image/png', body: PNG })
    }
    if (method === 'GET' && rest === '/pages/1/text') {
      return json(200, {
        number: 1,
        text_read: true,
        needs_text: false,
        ocr_failures: [],
        regions: this.lines.map((l) => this.regionOut(l)),
      })
    }
    if (method === 'GET' && rest === '/pages/2/text') {
      return json(200, {
        number: 2,
        text_read: true,
        needs_text: false,
        ocr_failures: [],
        regions: [],
      })
    }
    if (method === 'POST' && rest === '/lock') {
      if (['uploaded', 'processing', 'reading', 'text_ready', 'segmented'].includes(this.stage()))
        return json(409, { detail: 'Not ready.' })
      if (!this.locked) this.version++
      this.locked = true
      return json(200, this.review())
    }
    if (method === 'DELETE' && rest === '/lock') {
      return route.fulfill({ status: 204 })
    }
    if (method === 'GET' && rest === '/review') return json(200, this.review())
    const answerCall = /^\/answers\/a([12])\/(approve|skip|reopen|withdraw)$/.exec(rest)
    if (method === 'POST' && answerCall) {
      return this.decide(json, answerCall[1] as string, answerCall[2] as string, body)
    }
    if (method === 'POST' && rest === '/approve') {
      if (body.expected_version !== this.version)
        return json(409, { detail: 'The booklet changed.' })
      const open = Object.values(this.decisions).some((d) => d.status !== 'approved')
      if (open) return json(409, { detail: 'Every answer must be approved first.' })
      this.final = 'approved'
      this.sheets.push({ version: 1, total: this.total(), note: '' })
      this.version++
      return json(200, this.review())
    }
    if (method === 'GET' && /^\/answers\/a[12]\/diagram-comparisons$/.test(rest)) {
      return json(200, [])
    }
    if (method === 'GET' && rest === '/segments') {
      const seg = (id: string, position: number, label: string, regions: string[]) => ({
        id,
        slot_label: label,
        proposed_label: null,
        position,
        source: 'rule',
        flags: [],
        match_score: null,
        region_ids: regions,
        page_ids: [],
      })
      return json(200, {
        booklet_version: this.version,
        segments: [seg('s1', 0, '1', ['r1', 'r2']), seg('s2', 1, '2', ['r3'])],
        rescoring: [],
        emptied: [],
      })
    }
    if (method === 'GET' && rest === '/diagrams') return json(200, [])
    if (method === 'POST' && rest === '/regions/r2') {
      if (body.expected_version !== this.version)
        return json(409, { detail: 'The booklet changed.' })
      this.edits.push(body)
      const line = this.lines[1] as Line
      if (typeof body.text === 'string') {
        line.text = body.text
        line.flagged = false
        line.score = 1
      }
      this.version++
      this.rescored = true
      this.pendingUntil = Date.now() + RESCORE_MS
      return json(200, {
        booklet_version: this.version,
        region: this.regionOut(line),
        rescoring: ['a1'],
      })
    }
    return json(599, { detail: `fake booklets has no ${method} ${path}` })
  }
}
