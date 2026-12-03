"""The Governor's figures from frozen records (Stage H; D249, D250). Pure functions: the store
counts and sums (SQL aggregates on PostgreSQL), this module turns counts into what the screens
show. Marks come only from frozen records, so the figures never change after the freeze;
the pass percentage is applied when figures are read and changes no mark (D250).

P39 holds what the dashboard needs (percent, pass rule, mean, rate); P41 adds the median, the
distribution bands and the small-group flag."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from tarn_core.errors import InvariantError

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
