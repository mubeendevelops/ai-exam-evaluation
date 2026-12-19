"""The Governor's portal (Stage H): ``/api/v1/governor``. P39: the dashboard's figures; P41: the
SME workload (``view_workload``, D258, D268: counts and days, never marks). Marks come from
frozen records only (D249); ``view_marks`` is never the admin's (D167, D248)."""

from decimal import Decimal

from fastapi import APIRouter

from tarn_api.backends import unit_of_work
from tarn_api.schemas import (
    AcademicYearOut,
    AttentionOut,
    ErrorOut,
    GovernorSummaryOut,
    WorkloadOut,
    WorkloadRowOut,
    WorkloadTotalsOut,
)
from tarn_api.security import BackendsDep, PrincipalDep, current_user
from tarn_core.domain.personas import Capability

router = APIRouter(
    prefix="/api/v1/governor",
    tags=["governor"],
    responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}},
)


def _figure(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


@router.get(
    "/summary",
    response_model=GovernorSummaryOut,
    summary="The Governor's dashboard",
    description="Units waiting for sign-off and overdue; for the units frozen this academic "
    "year (1 July start, UTC dates): how many, booklets marked and unmarked, the college mean "
    "and the pass rate at the college's pass percentage (frozen records only, D249, D250); "
    "open report requests (0 until P43); the 'Needs your attention' list (D261).",
)
def summary(who: PrincipalDep, backends: BackendsDep) -> GovernorSummaryOut:
    with unit_of_work(backends, who.college_id) as unit:
        current_user(unit, who, Capability.VIEW_MARKS)
        found = unit.governor.summary(who.college_id, who.user_id)
    return GovernorSummaryOut(
        academic_year=AcademicYearOut(
            start=found.year.start, end=found.year.end, label=found.year.label
        ),
        units_waiting=found.units_waiting,
        overdue_units=found.overdue_units,
        frozen_this_year=found.frozen_this_year,
        booklets_marked=found.booklets_marked,
        booklets_unmarked=found.booklets_unmarked,
        mean_percent=_figure(found.mean_percent),
        pass_rate=_figure(found.pass_rate),
        pass_percent=found.pass_percent,
        open_report_requests=found.open_report_requests,
        attention=[
            AttentionOut(
                kind=a.kind.value,
                unit_id=a.unit_id,
                code=a.code,
                year=a.year,
                paper_title=a.paper_title,
                subject_name=a.subject_name,
                owner_name=a.owner_name,
                due_date=a.due_date,
                submitted_at=a.submitted_at,
            )
            for a in found.attention
        ],
    )


@router.get(
    "/workload",
    response_model=WorkloadOut,
    summary="Every SME's workload",
    description="Per SME (not removed), by name: status (D207), units by state, overdue and "
    "pending booklets (D209), units handed in, on-time rate and average turnaround (D240's "
    "rules); credit follows the current owner (D163). Totals pooled over the rows. No marks.",
)
def workload(who: PrincipalDep, backends: BackendsDep) -> WorkloadOut:
    with unit_of_work(backends, who.college_id) as unit:
        current_user(unit, who, Capability.VIEW_WORKLOAD)
        found = unit.governor.workload(who.college_id, who.user_id)
    totals = found.totals
    return WorkloadOut(
        smes=[
            WorkloadRowOut(
                user_id=r.progress.user_id,
                display_name=r.progress.display_name,
                status=r.progress.status.value,
                open_units=r.progress.open_units,
                submitted_units=r.handed.submitted,
                frozen_units=r.handed.frozen,
                overdue_units=r.progress.overdue_units,
                booklets_pending=r.progress.pending,
                heavy_load=r.progress.heavy_load,
                handed_in=r.handed.handed_in,
                on_time_rate=_figure(r.handed.on_time_rate),
                average_turnaround_days=_figure(r.handed.average_turnaround_days),
            )
            for r in found.rows
        ],
        totals=WorkloadTotalsOut(
            open_units=found.open_units,
            submitted_units=totals.submitted,
            frozen_units=totals.frozen,
            overdue_units=found.overdue_units,
            booklets_pending=found.booklets_pending,
            handed_in=totals.handed_in,
            on_time_rate=_figure(totals.on_time_rate),
            average_turnaround_days=_figure(totals.average_turnaround_days),
        ),
    )
