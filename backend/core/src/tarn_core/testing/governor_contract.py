"""The Governor's dashboard figures (P39; D249, D250, D261) on one scenario, for every
``AnalyticsRepository`` and the attention list of every ``OverviewRepository``: the in-memory
twins and PostgreSQL's SQL aggregates must give the same answers.

``build`` makes, in the clock's academic year (``year``):

- u1 frozen at the year's first instant (UTC): 30/50 (60 %), 20/50 (40 %, passes exactly),
  19.5/50 (39 %), one absent booklet (unmarked);
- u2 frozen one hour before ``now``: 45/60 (75 %), 10/60 (16.67 %);
- u3 frozen one second before the year started: 50/50, never counted this year;
- u4 submitted at t0 - 2 h and u5 submitted at t0 - 5 h, returned and resubmitted at t0 - 1 h
  (latest submission counts: u4 is older); their marks are nowhere in the figures;
- u6 open, due yesterday (overdue); u7 open, due today (not overdue); u8 open, due 3 days ago.

This year: 2 frozen units, 5 marked, 1 unmarked, mean (60 + 40 + 39 + 75 + 16.67) / 5 =
46.1 %, 3 pass at 40 % (60.0 %). Test code that lives in the package so adapters reuse it."""

from dataclasses import dataclass, replace
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

from tarn_core.domain.analytics import YearMarks
from tarn_core.domain.assignments import AcademicYear, academic_year_of
from tarn_core.domain.overview import AttentionKind
from tarn_core.domain.unit import (
    FrozenBooklet,
    FrozenOutcome,
    FrozenSheet,
    FrozenUnit,
    UnitState,
    UnitSubmission,
    UnmarkedReason,
)
from tarn_core.ids import BookletId, UnitId, UnitSubmissionId
from tarn_core.ports.repositories import AnalyticsRepository, OverviewRepository
from tarn_core.testing.builders import Backend, CollegeFixture, ci_shaped_blueprint, unit_for

_FROZEN_THIS_YEAR = (
    # (key, frozen at (None = the year's start), max, totals; None = unmarked)
    ("u1", None, "50", ("30", "20", "19.5", None)),
    ("u2", "recent", "60", ("45", "10")),
)


@dataclass
class Scenario:
    college: CollegeFixture
    units: dict[str, UnitId]
    year: AcademicYear
    now: datetime


def build(mem: Backend, college: CollegeFixture) -> Scenario:
    cid = college.id
    admin = college.admin.id
    owner = college.teacher.id
    paper = ci_shaped_blueprint(mem, college)
    now = mem.runtime.clock.now()
    today = now.date()
    year = academic_year_of(today)
    year_start = datetime.combine(year.start, time.min, tzinfo=UTC)
    units = {
        key: unit_for(mem, cid, paper.id, owner_id=owner, year=f"20{number:02d}")
        for number, key in enumerate(("u1", "u2", "u3", "u4", "u5", "u6", "u7", "u8"), start=10)
    }

    def set_unit(key: str, **changes: object) -> None:
        unit = mem.units.get(cid, units[key])
        mem.units.save(cid, replace(unit, version=unit.version + 1, **changes))  # type: ignore[arg-type]

    def submit(key: str, at: datetime) -> UnitSubmission:
        submission = UnitSubmission(
            id=UnitSubmissionId(mem.ids.new()),
            college_id=cid,
            unit_id=units[key],
            submitted_by=owner,
            submitted_at=at,
        )
        mem.units.save_submission(cid, submission)
        set_unit(key, state=UnitState.SUBMITTED)
        return submission

    def booklet(total: str | None, max_marks: str, at: datetime) -> FrozenBooklet:
        student = college.students[0].id
        if total is None:
            return FrozenBooklet(
                booklet_id=BookletId(mem.ids.new()),
                student_id=student,
                paper_id=paper.id,
                paper_version=paper.meta.version,
                outcome=FrozenOutcome.UNMARKED,
                reason=UnmarkedReason.ABSENT,
                note="",
                total=None,
                max_marks=Decimal(max_marks),
                sheets=(),
                answers=(),
            )
        return FrozenBooklet(
            booklet_id=BookletId(mem.ids.new()),
            student_id=student,
            paper_id=paper.id,
            paper_version=paper.meta.version,
            outcome=FrozenOutcome.APPROVED,
            reason=None,
            note="",
            total=Decimal(total),
            max_marks=Decimal(max_marks),
            sheets=(
                FrozenSheet(
                    version=1,
                    total=Decimal(total),
                    max_marks=Decimal(max_marks),
                    issued_by=owner,
                    issued_at=at,
                    note="",
                    pdf_key=None,
                ),
            ),
            answers=(),
        )

    def freeze(key: str, at: datetime, max_marks: str, totals: tuple[str | None, ...]) -> None:
        submission = submit(key, at - timedelta(days=1))
        set_unit(key, state=UnitState.FROZEN)
        mem.units.save_frozen(
            cid,
            FrozenUnit(
                college_id=cid,
                unit_id=units[key],
                unit_code=mem.units.get(cid, units[key]).code,
                year=mem.units.get(cid, units[key]).year,
                subject_id=paper.subject_id,
                subject_code="SUB",
                subject_name="Subject",
                submission_id=submission.id,
                frozen_by=admin,
                frozen_at=at,
                papers=(),
                booklets=tuple(booklet(t, max_marks, at) for t in totals),
            ),
        )

    for key, when, max_marks, totals in _FROZEN_THIS_YEAR:
        at = year_start if when is None else now - timedelta(hours=1)
        freeze(key, at, max_marks, totals)
    freeze("u3", year_start - timedelta(seconds=1), "50", ("50",))

    submit("u4", now - timedelta(hours=2))
    first = submit("u5", now - timedelta(hours=5))
    mem.units.save_submission(
        cid,
        replace(
            first, returned_by=admin, returned_at=now - timedelta(hours=4), return_note="Recheck"
        ),
    )
    set_unit("u5", state=UnitState.OPEN)
    submit("u5", now - timedelta(hours=1))
    set_unit("u6", due_date=today - timedelta(days=1))
    set_unit("u7", due_date=today)
    set_unit("u8", due_date=today - timedelta(days=3))
    return Scenario(college=college, units=units, year=year, now=now)


def check_marks(analytics: AnalyticsRepository, s: Scenario) -> None:
    cid = s.college.id
    marks = analytics.year_marks(cid, s.year, 40)
    assert (marks.frozen_units, marks.marked, marks.unmarked, marks.passed) == (2, 5, 1, 3)
    assert abs(marks.percent_sum - (Decimal(230) + Decimal(2) / 3)) < Decimal("0.0001")
    assert marks.mean_percent == Decimal("46.1")
    assert marks.pass_rate == Decimal("60.0")
    # The pass percentage changes the figure, never a record (D250).
    assert analytics.year_marks(cid, s.year, 75).passed == 1
    assert analytics.year_marks(cid, s.year, 39).passed == 4
    assert analytics.year_marks(cid, s.year, 40) == marks
    # Last year holds only u3 (frozen a second before this year began).
    last = AcademicYear(start=s.year.start.replace(year=s.year.start.year - 1), end=s.year.start)
    assert analytics.year_marks(cid, last, 40) == YearMarks(
        frozen_units=1, marked=1, percent_sum=Decimal(100), passed=1
    )


def check_attention(overview: OverviewRepository, s: Scenario) -> None:
    cid = s.college.id
    found = list(overview.attention(cid, s.now.date(), 25))
    assert [(a.kind, a.unit_id) for a in found] == [
        (AttentionKind.SUBMITTED, s.units["u4"]),  # its latest submission is the older one
        (AttentionKind.SUBMITTED, s.units["u5"]),
        (AttentionKind.OVERDUE, s.units["u8"]),  # the soonest due first
        (AttentionKind.OVERDUE, s.units["u6"]),
    ]
    assert found[0].submitted_at == s.now - timedelta(hours=2)
    assert found[1].submitted_at == s.now - timedelta(hours=1)
    assert found[2].submitted_at is None
    # At most ``limit`` of each kind.
    short = list(overview.attention(cid, s.now.date(), 1))
    assert [a.unit_id for a in short] == [s.units["u4"], s.units["u8"]]
