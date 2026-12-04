import ComingSoonPage from '../admin/ComingSoonPage'

/** The Governor portal's sections that later prompts build (D247): a banner and a short empty
 * state each. */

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
