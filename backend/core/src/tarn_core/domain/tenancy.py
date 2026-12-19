"""Tenants and the people in them. Every type here is college data."""

import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from tarn_core.domain.analytics import DEFAULT_PASS_PERCENT, check_pass_percent
from tarn_core.domain.common import check_text
from tarn_core.errors import InvariantError
from tarn_core.ids import CollegeId, StudentId, SubjectId, UserId


@dataclass(frozen=True, slots=True, kw_only=True)
class College:
    id: CollegeId
    name: str
    code: str
    llm_scoring: bool = False
    """Feature flag (P19): answer text may go to the LLM scorer for a second opinion. Off by
    default; a Tarn operator turns it on (``tarn tenants llm``) because the text leaves Tarn."""
    pass_percent: int = DEFAULT_PASS_PERCENT
    """The Governor's college-wide pass percentage, 1-100 (D250): applied when figures are
    read, it changes no mark."""

    def __post_init__(self) -> None:
        check_text("college name", self.name)
        check_text("college code", self.code)
        check_pass_percent(self.pass_percent)


class Role(StrEnum):
    """The three personas (D159, D176). ``SME`` is the subject expert who was called "teacher"
    before P24; names that mean the human's mark (``teacher_mark``) keep the old word."""

    ADMIN = "admin"
    SME = "sme"
    GOVERNOR = "governor"


EMPLOYEE_ID_MAX = 40
DEPARTMENT_MAX = 80
"""Longest employee ID and department (P36, D225): staff data the admin enters."""


def normalise_profile_field(raw: str | None) -> str | None:
    """A profile field as typed: trimmed, inner runs of spaces made one, blank meaning none."""
    if raw is None:
        return None
    return " ".join(raw.split()) or None


def _check_profile_field(what: str, value: str | None, longest: int) -> None:
    if value is None:
        return
    if value != normalise_profile_field(value):
        raise InvariantError(f"the {what} must not be blank or padded")
    if len(value) > longest:
        raise InvariantError(f"the {what} has at most {longest} characters")


@dataclass(frozen=True, slots=True, kw_only=True)
class User:
    """Profile and role only; credentials live in the separate identity store (P4)."""

    id: UserId
    college_id: CollegeId
    display_name: str
    email: str
    role: Role
    active: bool = True
    removed_at: datetime | None = None
    """When the admin removed the SME (P27, D193): the account is off and out of the
    directory; the row stays so history (units, reviews, audit) still names the person."""
    employee_id: str | None = None
    """Optional, 1-40 characters, set by the admin (P36, D225). Staff data, not student data."""
    department: str | None = None
    """Optional, 1-80 characters, set by the admin (P36, D225)."""

    def __post_init__(self) -> None:
        check_text("display name", self.display_name)
        _check_profile_field("employee ID", self.employee_id, EMPLOYEE_ID_MAX)
        _check_profile_field("department", self.department, DEPARTMENT_MAX)
        if "@" not in self.email:
            raise InvariantError("email must contain '@'")
        if self.removed_at is not None:
            if self.active:
                raise InvariantError("a removed account cannot be active")
            if self.removed_at.tzinfo is None:
                raise InvariantError("removed_at must be timezone-aware")

    @property
    def removed(self) -> bool:
        return self.removed_at is not None


@dataclass(frozen=True, slots=True, kw_only=True)
class SubjectGrant:
    """An SME's entitlement to one subject of the college (D160). Everything the SME sees is
    filtered on these. ``granted_by`` is None for grants made by migration 0013."""

    college_id: CollegeId
    user_id: UserId
    subject_id: SubjectId
    granted_by: UserId | None
    granted_at: datetime

    def __post_init__(self) -> None:
        if self.granted_at.tzinfo is None:
            raise InvariantError("granted_at must be timezone-aware")


@dataclass(frozen=True, slots=True, kw_only=True)
class Student:
    """A roster entry. Booklets are linked to a student by roster pick (D17)."""

    id: StudentId
    college_id: CollegeId
    name: str
    usn: str
    class_section: str = ""

    def __post_init__(self) -> None:
        check_text("student name", self.name)
        check_text("USN", self.usn)
        if self.usn != normalise_usn(self.usn):
            raise InvariantError(f"USN must be normalised (upper case, no spaces): {self.usn!r}")
        if self.class_section != self.class_section.strip():
            raise InvariantError("class/section must be trimmed")


def normalise_usn(raw: str) -> str:
    """Spaces removed, ASCII letters upper-cased. Other letters are left as they are, so the
    ``[A-Z0-9]`` checks refuse them: ``str.upper`` would turn a dotless i (U+0131) into ``I``
    and a sharp s into ``SS``, so a name that reads as one roll number could match another
    (P30, F18)."""
    return "".join(c.upper() if c.isascii() else c for c in "".join(raw.split()))


# Institution ID, as in MainLogin.html "Tenant Registration": upper-case letters, digits and
# _ - * &, at most 20 characters, no spaces.
INSTITUTION_ID_MAX = 20
_INSTITUTION_ID = re.compile(r"[A-Z0-9_\-*&]{1,20}")


def institution_id_problem(value: str) -> str | None:
    """Why ``value`` is not a valid Institution ID, or None when it is."""
    if not value:
        return "Institution ID is required."
    if len(value) > INSTITUTION_ID_MAX:
        return f"Institution ID has at most {INSTITUTION_ID_MAX} characters."
    if any(ch.isspace() for ch in value):
        return "Institution ID cannot contain spaces."
    if not _INSTITUTION_ID.fullmatch(value):
        return "Use upper-case letters, digits and _ - * & only."
    return None


def normalise_institution_id(raw: str) -> str:
    """For sign-in: trimmed and upper-cased. Registration takes the ID exactly as typed."""
    return raw.strip().upper()


def canonical_email(raw: str) -> str:
    """Emails are compared trimmed and lower-cased (the whole address)."""
    return raw.strip().lower()


def check_email(value: str) -> None:
    local, at, domain = value.rpartition("@")
    if not at or not local or "." not in domain or any(ch.isspace() for ch in value):
        raise InvariantError("email address is not valid")
