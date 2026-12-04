import ComingSoonPage from '../admin/ComingSoonPage'

/** The Governor portal's sections that later prompts build (D247): a banner and a short empty
 * state each. */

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
