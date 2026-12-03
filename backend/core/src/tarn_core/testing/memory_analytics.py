"""The Governor's figures (P39) computed in plain Python over the in-memory frozen records. The
PostgreSQL adapter computes the same with SQL aggregates; ``analytics_contract`` runs one
scenario against both."""

from datetime import UTC
from decimal import Decimal

from tarn_core.domain.analytics import YearMarks, passes, percent
from tarn_core.domain.assignments import AcademicYear
from tarn_core.domain.unit import FrozenOutcome
from tarn_core.ids import CollegeId
from tarn_core.testing.memory_repositories import MemoryUnitRepository


class MemoryAnalyticsRepository:
    def __init__(self, *, units: MemoryUnitRepository) -> None:
        self._units = units

    def year_marks(self, college_id: CollegeId, year: AcademicYear, pass_percent: int) -> YearMarks:
        records = [
            r
            for r in self._units.frozen_records(college_id)
            if r.frozen_at.astimezone(UTC).date() in year
        ]
        marked = [
            b
            for r in records
            for b in r.booklets
            if b.outcome is FrozenOutcome.APPROVED and b.total is not None and b.max_marks > 0
        ]
        return YearMarks(
            frozen_units=len(records),
            marked=len(marked),
            unmarked=sum(
                1 for r in records for b in r.booklets if b.outcome is FrozenOutcome.UNMARKED
            ),
            percent_sum=sum(
                (percent(b.total, b.max_marks) for b in marked if b.total is not None),
                Decimal(0),
            ),
            passed=sum(
                1
                for b in marked
                if b.total is not None and passes(b.total, b.max_marks, pass_percent)
            ),
        )
