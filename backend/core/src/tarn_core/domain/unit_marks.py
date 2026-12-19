"""What the Governor reads of a unit's marks before and after the freeze (P40, D251). Pure
functions over the frozen record's shape (``FrozenUnit``): for a submitted unit that shape is
the preview the freeze's own builder makes, for a frozen unit the record itself, so the
figures before and after the freeze are computed the same way.

Definitions (as the dashboard, D261): a booklet is *marked* when it was approved and has marks
to give; unmarked booklets (absent, unreadable, other) are counted by reason and stay out of
the mean, the pass rate and the distribution. The *changed share* is the share of the approved
answers that had an AI mark whose SME mark differs from it."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from types import MappingProxyType

from tarn_core.domain.analytics import BANDS, band, mean_percent, passes, rate
from tarn_core.domain.unit import FrozenAnswer, FrozenBooklet, FrozenOutcome, UnmarkedReason
from tarn_core.errors import InvariantError

PAGE_MAX = 25
"""Rows per page on the review (D251)."""

TEXT_MAX = 80
"""The longest name or roll number filter."""

_HUNDRED = Decimal(100)
_TENTH = Decimal("0.1")


def is_marked(booklet: FrozenBooklet) -> bool:
    return (
        booklet.outcome is FrozenOutcome.APPROVED
        and booklet.total is not None
        and booklet.max_marks > 0
    )


def booklet_percent(booklet: FrozenBooklet) -> Decimal | None:
    """The booklet's total as a percent of its maximum, one decimal half up; None unmarked."""
    if not is_marked(booklet) or booklet.total is None:
        return None
    return (booklet.total * _HUNDRED / booklet.max_marks).quantize(_TENTH, rounding=ROUND_HALF_UP)


def changed(answer: FrozenAnswer) -> bool:
    """The SME's mark differs from the AI's (an approved answer that had an AI mark)."""
    return (
        answer.sme_mark is not None
        and answer.ai_mark is not None
        and (answer.sme_mark != answer.ai_mark)
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class MarksSummary:
    booklets: int
    marked: int
    unmarked: Mapping[UnmarkedReason, int]
    mean_percent: Decimal | None
    pass_rate: Decimal | None
    pass_percent: int
    distribution: tuple[int, ...]
    """Marked booklets per 10-point band, 0-10 % first (``analytics.band``)."""
    answers_compared: int
    """Approved answers that had an AI mark."""
    answers_changed: int

    @property
    def changed_share(self) -> Decimal | None:
        return rate(self.answers_changed, self.answers_compared)


def summarize(booklets: Sequence[FrozenBooklet], pass_percent: int) -> MarksSummary:
    marked = [(b.total, b.max_marks) for b in booklets if is_marked(b) and b.total is not None]
    percent_sum = Decimal(0)
    passed = 0
    bands = [0] * BANDS
    for total, max_marks in marked:
        percent_sum += total * _HUNDRED / max_marks
        if passes(max(total, Decimal(0)), max_marks, pass_percent):
            passed += 1
        bands[band(total, max_marks)] += 1
    unmarked = dict.fromkeys(UnmarkedReason, 0)
    for b in booklets:
        if b.reason is not None:
            unmarked[b.reason] += 1
    compared = [
        a
        for b in booklets
        if b.outcome is FrozenOutcome.APPROVED
        for a in b.answers
        if a.sme_mark is not None and a.ai_mark is not None
    ]
    return MarksSummary(
        booklets=len(booklets),
        marked=len(marked),
        unmarked=MappingProxyType(unmarked),
        mean_percent=mean_percent(max(percent_sum, Decimal(0)), len(marked)),
        pass_rate=rate(passed, len(marked)),
        pass_percent=pass_percent,
        distribution=tuple(bands),
        answers_compared=len(compared),
        answers_changed=sum(1 for a in compared if changed(a)),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class MarksQuery:
    """``text`` matches a roll number from its start or a name anywhere in it (any case);
    ``outcome`` keeps approved or unmarked booklets; ``offset`` and ``limit`` page the rows."""

    text: str = ""
    outcome: FrozenOutcome | None = None
    offset: int = 0
    limit: int = PAGE_MAX

    def __post_init__(self) -> None:
        if len(self.text) > TEXT_MAX:
            raise InvariantError(f"the filter is at most {TEXT_MAX} characters")
        if self.offset < 0 or not 1 <= self.limit <= PAGE_MAX:
            raise InvariantError(f"a page holds 1 to {PAGE_MAX} rows")

    def keeps(self, *, name: str, usn: str, outcome: FrozenOutcome) -> bool:
        if self.outcome is not None and outcome is not self.outcome:
            return False
        text = self.text.strip().casefold()
        return not text or usn.casefold().startswith(text) or text in name.casefold()


__all__ = [
    "PAGE_MAX",
    "TEXT_MAX",
    "MarksQuery",
    "MarksSummary",
    "booklet_percent",
    "changed",
    "is_marked",
    "summarize",
]
