"""The Governor's portal (Stage H): ``/api/v1/governor``. P39: the dashboard's figures. Marks
come from frozen records only (D249); ``view_marks`` is never the admin's (D167, D248)."""

from decimal import Decimal

from fastapi import APIRouter

from tarn_api.backends import unit_of_work
from tarn_api.schemas import AcademicYearOut, AttentionOut, ErrorOut, GovernorSummaryOut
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
