"""What the Governor sees of the audit log (Stage H, P42; D254, D210).

A row shows **who did what, when and to which unit or content item**: the time, the action in
the screen's words, the actor, the unit's code and, for content events, the question's, paper's
or subject's code. It has no ``before`` and no ``after``: those can hold roll numbers, notes,
reasons and marks (D210), so ``AuditRow`` has no field to hold them and no adapter reads them
whole (only the ids of a unit or of a content item are picked out of them).

Every ``AuditAction`` belongs to one group and has its words here; a test fails when a new
action is not classified, so the log never shows a bare code."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from types import MappingProxyType
from uuid import UUID

from tarn_core.domain.audit import AuditAction
from tarn_core.domain.common import ContentKind
from tarn_core.domain.tenancy import Role
from tarn_core.errors import InvariantError
from tarn_core.ids import AuditEventId, UserId

PAGE_SIZE = 50
"""Rows a page of the log holds (D254)."""

CODE_MAX = 50
"""The longest unit code a filter accepts."""


class AuditGroup(StrEnum):
    ACCESS = "access"
    UNITS = "units"
    MARKING = "marking"
    CONTENT = "content"
    REPORTS = "reports"
    SYSTEM = "system"


GROUP_LABELS: Mapping[AuditGroup, str] = MappingProxyType(
    {
        AuditGroup.ACCESS: "Sign-in and accounts",
        AuditGroup.UNITS: "Units and uploads",
        AuditGroup.MARKING: "Marking",
        AuditGroup.CONTENT: "Content",
        AuditGroup.REPORTS: "Report requests",
        AuditGroup.SYSTEM: "System",
    }
)

_A = AuditAction
_G = AuditGroup

# action -> (group, the screen's words). Words say what happened, never to whom or with what
# value: no names, roll numbers, marks or notes belong here.
_TABLE: Mapping[AuditAction, tuple[AuditGroup, str]] = MappingProxyType(
    {
        # Sign-in and accounts
        _A.LOGIN: (_G.ACCESS, "Signed in"),
        _A.LOGIN_FAILED: (_G.ACCESS, "Sign-in failed"),
        _A.LOCKED_OUT: (_G.ACCESS, "Account locked after failed sign-ins"),
        _A.LOGOUT: (_G.ACCESS, "Signed out"),
        _A.SESSION_REUSED: (_G.ACCESS, "Sign-in session reused: sessions ended"),
        _A.RESET_REQUESTED: (_G.ACCESS, "Password reset requested"),
        _A.PASSWORD_RESET: (_G.ACCESS, "Password reset"),
        _A.PASSWORD_CHANGED: (_G.ACCESS, "Password changed"),
        _A.RECOVERY_CODES_ISSUED: (_G.ACCESS, "Recovery codes issued"),
        _A.RECOVERY_CODE_USED: (_G.ACCESS, "Recovery code used"),
        _A.RECOVERY_FAILED: (_G.ACCESS, "Recovery code refused"),
        _A.ACCOUNT_CREATED: (_G.ACCESS, "Account invited"),
        _A.ACCOUNT_ACTIVATED: (_G.ACCESS, "Account activated"),
        _A.ACCOUNT_DISABLED: (_G.ACCESS, "Account suspended"),
        _A.ACCOUNT_ENABLED: (_G.ACCESS, "Account resumed"),
        _A.ACCOUNT_FORCE_RESET: (_G.ACCESS, "Password reset forced"),
        _A.ACCOUNT_UNLOCKED: (_G.ACCESS, "Account unlocked"),
        _A.ACCOUNT_UPDATED: (_G.ACCESS, "Account details updated"),
        _A.ACCOUNT_REMOVED: (_G.ACCESS, "Account removed"),
        _A.SUBJECT_GRANTED: (_G.ACCESS, "Subject granted to an SME"),
        _A.SUBJECT_REVOKED: (_G.ACCESS, "Subject taken from an SME"),
        _A.GOVERNOR_INVITED: (_G.ACCESS, "Governor invited"),
        # Units and uploads (the admin's and the Governor's work on units, the roster)
        _A.UNIT_CREATED: (_G.UNITS, "Unit created"),
        _A.UNIT_UPLOADED: (_G.UNITS, "Booklets uploaded to a unit"),
        _A.UNIT_TRANSFERRED: (_G.UNITS, "Unit moved to another SME"),
        _A.UNIT_SUBMITTED: (_G.UNITS, "Unit submitted"),
        _A.UNIT_RETURNED: (_G.UNITS, "Unit sent back to its SME"),
        _A.UNIT_FROZEN: (_G.UNITS, "Unit frozen and signed off"),
        _A.BOOKLET_REGISTERED: (_G.UNITS, "Booklet uploaded"),
        _A.BOOKLET_REPLACED: (_G.UNITS, "Booklet replaced (retake)"),
        _A.BOOKLET_DELETED: (_G.UNITS, "Booklet deleted"),
        _A.PAGE_USED_ANYWAY: (_G.UNITS, "Flagged page used anyway"),
        _A.DELEGATION_REQUESTED: (_G.UNITS, "SME asked to hand a unit over"),
        _A.DELEGATION_DECLINED: (_G.UNITS, "Hand-over request declined"),
        _A.DELEGATION_WITHDRAWN: (_G.UNITS, "Hand-over request withdrawn"),
        _A.ROSTER_IMPORTED: (_G.UNITS, "Student roster imported"),
        _A.STUDENT_ADDED: (_G.UNITS, "Student added"),
        _A.STUDENT_EDITED: (_G.UNITS, "Student details edited"),
        # Marking (the SME's work on a booklet)
        _A.BOOKLET_OPENED: (_G.MARKING, "Booklet opened for review"),
        _A.BOOKLET_CLOSED: (_G.MARKING, "Booklet closed"),
        _A.REGION_EDITED: (_G.MARKING, "Text line corrected"),
        _A.SEGMENT_EDITED: (_G.MARKING, "Answer boundaries edited"),
        _A.DIAGRAM_EDITED: (_G.MARKING, "Drawing corrected"),
        _A.ANSWER_RESCORE_REQUESTED: (_G.MARKING, "Answer re-score requested"),
        _A.ANSWER_SKIPPED: (_G.MARKING, "Answer skipped"),
        _A.ANSWER_APPROVED: (_G.MARKING, "Answer approved"),
        _A.ANSWER_REOPENED: (_G.MARKING, "Answer reopened"),
        _A.AMENDMENT_OPENED: (_G.MARKING, "Amendment opened"),
        _A.AMENDMENT_WITHDRAWN: (_G.MARKING, "Amendment withdrawn"),
        _A.BOOKLET_APPROVED: (_G.MARKING, "Booklet approved"),
        _A.RESULT_SHEET_ISSUED: (_G.MARKING, "Result sheet issued"),
        # Content (questions, keys, rubrics, papers, subjects)
        _A.CONTENT_CREATED: (_G.CONTENT, "Content created"),
        _A.CONTENT_EDITED: (_G.CONTENT, "Content edited"),
        _A.CONTENT_COPIED: (_G.CONTENT, "Content copied"),
        _A.CONTENT_RETIRED: (_G.CONTENT, "Content retired"),
        _A.CONTENT_DELETED: (_G.CONTENT, "Content deleted"),
        # Report requests (P43): the Governor asks, the admin answers
        _A.REPORT_REQUESTED: (_G.REPORTS, "Report requested from the admin"),
        _A.REPORT_INITIATED: (_G.REPORTS, "Report filing initiated"),
        _A.REPORT_DECLINED: (_G.REPORTS, "Report request declined"),
        _A.REPORT_WITHDRAWN: (_G.REPORTS, "Report request withdrawn"),
        # System: the pipeline on its own, tenants and college settings
        _A.BOOKLET_PROCESSED: (_G.SYSTEM, "Booklet pages cleaned"),
        _A.BOOKLET_FAILED: (_G.SYSTEM, "Booklet processing failed"),
        _A.BOOKLET_TEXT_READ: (_G.SYSTEM, "Booklet handwriting read"),
        _A.BOOKLET_SEGMENTED: (_G.SYSTEM, "Booklet split into answers"),
        _A.DIAGRAM_RECOGNISED: (_G.SYSTEM, "Drawing read"),
        _A.ANSWER_SCORED: (_G.SYSTEM, "Answer scored"),
        _A.BOOKLET_SCORED: (_G.SYSTEM, "Booklet scored"),
        _A.TENANT_REGISTERED: (_G.SYSTEM, "College registered"),
        _A.TENANT_EMAIL_VERIFIED: (_G.SYSTEM, "College email verified"),
        _A.TENANT_APPROVED: (_G.SYSTEM, "College approved"),
        _A.TENANT_SUSPENDED: (_G.SYSTEM, "College suspended"),
        _A.TENANT_RESUMED: (_G.SYSTEM, "College resumed"),
        _A.COLLEGE_LLM_SCORING_SET: (_G.SYSTEM, "LLM scoring switched"),
        _A.COLLEGE_PASS_PERCENT_SET: (_G.SYSTEM, "Pass percentage set"),
    }
)

OPERATOR_ACTIONS = frozenset(
    {
        _A.TENANT_APPROVED,
        _A.TENANT_SUSPENDED,
        _A.TENANT_RESUMED,
        _A.COLLEGE_LLM_SCORING_SET,
        _A.GOVERNOR_INVITED,
    }
)
"""Done by a Tarn operator, who is no user of any college: an event of these without an actor
shows "Tarn operator"; any other event without one is the system's own."""

CONTENT_ACTIONS = frozenset(a for a, (g, _) in _TABLE.items() if g is AuditGroup.CONTENT)
"""Their events name the content item (kind and id) in before/after; only those two keys are
ever read, to show the item's code."""

QUESTION_PART_KINDS = frozenset(
    {
        ContentKind.REFERENCE_ANSWER,
        ContentKind.RUBRIC_CRITERION,
        ContentKind.GLOSSARY,
        ContentKind.REFERENCE_DIAGRAM,
        ContentKind.KEY_FILE,
    }
)
"""Content that belongs to a question: its code is the question's."""


def group_of(action: AuditAction) -> AuditGroup:
    return _TABLE[action][0]


def words_of(action: AuditAction) -> str:
    return _TABLE[action][1]


def actions_of(group: AuditGroup) -> frozenset[AuditAction]:
    return frozenset(a for a, (g, _) in _TABLE.items() if g is group)


def unclassified() -> frozenset[AuditAction]:
    """The actions with no group and words: always empty (the completeness test)."""
    return frozenset(AuditAction) - frozenset(_TABLE)


class ActorKind(StrEnum):
    USER = "user"
    SYSTEM = "system"
    OPERATOR = "operator"


def actor_kind(actor_id: UserId | None, action: AuditAction) -> ActorKind:
    if actor_id is not None:
        return ActorKind.USER
    return ActorKind.OPERATOR if action in OPERATOR_ACTIONS else ActorKind.SYSTEM


@dataclass(frozen=True, slots=True, kw_only=True)
class ActorFilter:
    """One user of the college, or everything the system, or a Tarn operator, did."""

    kind: ActorKind
    user_id: UserId | None = None

    def __post_init__(self) -> None:
        if (self.kind is ActorKind.USER) != (self.user_id is not None):
            raise InvariantError("an actor filter names a user exactly when it is a user")


def parse_actor(text: str) -> ActorFilter:
    """``system``, ``operator`` or a user's id (anything else: ``InvariantError``)."""
    word = text.strip().lower()
    if word == ActorKind.SYSTEM.value:
        return ActorFilter(kind=ActorKind.SYSTEM)
    if word == ActorKind.OPERATOR.value:
        return ActorFilter(kind=ActorKind.OPERATOR)
    try:
        return ActorFilter(kind=ActorKind.USER, user_id=UserId(UUID(word)))
    except ValueError:
        raise InvariantError("the actor is a user, 'system' or 'operator'") from None


@dataclass(frozen=True, slots=True, kw_only=True)
class AuditFilter:
    """Every part is optional; they combine. Dates are UTC and inclusive."""

    group: AuditGroup | None = None
    actor: ActorFilter | None = None
    unit_code: str = ""
    from_date: date | None = None
    to_date: date | None = None

    def __post_init__(self) -> None:
        if self.unit_code != self.unit_code.strip() or len(self.unit_code) > CODE_MAX:
            raise InvariantError(f"a unit code is at most {CODE_MAX} characters, trimmed")
        if self.from_date and self.to_date and self.from_date > self.to_date:
            raise InvariantError("the first date is after the last")

    @property
    def starts_at(self) -> datetime | None:
        """First instant included (midnight UTC of ``from_date``)."""
        return _midnight(self.from_date) if self.from_date else None

    @property
    def ends_before(self) -> datetime | None:
        """First instant excluded (midnight UTC after ``to_date``)."""
        return _midnight(self.to_date + timedelta(days=1)) if self.to_date else None


def _midnight(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=UTC)


@dataclass(frozen=True, slots=True, kw_only=True)
class AuditRow:
    """One line of the log. There is no before/after here, on purpose (D210, D254)."""

    id: AuditEventId
    at: datetime
    action: AuditAction
    actor_kind: ActorKind
    actor_id: UserId | None
    actor_name: str | None
    actor_role: Role | None
    unit_code: str | None
    content_code: str | None

    @property
    def group(self) -> AuditGroup:
        return group_of(self.action)

    @property
    def words(self) -> str:
        return words_of(self.action)


_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


@dataclass(frozen=True, slots=True, kw_only=True)
class AuditCursor:
    """Where the next page starts: strictly before this (time, id), newest first. Rows with
    equal times are told apart by id, so a page never repeats or skips a row."""

    at: datetime
    id: AuditEventId

    def encode(self) -> str:
        micros = (self.at - _EPOCH) // timedelta(microseconds=1)
        return f"{micros}.{self.id.hex}"

    @classmethod
    def decode(cls, text: str) -> "AuditCursor":
        try:
            micros, _, hex_id = text.partition(".")
            if not micros.lstrip("-").isdigit() or len(hex_id) != 32:
                raise ValueError(text)
            return cls(
                at=_EPOCH + timedelta(microseconds=int(micros)),
                id=AuditEventId(UUID(hex=hex_id)),
            )
        except (ValueError, OverflowError):
            raise InvariantError("that page marker is not valid") from None
