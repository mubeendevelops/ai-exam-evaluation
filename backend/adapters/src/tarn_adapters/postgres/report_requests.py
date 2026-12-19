"""``ReportRequestRepository`` on PostgreSQL (P43): the ``report_requests`` table (0026).

College RLS scopes every statement; each also names the college. An answer updates the row
only while it is still ``requested`` at the version before (one statement, so two answers at
once cannot both win); the app role may update only the answering columns."""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import Connection, Row, func, insert, select, update

from tarn_adapters.postgres import metadata as m
from tarn_core.domain.report_request import ReportPurpose, ReportRequest, ReportRequestState
from tarn_core.errors import NotFoundError, StaleWriteError, TenantViolationError
from tarn_core.ids import CollegeId, ReportRequestId, UserId


def _request(r: Row[Any]) -> ReportRequest:
    return ReportRequest(
        id=ReportRequestId(r.id),
        college_id=CollegeId(r.college_id),
        title=r.title,
        purpose=ReportPurpose(r.purpose),
        scope=r.scope,
        period_from=r.period_from,
        period_to=r.period_to,
        needed_by=r.needed_by,
        note=r.note,
        requested_by=UserId(r.requested_by),
        requested_at=r.requested_at,
        state=ReportRequestState(r.state),
        passed_to_name=r.passed_to_name,
        passed_to_role=r.passed_to_role,
        decline_note=r.decline_note,
        closed_by=None if r.closed_by is None else UserId(r.closed_by),
        closed_at=r.closed_at,
        version=r.version,
    )


class PgReportRequestRepository:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def get(self, college_id: CollegeId, request_id: ReportRequestId) -> ReportRequest:
        t = m.report_requests
        row = self._conn.execute(
            select(t).where(t.c.college_id == college_id, t.c.id == request_id)
        ).first()
        if row is None:
            raise NotFoundError(f"report request {request_id}")
        return _request(row)

    def list(
        self, college_id: CollegeId, *, state: ReportRequestState | None = None
    ) -> Sequence[ReportRequest]:
        t = m.report_requests
        stmt = select(t).where(t.c.college_id == college_id)
        if state is not None:
            stmt = stmt.where(t.c.state == state.value)
        return [_request(r) for r in self._conn.execute(stmt.order_by(t.c.seq))]

    def count(self, college_id: CollegeId, state: ReportRequestState) -> int:
        t = m.report_requests
        found = self._conn.execute(
            select(func.count()).where(t.c.college_id == college_id, t.c.state == state.value)
        ).scalar_one()
        return int(found)

    def save(self, college_id: CollegeId, request: ReportRequest) -> None:
        if request.college_id != college_id:
            raise TenantViolationError("report request of another college")
        t = m.report_requests
        if request.version == 1:
            self._conn.execute(
                insert(t).values(
                    college_id=college_id,
                    id=request.id,
                    title=request.title,
                    purpose=request.purpose.value,
                    scope=request.scope,
                    period_from=request.period_from,
                    period_to=request.period_to,
                    needed_by=request.needed_by,
                    note=request.note,
                    requested_by=request.requested_by,
                    requested_at=request.requested_at,
                    state=request.state.value,
                )
            )
            return
        changed = self._conn.execute(
            update(t)
            .where(
                t.c.college_id == college_id,
                t.c.id == request.id,
                t.c.version == request.version - 1,
                t.c.state == ReportRequestState.REQUESTED.value,
            )
            .values(
                state=request.state.value,
                passed_to_name=request.passed_to_name,
                passed_to_role=request.passed_to_role,
                decline_note=request.decline_note,
                closed_by=request.closed_by,
                closed_at=request.closed_at,
                version=request.version,
            )
        )
        if changed.rowcount != 1:
            raise StaleWriteError("the report request changed since it was loaded")
