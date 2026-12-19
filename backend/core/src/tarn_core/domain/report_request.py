"""Report requests (Stage H, P43; D255, D168). College data.

The Governor asks the admin to file a report for an external body (NAAC, NIRF, the university
or another), saying what it should cover and by when. The admin files it offline and records
to whom it was passed (``initiated``), or declines it with a note; the Governor may withdraw a
request while it waits. Producing the report itself is Stage I (``filed`` comes then).

The free texts (title, scope, note, passed-to name and role, decline note) may be read by the
Governor and the admin; they never go into the audit log, a notice or an email body other than
the title (D260, O139)."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime
from enum import StrEnum
from types import MappingProxyType

from tarn_core.errors import IllegalTransitionError, InvariantError
from tarn_core.ids import CollegeId, ReportRequestId, UserId

TITLE_MAX = 120
SCOPE_MAX = 500
NOTE_MAX = 500
NAME_MAX = 120
"""The passed-to name and role."""


class ReportPurpose(StrEnum):
    NAAC = "naac"
    NIRF = "nirf"
    UNIVERSITY = "university"
    OTHER = "other"


PURPOSE_LABELS: Mapping[ReportPurpose, str] = MappingProxyType(
    {
        ReportPurpose.NAAC: "NAAC",
        ReportPurpose.NIRF: "NIRF",
        ReportPurpose.UNIVERSITY: "University",
        ReportPurpose.OTHER: "Other",
    }
)


class ReportRequestState(StrEnum):
    REQUESTED = "requested"
    INITIATED = "initiated"
    DECLINED = "declined"
    WITHDRAWN = "withdrawn"


REPORT_TRANSITIONS: Mapping[ReportRequestState, frozenset[ReportRequestState]] = MappingProxyType(
    {
        ReportRequestState.REQUESTED: frozenset(
            {
                ReportRequestState.INITIATED,
                ReportRequestState.DECLINED,
                ReportRequestState.WITHDRAWN,
            }
        ),
        ReportRequestState.INITIATED: frozenset(),
        ReportRequestState.DECLINED: frozenset(),
        ReportRequestState.WITHDRAWN: frozenset(),
    }
)
"""Every move: the admin initiates or declines a waiting request, the Governor withdraws it.
An answered or withdrawn request never moves again."""

CLOSED = "This request has been answered or withdrawn already."


def normalise(raw: str) -> str:
    """Text as typed, trimmed (inner line breaks kept)."""
    return raw.strip()


def _text(what: str, value: str, most: int, *, required: bool = True) -> None:
    if value != value.strip():
        raise InvariantError(f"the {what} must not be padded")
    if required and not value:
        raise InvariantError(f"the {what} must not be blank")
    if len(value) > most:
        raise InvariantError(f"the {what} has at most {most} characters")


@dataclass(frozen=True, slots=True, kw_only=True)
class ReportRequest:
    id: ReportRequestId
    college_id: CollegeId
    title: str
    purpose: ReportPurpose
    scope: str
    """What the report covers (subjects, exams), free text."""
    period_from: date
    period_to: date
    needed_by: date | None
    note: str
    """The Governor's optional note ('' when none)."""
    requested_by: UserId
    requested_at: datetime
    state: ReportRequestState = ReportRequestState.REQUESTED
    passed_to_name: str | None = None
    """Initiated only: the person the admin passed the filing to (a name, not a user)."""
    passed_to_role: str | None = None
    """Initiated only, optional: that person's role (e.g. "NAAC coordinator")."""
    decline_note: str | None = None
    """Declined only: the admin's reason."""
    closed_by: UserId | None = None
    closed_at: datetime | None = None
    version: int = 1

    def __post_init__(self) -> None:
        _text("title", self.title, TITLE_MAX)
        _text("scope", self.scope, SCOPE_MAX)
        _text("note", self.note, NOTE_MAX, required=False)
        if self.period_from > self.period_to:
            raise InvariantError("the period ends before it starts")
        if self.requested_at.tzinfo is None or (
            self.closed_at is not None and self.closed_at.tzinfo is None
        ):
            raise InvariantError("report request times must be timezone-aware")
        if self.version < 1:
            raise InvariantError("a report request's version starts at 1")
        waiting = self.state is ReportRequestState.REQUESTED
        if waiting != (self.closed_by is None and self.closed_at is None):
            raise InvariantError("a request is closed (by, at) exactly when it is answered")
        initiated = self.state is ReportRequestState.INITIATED
        if initiated != (self.passed_to_name is not None):
            raise InvariantError("an initiated request names who it was passed to")
        if self.passed_to_name is not None:
            _text("name", self.passed_to_name, NAME_MAX)
        if self.passed_to_role is not None:
            if not initiated:
                raise InvariantError("only an initiated request has a passed-to role")
            _text("role", self.passed_to_role, NAME_MAX)
        declined = self.state is ReportRequestState.DECLINED
        if declined != (self.decline_note is not None):
            raise InvariantError("a declined request has the admin's note, and only it")
        if self.decline_note is not None:
            _text("decline note", self.decline_note, NOTE_MAX)

    @property
    def waiting(self) -> bool:
        return self.state is ReportRequestState.REQUESTED

    def closed(
        self,
        state: ReportRequestState,
        *,
        by: UserId,
        at: datetime,
        passed_to_name: str | None = None,
        passed_to_role: str | None = None,
        decline_note: str | None = None,
    ) -> "ReportRequest":
        """The request answered or withdrawn, one version on (``IllegalTransitionError`` for a
        move the table does not allow)."""
        if state not in REPORT_TRANSITIONS[self.state]:
            raise IllegalTransitionError(CLOSED)
        return replace(
            self,
            state=state,
            closed_by=by,
            closed_at=at,
            passed_to_name=passed_to_name,
            passed_to_role=passed_to_role,
            decline_note=decline_note,
            version=self.version + 1,
        )


__all__ = [
    "CLOSED",
    "NAME_MAX",
    "NOTE_MAX",
    "PURPOSE_LABELS",
    "REPORT_TRANSITIONS",
    "SCOPE_MAX",
    "TITLE_MAX",
    "ReportPurpose",
    "ReportRequest",
    "ReportRequestState",
    "normalise",
]
