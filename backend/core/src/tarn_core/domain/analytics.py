"""The Governor's figures from frozen records (Stage H; D249, D250). Pure functions: the store
counts and sums (SQL aggregates on PostgreSQL), this module turns counts into what the screens
show. Marks come only from frozen records, so the figures never change after the freeze;
the pass percentage is applied when figures are read and changes no mark (D250).

P39 holds what the dashboard needs (percent, pass rule, mean, rate); P40 the bands; P41 the
median, the small-group flag, the filters and what the store counts per group, per answer slot
and per subject for the AI-SME agreement (D265, D266)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from tarn_core.domain.common import JsonValue
from tarn_core.errors import InvariantError
from tarn_core.ids import BlueprintId, SubjectId

DEFAULT_PASS_PERCENT = 40
"""The college's pass percentage until the Governor changes it (D250, D259)."""

PASS_PERCENT_MIN = 1
PASS_PERCENT_MAX = 100

_TENTH = Decimal("0.1")
_HUNDRED = Decimal(100)


def check_pass_percent(value: int) -> int:
    """An integer from 1 to 100."""
    if isinstance(value, bool) or not PASS_PERCENT_MIN <= value <= PASS_PERCENT_MAX:
        raise InvariantError("the pass percentage is a whole number from 1 to 100")
    return value


def _check_marks(total: Decimal, max_marks: Decimal) -> None:
    if max_marks <= 0:
        raise InvariantError("a booklet with no marks to give has no percentage")
    if total < 0:
        raise InvariantError("a total cannot be negative")


def percent(total: Decimal, max_marks: Decimal) -> Decimal:
    """A booklet's score as a percent of its maximum, unrounded (D249)."""
    _check_marks(total, max_marks)
    return total * _HUNDRED / max_marks


def passes(total: Decimal, max_marks: Decimal, pass_percent: int) -> bool:
    """At or above the pass percentage, compared exactly (no rounding first): 39.99 % fails a
    40 % pass mark, 40 % passes."""
    _check_marks(total, max_marks)
    return total * _HUNDRED >= Decimal(check_pass_percent(pass_percent)) * max_marks


def mean_percent(percent_sum: Decimal, count: int) -> Decimal | None:
    """The mean of ``count`` percentages summing to ``percent_sum``, one decimal half up; None
    with none."""
    if count < 0 or percent_sum < 0:
        raise InvariantError("figures cannot be negative")
    if count == 0:
        return None
    return (percent_sum / count).quantize(_TENTH, rounding=ROUND_HALF_UP)


def rate(part: int, whole: int) -> Decimal | None:
    """``part`` as a percent of ``whole``, one decimal half up; None when ``whole`` is 0."""
    if whole < 0 or not 0 <= part <= whole:
        raise InvariantError("a part lies between 0 and the whole")
    if whole == 0:
        return None
    return (Decimal(part) * _HUNDRED / whole).quantize(_TENTH, rounding=ROUND_HALF_UP)


@dataclass(frozen=True, slots=True, kw_only=True)
class YearMarks:
    """What the store counts over the units frozen in one academic year (D261): booklets
    marked (approved, with marks to give) and their percentages, how many of them pass, and the
    booklets frozen unmarked (absent, unreadable, other), which stay out of the averages."""

    frozen_units: int = 0
    marked: int = 0
    unmarked: int = 0
    percent_sum: Decimal = Decimal(0)
    passed: int = 0

    def __post_init__(self) -> None:
        if min(self.frozen_units, self.marked, self.unmarked, self.passed) < 0:
            raise InvariantError("counts cannot be negative")
        if self.percent_sum < 0:
            raise InvariantError("a sum of percentages cannot be negative")
        if self.passed > self.marked:
            raise InvariantError("only marked booklets pass")
        if self.frozen_units == 0 and (self.marked or self.unmarked):
            raise InvariantError("booklets belong to frozen units")

    @property
    def mean_percent(self) -> Decimal | None:
        return mean_percent(self.percent_sum, self.marked)

    @property
    def pass_rate(self) -> Decimal | None:
        return rate(self.passed, self.marked)


BANDS = 10
"""The distribution's bands: 0-10 %, 10-20 %, ... 90-100 % (P40; P41's tables reuse them)."""


def band(total: Decimal, max_marks: Decimal) -> int:
    """The 10-point band of a booklet's percent, 0 to 9: a band holds its lower edge (exactly
    40 % is in band 4); full marks fall in the last band, a total below 0 in the first."""
    if max_marks <= 0:
        raise InvariantError("a booklet with no marks to give has no percentage")
    return max(0, min(int(total * BANDS // max_marks), BANDS - 1))


# --- P41: groups, trends, question analysis, agreement (D249, D265, D266) ----------------------

SMALL_GROUP = 5
"""A group with fewer marked booklets (or answers) than this is shown but marked "small group":
its figures say little about anyone (D249)."""

YEAR_MAX = 20
"""A unit's year is 1-20 characters (D186)."""

EXAM_CODE_MAX = 40


def small_group(count: int) -> bool:
    if count < 0:
        raise InvariantError("counts cannot be negative")
    return count < SMALL_GROUP


def one_decimal(value: Decimal | None) -> Decimal | None:
    """One decimal, half up (every figure the screens show); None stays None."""
    return None if value is None else value.quantize(_TENTH, rounding=ROUND_HALF_UP)


def median(values: Sequence[Decimal]) -> Decimal | None:
    """The middle value; with an even count, the mean of the two middle values (exact, no
    floating point: D266). None with no values."""
    if not values:
        return None
    ordered = sorted(values)
    n = len(ordered)
    low, high = ordered[(n - 1) // 2], ordered[n // 2]
    return (low + high) / 2


class GroupBy(StrEnum):
    SUBJECT = "subject"
    """``frozen_units.subject_id``, labelled with the name frozen most recently."""
    PAPER = "paper"
    """The booklet's paper (``frozen_booklets.paper_id``), labelled with the exam code and title
    of the most recently frozen snapshot."""
    YEAR = "year"
    """The unit's year text."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AnalyticsFilter:
    """Which frozen booklets a figure covers. ``year`` matches the unit's year ignoring case,
    ``exam_code`` the exam code of the paper version the booklet pins (ignoring case); empty
    means any. Combinable; an unknown value gives empty figures, never an error."""

    year: str = ""
    subject_id: SubjectId | None = None
    exam_code: str = ""

    def __post_init__(self) -> None:
        if len(self.year) > YEAR_MAX:
            raise InvariantError(f"a year is at most {YEAR_MAX} characters")
        if len(self.exam_code) > EXAM_CODE_MAX:
            raise InvariantError(f"an exam code is at most {EXAM_CODE_MAX} characters")

    def keeps(self, *, year: str, subject_id: SubjectId, exam_code: str) -> bool:
        """The in-memory twin's test (PostgreSQL compares ``lower()`` of both sides)."""
        return (
            (not self.year.strip() or year.strip().lower() == self.year.strip().lower())
            and (self.subject_id is None or subject_id == self.subject_id)
            and (
                not self.exam_code.strip()
                or exam_code.strip().lower() == self.exam_code.strip().lower()
            )
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class GroupCounts:
    """What the store counts over one group of frozen booklets. Percentages are unrounded
    (``percent``); the properties round them for the screens."""

    key: str
    """The subject or paper id as text, or the year text."""
    label: str
    """The subject's name, the paper's title, or the year."""
    code: str = ""
    """The subject's code or the paper's exam code; empty for a year."""
    booklets: int = 0
    marked: int = 0
    unmarked: int = 0
    percent_sum: Decimal = Decimal(0)
    median: Decimal | None = None
    lowest: Decimal | None = None
    highest: Decimal | None = None
    passed: int = 0
    bands: tuple[int, ...] = (0,) * BANDS
    """Marked booklets per 10-point band (``band``), 0-10 % first."""

    def __post_init__(self) -> None:
        if min(self.booklets, self.marked, self.unmarked, self.passed, *self.bands) < 0:
            raise InvariantError("counts cannot be negative")
        if self.marked + self.unmarked > self.booklets:
            raise InvariantError("marked and unmarked booklets are some of the booklets")
        if self.passed > self.marked:
            raise InvariantError("only marked booklets pass")
        if len(self.bands) != BANDS or sum(self.bands) != self.marked:
            raise InvariantError("every marked booklet is in one band")
        figures = (self.median, self.lowest, self.highest)
        if (self.marked == 0) != all(f is None for f in figures) or (
            self.marked and any(f is None for f in figures)
        ):
            raise InvariantError("a group has a median, lowest and highest iff it has marks")

    @property
    def mean_percent(self) -> Decimal | None:
        return mean_percent(max(self.percent_sum, Decimal(0)), self.marked)

    @property
    def median_percent(self) -> Decimal | None:
        return one_decimal(self.median)

    @property
    def lowest_percent(self) -> Decimal | None:
        return one_decimal(self.lowest)

    @property
    def highest_percent(self) -> Decimal | None:
        return one_decimal(self.highest)

    @property
    def pass_rate(self) -> Decimal | None:
        return rate(self.passed, self.marked)

    @property
    def small_group(self) -> bool:
        return small_group(self.marked)


@dataclass(frozen=True, slots=True, kw_only=True)
class SubjectOption:
    subject_id: SubjectId
    name: str
    code: str


@dataclass(frozen=True, slots=True, kw_only=True)
class AnalyticsOptions:
    """What the filters can choose from: the years, subjects and exam codes of the college's
    frozen records (a subject named as it was frozen most recently)."""

    years: tuple[str, ...]
    subjects: tuple[SubjectOption, ...]
    exam_codes: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class FrozenPaper:
    """One frozen version of a paper, as the most recent freeze that pinned it holds it."""

    paper_id: BlueprintId
    version: int
    title: str
    exam_code: str
    document: Mapping[str, JsonValue]


@dataclass(frozen=True, slots=True, kw_only=True)
class SlotCounts:
    """One answer slot (leaf) of a frozen paper version over the marked booklets: the answers
    with an SME mark and marks to give, the sum of their percentages (SME mark of max), how
    many scored 0, and of those that also had an AI mark how many the SME changed."""

    label: str
    question_code: str = ""
    max_marks: Decimal = Decimal(0)
    answers: int = 0
    percent_sum: Decimal = Decimal(0)
    zeros: int = 0
    compared: int = 0
    changed: int = 0

    def __post_init__(self) -> None:
        if min(self.answers, self.zeros, self.compared, self.changed) < 0:
            raise InvariantError("counts cannot be negative")
        if self.zeros > self.answers or self.compared > self.answers:
            raise InvariantError("zeros and compared answers are some of the answers")
        if self.changed > self.compared:
            raise InvariantError("changed answers are some of the compared ones")

    @property
    def mean_percent(self) -> Decimal | None:
        return mean_percent(max(self.percent_sum, Decimal(0)), self.answers)

    @property
    def zero_share(self) -> Decimal | None:
        return rate(self.zeros, self.answers)

    @property
    def changed_share(self) -> Decimal | None:
        return rate(self.changed, self.compared)

    @property
    def small_group(self) -> bool:
        return small_group(self.answers)


@dataclass(frozen=True, slots=True, kw_only=True)
class AgreementCounts:
    """AI-SME agreement over one subject's answers that had both marks (never per SME: not a
    performance score, D167, D249): the sum of |AI - SME| as a percent of max, how many the SME
    changed."""

    subject_id: SubjectId
    subject_name: str
    subject_code: str
    compared: int = 0
    gap_sum: Decimal = Decimal(0)
    changed: int = 0

    def __post_init__(self) -> None:
        if min(self.compared, self.changed) < 0 or self.gap_sum < 0:
            raise InvariantError("counts cannot be negative")
        if self.changed > self.compared:
            raise InvariantError("changed answers are some of the compared ones")
        if self.changed == 0 and self.gap_sum != 0:
            raise InvariantError("a gap needs a changed answer")

    @property
    def mean_gap(self) -> Decimal | None:
        return mean_percent(self.gap_sum, self.compared)

    @property
    def changed_share(self) -> Decimal | None:
        return rate(self.changed, self.compared)

    @property
    def small_group(self) -> bool:
        return small_group(self.compared)


def _leaf_labels(slot: object) -> list[str]:
    if not isinstance(slot, Mapping):
        return []
    label = slot.get("label")
    if not isinstance(label, str):
        return []
    parts = slot.get("parts")
    if isinstance(parts, list) and parts:
        return [
            f"{label}.{p['label']}"
            for p in parts
            if isinstance(p, Mapping) and isinstance(p.get("label"), str)
        ]
    return [label]


def slot_order(document: Mapping[str, JsonValue]) -> tuple[str, ...]:
    """The leaf labels of a frozen paper document in paper order (sections, items, OR
    alternatives, sub-parts as ``"12.a"``, like ``blueprint.leaf_label``). Anything it cannot
    read is skipped; the caller puts unknown labels after these."""
    found: list[str] = []
    sections = document.get("sections")
    for section in sections if isinstance(sections, list) else []:
        items = section.get("items") if isinstance(section, Mapping) else None
        for item in items if isinstance(items, list) else []:
            if isinstance(item, Mapping) and item.get("type") == "or":
                alternatives = item.get("alternatives")
                for alt in alternatives if isinstance(alternatives, list) else []:
                    found.extend(_leaf_labels(alt))
            else:
                found.extend(_leaf_labels(item))
    return tuple(dict.fromkeys(found))
