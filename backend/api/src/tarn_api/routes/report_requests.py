"""Report requests (P43, D255): ``/api/v1/report-requests``. The Governor (``request_reports``)
asks for a report and withdraws a waiting one; the admin (``handle_report_requests``) marks it
initiated or declines it. Both list and read every request of their college; another college's
request is 404 like a missing one. Writes name the version they were loaded at (409 if stale or
already answered)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from tarn_api.backends import Unit, unit_of_work
from tarn_api.schemas import (
    ErrorOut,
    ReportDeclineIn,
    ReportInitiateIn,
    ReportPersonOut,
    ReportRequestIn,
    ReportRequestOut,
    ReportStateName,
    ReportVersionIn,
)
from tarn_api.security import BackendsDep, PrincipalDep, current_user
from tarn_core.domain.personas import Capability
from tarn_core.domain.report_request import ReportPurpose, ReportRequest, ReportRequestState
from tarn_core.errors import NotFoundError
from tarn_core.ids import CollegeId, ReportRequestId, UserId

router = APIRouter(
    prefix="/api/v1/report-requests",
    tags=["report requests"],
    responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}},
)

_READERS = (Capability.REQUEST_REPORTS, Capability.HANDLE_REPORT_REQUESTS)


def _person(unit: Unit, college_id: CollegeId, user_id: UserId) -> ReportPersonOut:
    try:
        name = unit.scope.users.get(college_id, user_id).display_name
    except NotFoundError:
        name = "Unknown"
    return ReportPersonOut(id=user_id, name=name)


def report_request_out(unit: Unit, college_id: CollegeId, r: ReportRequest) -> ReportRequestOut:
    return ReportRequestOut(
        id=r.id,
        title=r.title,
        purpose=r.purpose.value,
        scope=r.scope,
        period_from=r.period_from,
        period_to=r.period_to,
        needed_by=r.needed_by,
        note=r.note,
        state=r.state.value,
        requested_by=_person(unit, college_id, r.requested_by),
        requested_at=r.requested_at,
        passed_to_name=r.passed_to_name,
        passed_to_role=r.passed_to_role,
        decline_note=r.decline_note,
        closed_by=None if r.closed_by is None else _person(unit, college_id, r.closed_by),
        closed_at=r.closed_at,
        version=r.version,
    )


@router.get(
    "",
    response_model=list[ReportRequestOut],
    summary="The college's report requests: waiting ones first, then the newest",
)
def list_requests(
    who: PrincipalDep,
    backends: BackendsDep,
    state: Annotated[ReportStateName | None, Query()] = None,
) -> list[ReportRequestOut]:
    with unit_of_work(backends, who.college_id) as unit:
        current_user(unit, who, *_READERS)
        found = unit.report_requests.list(
            who.college_id,
            who.user_id,
            state=None if state is None else ReportRequestState(state),
        )
        return [report_request_out(unit, who.college_id, r) for r in found]


@router.post(
    "",
    response_model=ReportRequestOut,
    status_code=status.HTTP_201_CREATED,
    responses={422: {"model": ErrorOut}},
    summary="Ask the admin to file a report (Governor)",
)
def create(body: ReportRequestIn, who: PrincipalDep, backends: BackendsDep) -> ReportRequestOut:
    with unit_of_work(backends, who.college_id) as unit:
        current_user(unit, who, Capability.REQUEST_REPORTS)
        made = unit.report_requests.create(
            who.college_id,
            who.user_id,
            title=body.title,
            purpose=ReportPurpose(body.purpose),
            scope=body.scope,
            period_from=body.period_from,
            period_to=body.period_to,
            needed_by=body.needed_by,
            note=body.note,
        )
        return report_request_out(unit, who.college_id, made)


@router.get(
    "/{report_request_id}",
    response_model=ReportRequestOut,
    responses={404: {"model": ErrorOut}},
    summary="One report request",
)
def get(report_request_id: UUID, who: PrincipalDep, backends: BackendsDep) -> ReportRequestOut:
    with unit_of_work(backends, who.college_id) as unit:
        current_user(unit, who, *_READERS)
        found = unit.report_requests.get(
            who.college_id, who.user_id, ReportRequestId(report_request_id)
        )
        return report_request_out(unit, who.college_id, found)


_WRITES = {404: {"model": ErrorOut}, 409: {"model": ErrorOut}, 422: {"model": ErrorOut}}


@router.post(
    "/{report_request_id}/withdraw",
    response_model=ReportRequestOut,
    responses=_WRITES,  # type: ignore[arg-type]
    summary="Take back a waiting request (Governor)",
)
def withdraw(
    report_request_id: UUID, body: ReportVersionIn, who: PrincipalDep, backends: BackendsDep
) -> ReportRequestOut:
    with unit_of_work(backends, who.college_id) as unit:
        current_user(unit, who, Capability.REQUEST_REPORTS)
        closed = unit.report_requests.withdraw(
            who.college_id,
            who.user_id,
            ReportRequestId(report_request_id),
            expected_version=body.expected_version,
        )
        return report_request_out(unit, who.college_id, closed)


@router.post(
    "/{report_request_id}/initiate",
    response_model=ReportRequestOut,
    responses=_WRITES,  # type: ignore[arg-type]
    summary="Record that the filing was passed to someone (admin)",
)
def initiate(
    report_request_id: UUID, body: ReportInitiateIn, who: PrincipalDep, backends: BackendsDep
) -> ReportRequestOut:
    with unit_of_work(backends, who.college_id) as unit:
        current_user(unit, who, Capability.HANDLE_REPORT_REQUESTS)
        closed = unit.report_requests.initiate(
            who.college_id,
            who.user_id,
            ReportRequestId(report_request_id),
            passed_to_name=body.passed_to_name,
            passed_to_role=body.passed_to_role,
            expected_version=body.expected_version,
        )
        return report_request_out(unit, who.college_id, closed)


@router.post(
    "/{report_request_id}/decline",
    response_model=ReportRequestOut,
    responses=_WRITES,  # type: ignore[arg-type]
    summary="Decline a request with a note (admin)",
)
def decline(
    report_request_id: UUID, body: ReportDeclineIn, who: PrincipalDep, backends: BackendsDep
) -> ReportRequestOut:
    with unit_of_work(backends, who.college_id) as unit:
        current_user(unit, who, Capability.HANDLE_REPORT_REQUESTS)
        closed = unit.report_requests.decline(
            who.college_id,
            who.user_id,
            ReportRequestId(report_request_id),
            note=body.note,
            expected_version=body.expected_version,
        )
        return report_request_out(unit, who.college_id, closed)
