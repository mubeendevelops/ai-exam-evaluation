import { useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent, type ReactNode } from 'react'
import { useSearchParams } from 'react-router'
import { api } from '../../api/client'
import { NETWORK_PROBLEM, problemOf } from '../../api/errors'
import { PageBanner } from '../../components/app/PageBanner'
import { FormError } from '../../components/public/fields'
import { SelectInput, TextInput } from '../../components/schema/controls'
import { Badge, EmptyState, GlassPanel, useToast } from '../../components/ui'
import { PrimaryButton, RowButton, sectionTitle } from '../admin/controls'
import {
  useAgreement,
  useAnalyticsOptions,
  useGroups,
  usePassPercent,
  useQuestionAnalysis,
  useTrend,
  type AnalyticsFilter,
  type Group,
  type GroupBy,
  type GroupsOut,
  percentText,
} from './data'

/* Chart colours (the dataviz reference palette, dark steps, validated on the app's #111827
 * surface): one hue for the distribution (magnitude), two categorical slots for the trend. */
const SERIES_MEAN = '#338ced'
const SERIES_PASS = '#e76624'
const BAND_LABELS = Array.from({ length: 10 }, (_, i) => `${i * 10}–${i * 10 + 10} %`)

const th = 'px-2 py-2 font-semibold text-gray-400'
const td = 'px-2 py-2 text-gray-200'

/** Ten bars, one per 10-point band; the label lists every count (the table view of it). */
export function DistributionBars({ counts, label }: { counts: number[]; label: string }) {
  const max = Math.max(1, ...counts)
  const width = 6
  const gap = 2
  const height = 24
  const text = counts.map((n, i) => `${BAND_LABELS[i]}: ${n}`).join(', ')
  return (
    <svg
      role="img"
      aria-label={`${label}: ${text}`}
      width={counts.length * (width + gap) - gap}
      height={height}
      className="block"
    >
      <line
        x1={0}
        x2={counts.length * (width + gap)}
        y1={height - 0.5}
        y2={height - 0.5}
        stroke="#374151"
        strokeWidth={1}
      />
      {counts.map((n, i) => {
        const h = n === 0 ? 0 : Math.max(2, (n / max) * (height - 2))
        return (
          <g key={i}>
            <rect x={i * (width + gap)} y={0} width={width} height={height} fill="transparent">
              <title>{`${BAND_LABELS[i]}: ${n} booklet${n === 1 ? '' : 's'}`}</title>
            </rect>
            {h > 0 && (
              <rect
                x={i * (width + gap)}
                y={height - h}
                width={width}
                height={h}
                rx={1.5}
                fill={SERIES_MEAN}
                pointerEvents="none"
              />
            )}
          </g>
        )
      })}
    </svg>
  )
}

function SmallGroup() {
  return (
    <Badge tone="amber">
      <span title="Fewer than 5: the figures say little">Small group</span>
    </Badge>
  )
}

function Section({
  title,
  icon,
  children,
  label,
}: {
  title: string
  icon: string
  children: ReactNode
  label?: string
}) {
  return (
    <GlassPanel as="section" aria-label={label ?? title} className="space-y-3 p-6">
      <h2 className={sectionTitle}>
        <i className={icon} aria-hidden="true" /> {title}
      </h2>
      {children}
    </GlassPanel>
  )
}

const GROUP_TITLE: Record<GroupBy, string> = {
  subject: 'By subject',
  paper: 'By paper',
  year: 'By year',
}

const GROUP_HEAD: Record<GroupBy, string> = { subject: 'Subject', paper: 'Paper', year: 'Year' }

function GroupTable({
  by,
  filter,
  onQuestions,
}: {
  by: GroupBy
  filter: AnalyticsFilter
  onQuestions?: (paperId: string) => void
}) {
  const groups = useGroups(by, filter)
  return (
    <Section title={GROUP_TITLE[by]} icon="fa-solid fa-table text-cyan-400">
      {groups.isPending && <p className="text-xs text-gray-400">Loading…</p>}
      {groups.isError && <FormError message="Could not load these figures." />}
      {groups.data && groups.data.groups.length === 0 && (
        <p className="text-xs text-gray-400">No frozen booklet matches the filters.</p>
      )}
      {groups.data && groups.data.groups.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs" aria-label={GROUP_TITLE[by]}>
            <thead>
              <tr className="border-b border-gray-800">
                <th className={th}>{GROUP_HEAD[by]}</th>
                <th className={th}>Marked</th>
                <th className={th}>Not marked</th>
                <th className={th}>Mean</th>
                <th className={th}>Median</th>
                <th className={th}>Lowest</th>
                <th className={th}>Highest</th>
                <th className={th}>Pass rate</th>
                <th className={th}>Distribution</th>
                {onQuestions && (
                  <th className={th}>
                    <span className="sr-only">Actions</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800">
              {groups.data.groups.map((g) => (
                <GroupRow key={g.key} g={g} by={by} onQuestions={onQuestions} />
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-[11px] text-gray-500">
            Pass rate at {groups.data.pass_percent} % or more. Booklets not marked (absent,
            unreadable, other) are left out of every figure.
          </p>
        </div>
      )}
    </Section>
  )
}

function GroupRow({
  g,
  by,
  onQuestions,
}: {
  g: Group
  by: GroupBy
  onQuestions?: (paperId: string) => void
}) {
  const name = by === 'paper' ? `${g.code || 'No exam code'} — ${g.label}` : g.label
  return (
    <tr>
      <td className={td}>
        <span className="font-semibold text-white">{name}</span>
        {by === 'subject' && g.code && <span className="text-gray-500"> · {g.code}</span>}{' '}
        {g.small_group && <SmallGroup />}
      </td>
      <td className={td}>{g.marked}</td>
      <td className={td}>{g.unmarked}</td>
      <td className={td}>{percentText(g.mean_percent)}</td>
      <td className={td}>{percentText(g.median_percent)}</td>
      <td className={td}>{percentText(g.lowest_percent)}</td>
      <td className={td}>{percentText(g.highest_percent)}</td>
      <td className={td}>{percentText(g.pass_rate)}</td>
      <td className={td}>
        <DistributionBars counts={g.distribution} label={`Distribution of ${name}`} />
      </td>
      {onQuestions && (
        <td className={td}>
          <RowButton onClick={() => onQuestions(g.key)} aria-label={`Questions of ${name}`}>
            Questions
          </RowButton>
        </td>
      )}
    </tr>
  )
}

/* --- trend chart ------------------------------------------------------------------------- */

const CHART = { width: 560, height: 220, left: 40, right: 96, top: 16, bottom: 32 }

function y(value: number): number {
  const inner = CHART.height - CHART.top - CHART.bottom
  return CHART.top + inner - (value / 100) * inner
}

function TrendChart({ found }: { found: GroupsOut }) {
  const years = found.groups
  const inner = CHART.width - CHART.left - CHART.right
  const x = (i: number) =>
    CHART.left + (years.length === 1 ? inner / 2 : (i / (years.length - 1)) * inner)
  const series = [
    { name: 'Mean', color: SERIES_MEAN, value: (g: Group) => g.mean_percent },
    { name: 'Pass rate', color: SERIES_PASS, value: (g: Group) => g.pass_rate },
  ]
  return (
    <figure className="space-y-2">
      <figcaption className="flex flex-wrap gap-4 text-xs text-gray-300" aria-label="Legend">
        {series.map((s) => (
          <span key={s.name} className="flex items-center gap-1.5">
            <span className="inline-block h-0.5 w-4" style={{ backgroundColor: s.color }} />
            {s.name}
          </span>
        ))}
      </figcaption>
      <svg
        role="img"
        aria-label={`Trend across years: ${years
          .map(
            (g) =>
              `${g.key} mean ${percentText(g.mean_percent)}, pass rate ${percentText(g.pass_rate)}`,
          )
          .join('; ')}`}
        viewBox={`0 0 ${CHART.width} ${CHART.height}`}
        className="w-full max-w-2xl"
      >
        {[0, 25, 50, 75, 100].map((v) => (
          <g key={v}>
            <line
              x1={CHART.left}
              x2={CHART.width - CHART.right}
              y1={y(v)}
              y2={y(v)}
              stroke="#1f2937"
              strokeWidth={1}
            />
            <text x={CHART.left - 6} y={y(v) + 3} textAnchor="end" fontSize={10} fill="#9ca3af">
              {v}
            </text>
          </g>
        ))}
        {years.map((g, i) => (
          <text
            key={g.key}
            x={x(i)}
            y={CHART.height - 10}
            textAnchor="middle"
            fontSize={10}
            fill="#9ca3af"
          >
            {g.key}
          </text>
        ))}
        {series.map((s) => {
          const points = years
            .map((g, i) => ({ g, i, v: s.value(g) }))
            .filter((p): p is { g: Group; i: number; v: number } => p.v !== null)
          const last = points[points.length - 1]
          return (
            <g key={s.name}>
              <polyline
                fill="none"
                stroke={s.color}
                strokeWidth={2}
                strokeLinejoin="round"
                points={points.map((p) => `${x(p.i)},${y(p.v)}`).join(' ')}
              />
              {points.map((p) => (
                <g key={p.g.key}>
                  <circle
                    cx={x(p.i)}
                    cy={y(p.v)}
                    r={4}
                    fill={s.color}
                    stroke="#111827"
                    strokeWidth={2}
                  />
                  {/* A hit target larger than the mark, with the value on hover. */}
                  <circle cx={x(p.i)} cy={y(p.v)} r={12} fill="transparent">
                    <title>{`${p.g.key} · ${s.name}: ${percentText(p.v)} (${p.g.marked} marked)`}</title>
                  </circle>
                </g>
              ))}
              {last && (
                <text x={x(last.i) + 10} y={y(last.v) + 3} fontSize={10} fill="#e5e7eb">
                  {s.name} {percentText(last.v)}
                </text>
              )}
            </g>
          )
        })}
      </svg>
    </figure>
  )
}

function TrendSection({ trend, onTrend }: { trend: string; onTrend: (value: string) => void }) {
  const options = useAnalyticsOptions()
  const found = useTrend(trend)
  return (
    <Section title="Trend across years" icon="fa-solid fa-chart-line text-emerald-400">
      <div className="max-w-sm">
        <SelectInput label="Trend of" value={trend} onChange={(e) => onTrend(e.target.value)}>
          <option value="">Choose a subject or exam code</option>
          <optgroup label="Subjects">
            {options.data?.subjects.map((s) => (
              <option key={s.id} value={`subject:${s.id}`}>
                {s.name}
              </option>
            ))}
          </optgroup>
          <optgroup label="Exam codes">
            {options.data?.exam_codes.map((c) => (
              <option key={c} value={`exam:${c}`}>
                {c}
              </option>
            ))}
          </optgroup>
        </SelectInput>
      </div>
      {trend && found.isPending && <p className="text-xs text-gray-400">Loading…</p>}
      {found.isError && <FormError message="Could not load the trend." />}
      {found.data && found.data.groups.length === 0 && (
        <p className="text-xs text-gray-400">No frozen booklet for this choice yet.</p>
      )}
      {found.data && found.data.groups.length > 0 && (
        <>
          <TrendChart found={found.data} />
          <table className="w-full max-w-xl text-left text-xs" aria-label="Trend table">
            <thead>
              <tr className="border-b border-gray-800">
                <th className={th}>Year</th>
                <th className={th}>Marked</th>
                <th className={th}>Mean</th>
                <th className={th}>Median</th>
                <th className={th}>Pass rate</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800">
              {found.data.groups.map((g) => (
                <tr key={g.key}>
                  <td className={td}>
                    {g.key} {g.small_group && <SmallGroup />}
                  </td>
                  <td className={td}>{g.marked}</td>
                  <td className={td}>{percentText(g.mean_percent)}</td>
                  <td className={td}>{percentText(g.median_percent)}</td>
                  <td className={td}>{percentText(g.pass_rate)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </Section>
  )
}

function QuestionSection({
  paperId,
  version,
  onVersion,
  onClose,
}: {
  paperId: string
  version: number | null
  onVersion: (v: number) => void
  onClose: () => void
}) {
  const found = useQuestionAnalysis(paperId, version)
  const data = found.data
  return (
    <Section
      title={data ? `Questions of ${data.exam_code || data.title}` : 'Question analysis'}
      label="Question analysis"
      icon="fa-solid fa-list-ol text-purple-400"
    >
      {found.isPending && <p className="text-xs text-gray-400">Loading…</p>}
      {found.isError && <FormError message="No frozen booklet uses this paper (or version)." />}
      {data && (
        <>
          <div className="flex flex-wrap items-end gap-3">
            <p className="text-xs text-gray-400">{data.title}</p>
            <div className="w-40">
              <SelectInput
                label="Paper version"
                value={String(data.version)}
                onChange={(e) => onVersion(Number(e.target.value))}
              >
                {data.versions.map((v) => (
                  <option key={v} value={v}>
                    Version {v}
                  </option>
                ))}
              </SelectInput>
            </div>
            <RowButton onClick={onClose}>Close</RowButton>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs" aria-label="Questions">
              <thead>
                <tr className="border-b border-gray-800">
                  <th className={th}>Question</th>
                  <th className={th}>Max</th>
                  <th className={th}>Answers</th>
                  <th className={th}>Mean</th>
                  <th className={th}>Scored 0</th>
                  <th className={th}>Changed by the SME</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-800">
                {data.slots.map((s) => (
                  <tr key={s.label}>
                    <td className={td}>
                      <span className="font-semibold text-white">{s.label}</span>
                      {s.question_code && (
                        <span className="text-gray-500"> · {s.question_code}</span>
                      )}{' '}
                      {s.small_group && <SmallGroup />}
                    </td>
                    <td className={td}>{s.max_marks}</td>
                    <td className={td}>{s.answers}</td>
                    <td className={td}>{percentText(s.mean_percent)}</td>
                    <td className={td}>{percentText(s.zero_share)}</td>
                    <td className={td}>
                      {percentText(s.changed_share)}
                      <span className="text-gray-500"> of {s.compared}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Section>
  )
}

function AgreementSection({ filter }: { filter: AnalyticsFilter }) {
  const found = useAgreement(filter)
  return (
    <Section title="AI–SME agreement" icon="fa-solid fa-scale-balanced text-amber-400">
      <p className="text-xs text-gray-400">
        Per subject, over answers that had both an AI and an SME mark. Never per SME: this is not a
        performance score.
      </p>
      {found.isError && <FormError message="Could not load the agreement." />}
      {found.data && found.data.subjects.length === 0 && (
        <p className="text-xs text-gray-400">No frozen answer matches the filters.</p>
      )}
      {found.data && found.data.subjects.length > 0 && (
        <table className="w-full max-w-2xl text-left text-xs" aria-label="Agreement">
          <thead>
            <tr className="border-b border-gray-800">
              <th className={th}>Subject</th>
              <th className={th}>Answers compared</th>
              <th className={th}>Mean gap (of max)</th>
              <th className={th}>Changed by the SME</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-800">
            {found.data.subjects.map((r) => (
              <tr key={r.subject_id}>
                <td className={td}>
                  <span className="font-semibold text-white">{r.subject_name}</span>{' '}
                  {r.small_group && <SmallGroup />}
                </td>
                <td className={td}>{r.compared}</td>
                <td className={td}>{percentText(r.mean_gap_percent)}</td>
                <td className={td}>{percentText(r.changed_share)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Section>
  )
}

function PassPercentForm() {
  const current = usePassPercent()
  // Keyed by the saved value: the field starts from it again after a save.
  return <PassPercentEditor key={current.data?.pass_percent ?? 'loading'} current={current.data} />
}

function PassPercentEditor({
  current,
}: {
  current: { pass_percent: number; default: number } | undefined
}) {
  const queryClient = useQueryClient()
  const toast = useToast()
  const [value, setValue] = useState(current ? String(current.pass_percent) : '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function save(e: FormEvent) {
    e.preventDefault()
    const n = Number(value)
    if (!Number.isInteger(n) || n < 1 || n > 100) {
      setError('Enter a whole number from 1 to 100.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const { data, error: err } = await api.PUT('/api/v1/college/pass-percent', {
        body: { pass_percent: n },
      })
      if (data) {
        toast.show(`Pass percentage set to ${data.pass_percent} %.`)
        await queryClient.invalidateQueries({ queryKey: ['governor'] })
      } else setError(problemOf(err, 'Could not save the pass percentage.').message)
    } catch {
      setError(NETWORK_PROBLEM)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Section
      title="Pass percentage"
      label="Pass percentage setting"
      icon="fa-solid fa-flag-checkered text-emerald-400"
    >
      <p className="text-xs text-gray-400">
        A booklet passes at this percentage of its maximum or more. Changing it changes the figures
        you read, never a mark, a result sheet or a frozen record. Default {current?.default ?? 40}{' '}
        %.
      </p>
      <form noValidate onSubmit={(e) => void save(e)} className="flex flex-wrap items-end gap-3">
        <div className="w-40">
          <TextInput
            label="Pass percentage"
            type="number"
            min={1}
            max={100}
            step={1}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
        </div>
        <PrimaryButton type="submit" disabled={busy || current === undefined}>
          Save
        </PrimaryButton>
      </form>
      {error && <FormError message={error} />}
    </Section>
  )
}

/**
 * The Governor's analytics (P41, D249, D265): figures from frozen units only, per subject,
 * paper and year, a trend across years, a paper's question analysis, the AI–SME agreement per
 * subject and the college's pass percentage (D250). Filters live in the URL.
 */
export default function AnalyticsPage() {
  const [params, setParams] = useSearchParams()
  const options = useAnalyticsOptions()
  const filter: AnalyticsFilter = {
    year: params.get('year') ?? '',
    subject_id: params.get('subject') ?? '',
    exam_code: params.get('exam') ?? '',
  }
  const paper = params.get('paper') ?? ''
  const versionText = params.get('version')
  const version = versionText && /^\d+$/.test(versionText) ? Number(versionText) : null

  function set(changes: Record<string, string>) {
    const next = new URLSearchParams(params)
    for (const [k, v] of Object.entries(changes)) {
      if (v) next.set(k, v)
      else next.delete(k)
    }
    setParams(next, { replace: true })
  }

  const nothing = options.data && options.data.years.length === 0
  return (
    <div className="space-y-6">
      <PageBanner
        icon="fa-solid fa-chart-column"
        iconTone="text-cyan-400"
        title="Analytics"
        description="How students did, from frozen units only: per subject, paper and year, across years and per question. Submitted units count once you freeze them."
      />
      {options.isError && <FormError message="Could not load the analytics. Reload the page." />}
      {nothing && (
        <EmptyState icon="fa-solid fa-chart-column" title="No frozen unit yet">
          Figures appear here once you freeze and sign off a unit.
        </EmptyState>
      )}
      {options.data && !nothing && (
        <>
          <GlassPanel
            as="section"
            aria-label="Filters"
            className="flex flex-wrap items-end gap-3 p-4"
          >
            <div className="w-44">
              <SelectInput
                label="Year"
                value={filter.year}
                onChange={(e) => set({ year: e.target.value })}
              >
                <option value="">All years</option>
                {options.data.years.map((y) => (
                  <option key={y} value={y}>
                    {y}
                  </option>
                ))}
              </SelectInput>
            </div>
            <div className="w-56">
              <SelectInput
                label="Subject"
                value={filter.subject_id}
                onChange={(e) => set({ subject: e.target.value })}
              >
                <option value="">All subjects</option>
                {options.data.subjects.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </SelectInput>
            </div>
            <div className="w-44">
              <SelectInput
                label="Exam code"
                value={filter.exam_code}
                onChange={(e) => set({ exam: e.target.value })}
              >
                <option value="">All exam codes</option>
                {options.data.exam_codes.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </SelectInput>
            </div>
            {(filter.year || filter.subject_id || filter.exam_code) && (
              <RowButton onClick={() => set({ year: '', subject: '', exam: '' })}>
                Clear filters
              </RowButton>
            )}
          </GlassPanel>
          <GroupTable by="subject" filter={filter} />
          <GroupTable
            by="paper"
            filter={filter}
            onQuestions={(id) => set({ paper: id, version: '' })}
          />
          {paper && (
            <QuestionSection
              paperId={paper}
              version={version}
              onVersion={(v) => set({ version: String(v) })}
              onClose={() => set({ paper: '', version: '' })}
            />
          )}
          <GroupTable by="year" filter={filter} />
          <TrendSection trend={params.get('trend') ?? ''} onTrend={(v) => set({ trend: v })} />
          <AgreementSection filter={filter} />
          <p className="text-[11px] text-gray-500">
            Marks come from frozen units only. Groups of fewer than 5 are marked “Small group”.
            Dates are UTC.
          </p>
        </>
      )}
      <PassPercentForm />
    </div>
  )
}
