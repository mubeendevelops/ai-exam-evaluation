"""In-app notifications (P37, D227, D241; the admin's and the Governor's kinds since P43, D256).
College data: one row per notice, for one user, about one unit or one report request. A notice
carries ids and codes only (the unit's code, its due date, a request id, a report's purpose);
the one piece of free text is the return note on a returned unit. Never student data, never
marks.

Event notices (assigned, transferred away, returned, request done or declined, unit submitted
or frozen, report requested, initiated or declined) are written in
the same transaction as their event. Due notices come from the daily sweep (``notify.due``) and
have a key (unit, kind, day): a second sweep on the same day adds nothing."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from types import MappingProxyType

from tarn_core.domain.unit import REASON_MAX
from tarn_core.errors import InvariantError
from tarn_core.ids import CollegeId, NotificationId, ReportRequestId, UnitId, UserId


class NotificationKind(StrEnum):
    ASSIGNED = "assigned"
    """A unit is now yours: created for you, or transferred to you."""
    TRANSFERRED_AWAY = "transferred_away"
    """Your unit was moved to another SME (you did not ask for it)."""
    RETURNED = "returned"
    """Your admin returned your submitted unit, with a note."""
    REQUEST_DONE = "request_done"
    """Your reassignment request was done: the unit moved to another SME."""
    REQUEST_DECLINED = "request_declined"
    """Your reassignment request was declined (the note is in your request list)."""
    DUE_SOON = "due_soon"
    """An open unit of yours is due within three days (once per unit and due date)."""
    OVERDUE = "overdue"
    """An open unit of yours is past its due date (once a day while it stays open)."""
    UNIT_SUBMITTED = "unit_submitted"
    """To the Governor and the admin: an SME submitted a unit (P43, D256)."""
    UNIT_FROZEN = "unit_frozen"
    """To the admin and the unit's SME: the Governor froze and signed off a unit."""
    REPORT_REQUESTED = "report_requested"
    """To the admin: the Governor asked for a report."""
    REPORT_INITIATED = "report_initiated"
    """To the Governor: the admin marked a report request initiated."""
    REPORT_DECLINED = "report_declined"
    """To the Governor: the admin declined a report request (the note is in the list)."""


DUE_KINDS = frozenset({NotificationKind.DUE_SOON, NotificationKind.OVERDUE})
"""The kinds the sweep writes; their (unit, kind, day) is unique."""

REPORT_KINDS = frozenset(
    {
        NotificationKind.REPORT_REQUESTED,
        NotificationKind.REPORT_INITIATED,
        NotificationKind.REPORT_DECLINED,
    }
)
"""Notices about a report request (``report_request_id``); every other kind is about a unit."""

PAYLOAD_KEYS = frozenset({"unit_code", "due_date", "request_id", "note", "by", "purpose"})
"""Everything a notice may carry: codes, dates and ids, the return note with who returned
the unit (``by``: ``admin`` or ``governor``, P40), and a report request's purpose code (P43;
never its title, scope or notes)."""

RETURNERS = frozenset({"admin", "governor"})

PAGE_MAX = 50


@dataclass(frozen=True, slots=True, kw_only=True)
class Notification:
    id: NotificationId
    college_id: CollegeId
    user_id: UserId
    kind: NotificationKind
    unit_id: UnitId | None
    """The unit the notice is about; None for a report request's notice."""
    day: date
    """The day the notice is about: the event's UTC date; for ``due_soon`` the due date (so it
    is written once per due date), for ``overdue`` the sweep's day."""
    created_at: datetime
    payload: Mapping[str, str]
    read_at: datetime | None = None
    report_request_id: ReportRequestId | None = None
    """The report request the notice is about (``REPORT_KINDS`` only)."""

    def __post_init__(self) -> None:
        about_report = self.kind in REPORT_KINDS
        if about_report != (self.report_request_id is not None) or about_report != (
            self.unit_id is None
        ):
            raise InvariantError("a notice is about a unit, or (its report kinds) a request")
        if "purpose" in self.payload and not about_report:
            raise InvariantError("only a report request's notice carries a purpose")
        if self.created_at.tzinfo is None or (
            self.read_at is not None and self.read_at.tzinfo is None
        ):
            raise InvariantError("notification times must be timezone-aware")
        unknown = set(self.payload) - PAYLOAD_KEYS
        if unknown:
            raise InvariantError("a notification carries codes, dates and ids only")
        if any(not isinstance(v, str) for v in self.payload.values()):
            raise InvariantError("notification payload values are text")
        note = self.payload.get("note")
        if note is not None:
            if self.kind is not NotificationKind.RETURNED:
                raise InvariantError("only a returned unit's notice carries a note")
            if not 1 <= len(note) <= REASON_MAX:
                raise InvariantError(f"the note is 1 to {REASON_MAX} characters")
        by = self.payload.get("by")
        if by is not None and (self.kind is not NotificationKind.RETURNED or by not in RETURNERS):
            raise InvariantError("only a returned unit's notice says who returned it")
        object.__setattr__(self, "payload", MappingProxyType(dict(self.payload)))

    @property
    def read(self) -> bool:
        return self.read_at is not None


@dataclass(frozen=True, slots=True, kw_only=True)
class NotificationPage:
    items: tuple[Notification, ...]
    total: int
    unread: int


__all__ = [
    "DUE_KINDS",
    "PAGE_MAX",
    "PAYLOAD_KEYS",
    "REPORT_KINDS",
    "Notification",
    "NotificationKind",
    "NotificationPage",
]
