import ComingSoonPage from '../admin/ComingSoonPage'

/** The Governor portal's sections that later prompts build (D247): a banner and a short empty
 * state each. */

export function AnalyticsPage() {
  return (
    <ComingSoonPage
      icon="fa-solid fa-chart-column"
      iconTone="text-cyan-400"
      title="Analytics"
      description="Results by subject, paper and year from frozen units, trends and question analysis."
      emptyTitle="Analytics are on their way"
      emptyText="Figures per subject, paper and year, trends across years and the pass percentage setting come in a later update. The dashboard already shows this year's college mean and pass rate."
    />
  )
}

export function WorkloadPage() {
  return (
    <ComingSoonPage
      icon="fa-solid fa-users-gear"
      iconTone="text-amber-400"
      title="SME Workload"
      description="Each SME's units, overdue work, on-time rate and turnaround."
      emptyTitle="SME workload is on its way"
      emptyText="Per-SME figures come in a later update. The dashboard lists overdue units now."
    />
  )
}

export function AuditPage() {
  return (
    <ComingSoonPage
      icon="fa-solid fa-clock-rotate-left"
      iconTone="text-purple-400"
      title="Audit Log"
      description="Who did what and when in the college."
      emptyTitle="The audit log is on its way"
      emptyText="Browsing the college's audit log comes in a later update."
    />
  )
}

export function ReportRequestsPage() {
  return (
    <ComingSoonPage
      icon="fa-solid fa-file-signature"
      iconTone="text-emerald-400"
      title="Report Requests"
      description="Ask the admin to file a report (NAAC, NIRF, university) and follow it."
      emptyTitle="No report requests yet"
      emptyText="Asking the admin for a report comes in a later update."
    />
  )
}
