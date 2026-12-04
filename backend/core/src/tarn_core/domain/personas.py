"""What each persona may do (P24, D177). The one table the API checks: routes ask for a
capability, never for a list of roles. A capability that no route checks is not defined here;
later prompts add theirs."""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType

from tarn_core.domain.tenancy import Role, User


class Capability(StrEnum):
    MANAGE_SMES = "manage_smes"
    """SME accounts and their subjects (invite, disable, enable, force reset, unlock, grant)."""
    MANAGE_SUBJECTS = "manage_subjects"
    """The college's subject list: create, rename, retire (D160)."""
    MANAGE_STUDENTS = "manage_students"
    """The roster: import and search."""
    ASSIGN_UNITS = "assign_units"
    """Create units of work and assign each to an entitled SME (P26, D162)."""
    UPLOAD_BOOKLETS = "upload_booklets"
    """Upload scanned booklets into a unit, use a flagged page anyway, replace a booklet for a
    retake (D162: the admin's job; P26)."""
    REDISTRIBUTE_UNITS = "redistribute_units"
    """Move an open unit to another entitled SME, and answer the SMEs' delegation requests
    (P27, D163)."""
    REQUEST_REASSIGNMENT = "request_reassignment"
    """Ask the admin to move one of the SME's own units to someone else (P27)."""
    SUBMIT_UNITS = "submit_units"
    """Hand one of the SME's own units, marked, to the admin (P28, D164)."""
    RETURN_UNITS = "return_units"
    """Send a submitted unit back to its SME with a note, until the Governor freezes it."""
    FREEZE_UNITS = "freeze_units"
    """List the submitted and frozen units, freeze and sign off a submitted one, read the
    frozen record (marks are for the Governor, D167)."""
    VIEW_OVERVIEW = "view_overview"
    """The admin's dashboard and SME progress report: counts of SMEs, units and booklets by
    stage, health and storage; never marks, text or a speed metric (P29, D167)."""
    VIEW_OWN_WORK = "view_own_work"
    """The SME's own figures: units owned, completed and open, completion rate and turnaround
    (My Assignments, P31; My Reports, P36; D216). Counts of their own units only."""
    RECEIVE_NOTICES = "receive_notices"
    """The bell: one's own notices, the unread count, marking them read (P37, D241; every
    persona since P39, D248); the admin's and the Governor's kinds since P43 (D256)."""
    VIEW_MARKS = "view_marks"
    """Marks of submitted and frozen units and the college's figures from frozen records: the
    Governor's dashboard (P39), review (P40) and analytics (P41; D248, D249). **Never the
    admin's** (D167)."""
    VIEW_WORKLOAD = "view_workload"
    """Every SME's workload, college-wide: status, units by state, overdue, pending, on-time
    rate and turnaround (the Governor's SME Workload, P41, D258). No marks."""
    SET_PASS_PERCENT = "set_pass_percent"  # noqa: S105  (a capability name)
    """The college's pass percentage (the Governor, on Analytics, P41, D250): changes figures
    read afterwards, never a mark or a frozen record."""
    VIEW_AUDIT = "view_audit"
    """The college's audit log: who did what, when and to which unit, never an event's
    before/after (the Governor's Audit Log, P42, D254)."""
    REQUEST_REPORTS = "request_reports"
    """Ask the admin to file a report for an external body, follow it, withdraw it while it
    waits (the Governor's Report Requests, P43, D255)."""
    HANDLE_REPORT_REQUESTS = "handle_report_requests"
    """Answer the Governor's report requests: mark one initiated (passed to whom) or decline
    it with a note (the admin's Audit & External Reports, P43, D255)."""
    VIEW_PROGRESS = "view_progress"
    """Booklets and their processing status, without marks, page images or text (D167)."""
    AUTHOR_CONTENT = "author_content"
    """Questions, keys, rubrics, glossaries, files, reference diagrams and papers of the SME's
    subjects (D160, D165)."""
    EVALUATE = "evaluate"
    """Pages, text, segments, drawings, review, approval, result sheets of the SME's subjects."""


CAPABILITIES: Mapping[Role, frozenset[Capability]] = MappingProxyType(
    {
        Role.ADMIN: frozenset(
            {
                Capability.MANAGE_SMES,
                Capability.MANAGE_SUBJECTS,
                Capability.MANAGE_STUDENTS,
                Capability.ASSIGN_UNITS,
                Capability.UPLOAD_BOOKLETS,
                Capability.REDISTRIBUTE_UNITS,
                Capability.RETURN_UNITS,
                Capability.VIEW_OVERVIEW,
                Capability.VIEW_PROGRESS,
                Capability.RECEIVE_NOTICES,
                Capability.HANDLE_REPORT_REQUESTS,
            }
        ),
        Role.SME: frozenset(
            {
                Capability.VIEW_PROGRESS,
                Capability.AUTHOR_CONTENT,
                Capability.EVALUATE,
                Capability.REQUEST_REASSIGNMENT,
                Capability.SUBMIT_UNITS,
                Capability.VIEW_OWN_WORK,
                Capability.RECEIVE_NOTICES,
            }
        ),
        # The Governor portal (Stage H, D248): P39 adds what its routes check; P41
        # view_workload and set_pass_percent; P42 view_audit; P43 request_reports.
        Role.GOVERNOR: frozenset(
            {
                Capability.FREEZE_UNITS,
                Capability.RETURN_UNITS,
                Capability.VIEW_MARKS,
                Capability.VIEW_WORKLOAD,
                Capability.SET_PASS_PERCENT,
                Capability.VIEW_AUDIT,
                Capability.RECEIVE_NOTICES,
                Capability.REQUEST_REPORTS,
            }
        ),
    }
)


def can(user: User, capability: Capability) -> bool:
    """An active user whose persona has ``capability``."""
    return user.active and capability in CAPABILITIES[user.role]
