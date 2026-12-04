"""The Governor's dashboard (Stage H, P39; D247-D250, D261).

Figures for the whole college: units waiting for sign-off, overdue units, and from **frozen
records only** (D249) the units frozen this academic year, the booklets marked in them, the
college mean and the pass rate at the college's pass percentage (D250). Open and submitted
units never enter a mark figure. The repositories count in the store; this service checks
the capability (``view_marks``, never the admin's, D167) and puts names to ids."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from tarn_core.domain.assignments import AcademicYear, academic_year_of
from tarn_core.domain.blueprint import ExamBlueprint
from tarn_core.domain.content import Subject
from tarn_core.domain.overview import (
    ATTENTION_LIMIT,
    AttentionKind,
    HandedIn,
    SmeWorkload,
    pooled,
)
from tarn_core.domain.personas import Capability
from tarn_core.domain.report_request import ReportRequestState
from tarn_core.ids import CollegeId, UnitId, UserId
from tarn_core.ports.repositories import (
    AnalyticsRepository,
    CollegeRepository,
    ContentRepository,
    OverviewRepository,
    ReportRequestRepository,
    UserRepository,
)
from tarn_core.services._support import Runtime
from tarn_core.services.access import require


@dataclass(frozen=True, slots=True, kw_only=True)
class AttentionRow:
    kind: AttentionKind
    unit_id: UnitId
    code: str
    year: str
    paper_title: str | None
    subject_name: str | None
    """None when the paper or subject was deleted (possible only after a freeze, D166)."""
    owner_name: str
    due_date: date
    submitted_at: datetime | None


@dataclass(frozen=True, slots=True, kw_only=True)
class GovernorSummary:
    year: AcademicYear
    units_waiting: int
    """Submitted units, waiting for the Governor's sign-off."""
    overdue_units: int
    frozen_this_year: int
    booklets_marked: int
    booklets_unmarked: int
    mean_percent: Decimal | None
    pass_rate: Decimal | None
    pass_percent: int
    open_report_requests: int
    """Report requests the admin has not answered yet (P43)."""
    attention: Sequence[AttentionRow]


@dataclass(frozen=True, slots=True, kw_only=True)
class Workload:
    """The Governor's SME Workload (P41, D258, D268): one row per live SME by name, and the
    totals over them. No marks."""

    rows: tuple[SmeWorkload, ...]
    totals: HandedIn
    open_units: int
    overdue_units: int
    booklets_pending: int


class GovernorService:
    def __init__(
        self,
        *,
        overview: OverviewRepository,
        analytics: AnalyticsRepository,
        colleges: CollegeRepository,
        users: UserRepository,
        content: ContentRepository,
        runtime: Runtime,
        report_requests: ReportRequestRepository,
    ) -> None:
        self._overview = overview
        self._report_requests = report_requests
        self._analytics = analytics
        self._colleges = colleges
        self._users = users
        self._content = content
        self._rt = runtime

    def summary(self, college_id: CollegeId, actor_id: UserId) -> GovernorSummary:
        """The dashboard (P39): the academic year of the clock's UTC date (D216, O160)."""
        require(self._users.get(college_id, actor_id), Capability.VIEW_MARKS)
        today = self._rt.clock.now().date()
        year = academic_year_of(today)
        pass_percent = self._colleges.get(college_id).pass_percent
        units = self._overview.unit_counts(college_id, today)
        marks = self._analytics.year_marks(college_id, year, pass_percent)
        return GovernorSummary(
            year=year,
            units_waiting=units.submitted,
            overdue_units=units.overdue,
            frozen_this_year=marks.frozen_units,
            booklets_marked=marks.marked,
            booklets_unmarked=marks.unmarked,
            mean_percent=marks.mean_percent,
            pass_rate=marks.pass_rate,
            pass_percent=pass_percent,
            open_report_requests=self._report_requests.count(
                college_id, ReportRequestState.REQUESTED
            ),
            attention=self._attention(college_id, today),
        )

    def _attention(self, college_id: CollegeId, today: date) -> list[AttentionRow]:
        found = self._overview.attention(college_id, today, ATTENTION_LIMIT)
        if not found:
            return []
        papers = {p.id: p.title for p in self._content.latest(college_id, ExamBlueprint)}
        subjects = {s.id: s.name for s in self._content.latest(college_id, Subject)}
        owners = {u.id: u.display_name for u in self._users.list(college_id)}
        return [
            AttentionRow(
                kind=a.kind,
                unit_id=a.unit_id,
                code=a.code,
                year=a.year,
                paper_title=papers.get(a.paper_id),
                subject_name=subjects.get(a.subject_id),
                owner_name=owners.get(a.owner_id, "Unknown"),
                due_date=a.due_date,
                submitted_at=a.submitted_at,
            )
            for a in found
        ]

    def workload(self, college_id: CollegeId, actor_id: UserId) -> Workload:
        """Per SME (not removed): status (D207), units by state, overdue and pending (D209,
        as the admin's progress report), units handed in, on time and turnaround (D240's
        rules, as My Reports). Credit follows the current owner (D163)."""
        require(self._users.get(college_id, actor_id), Capability.VIEW_WORKLOAD)
        today = self._rt.clock.now().date()
        handed = self._overview.handed_in_by_owner(college_id)
        rows = tuple(
            SmeWorkload(progress=p, handed=handed.get(p.user_id, HandedIn()))
            for p in self._overview.sme_progress(college_id, today)
        )
        return Workload(
            rows=rows,
            totals=pooled(r.handed for r in rows),
            open_units=sum(r.progress.open_units for r in rows),
            overdue_units=sum(r.progress.overdue_units for r in rows),
            booklets_pending=sum(r.progress.pending for r in rows),
        )
