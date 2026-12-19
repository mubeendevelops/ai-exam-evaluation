"""``ReportRequestRepository`` in memory (P43), like the ``report_requests`` table (0026):
partitioned by college; an update only moves a waiting request one version on."""

from collections.abc import Sequence

from tarn_core.domain.report_request import ReportRequest, ReportRequestState
from tarn_core.errors import NotFoundError, StaleWriteError, TenantViolationError
from tarn_core.ids import CollegeId, ReportRequestId
from tarn_core.testing.memory_repositories import TenantLog


class MemoryReportRequestRepository:
    def __init__(self, log: TenantLog) -> None:
        self._log = log
        self._rows: dict[CollegeId, dict[ReportRequestId, ReportRequest]] = {}

    def _of(self, college_id: CollegeId) -> dict[ReportRequestId, ReportRequest]:
        self._log.touch(college_id)
        return self._rows.setdefault(college_id, {})

    def get(self, college_id: CollegeId, request_id: ReportRequestId) -> ReportRequest:
        found = self._of(college_id).get(request_id)
        if found is None:
            raise NotFoundError(f"report request {request_id}")
        return found

    def list(
        self, college_id: CollegeId, *, state: ReportRequestState | None = None
    ) -> Sequence[ReportRequest]:
        rows = [r for r in self._of(college_id).values() if state is None or r.state is state]
        # Insertion order is creation order (like the table's seq).
        return rows

    def count(self, college_id: CollegeId, state: ReportRequestState) -> int:
        return sum(1 for r in self._of(college_id).values() if r.state is state)

    def save(self, college_id: CollegeId, request: ReportRequest) -> None:
        if request.college_id != college_id:
            raise TenantViolationError("report request of another college")
        rows = self._of(college_id)
        stored = rows.get(request.id)
        if stored is None:
            if request.version != 1:
                raise StaleWriteError("a new report request starts at version 1")
        elif not stored.waiting or request.version != stored.version + 1:
            raise StaleWriteError("the report request changed since it was loaded")
        rows[request.id] = request
