"""``AnalyticsRepository`` on PostgreSQL (P39, D249, D261): the Governor's figures from frozen
records only, one aggregate query each (``count(*) FILTER``, ``sum``), never booklets loaded
and counted in Python. College row-level security applies like everywhere (the explicit
``college_id`` conditions are the second line). The pass rule is the core's
(``analytics.passes``: ``total * 100 >= pass_percent * max``, exact numerics)."""

from datetime import UTC, date, datetime, time
from decimal import Decimal

from sqlalchemy import Connection, and_, func, select

from tarn_adapters.postgres import metadata as m
from tarn_core.domain.analytics import YearMarks, check_pass_percent
from tarn_core.domain.assignments import AcademicYear
from tarn_core.domain.unit import FrozenOutcome
from tarn_core.ids import CollegeId


def _start_of(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=UTC)


class PgAnalyticsRepository:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def year_marks(self, college_id: CollegeId, year: AcademicYear, pass_percent: int) -> YearMarks:
        check_pass_percent(pass_percent)
        fu, fb = m.frozen_units, m.frozen_booklets
        # UTC dates (O160): a unit frozen at 00:30 IST on 1 July belongs to the year before.
        in_year = and_(
            fu.c.college_id == college_id,
            fu.c.frozen_at >= _start_of(year.start),
            fu.c.frozen_at < _start_of(year.end),
        )
        units = self._conn.execute(select(func.count()).select_from(fu).where(in_year)).scalar_one()
        marked = and_(
            fb.c.outcome == FrozenOutcome.APPROVED.value,
            fb.c.total.is_not(None),
            fb.c.max_marks > 0,
        )
        row = self._conn.execute(
            select(
                func.count().filter(marked).label("marked"),
                func.count().filter(fb.c.outcome == FrozenOutcome.UNMARKED.value).label("unmarked"),
                func.coalesce(func.sum(fb.c.total * 100 / fb.c.max_marks).filter(marked), 0).label(
                    "percent_sum"
                ),
                func.count()
                .filter(and_(marked, fb.c.total * 100 >= pass_percent * fb.c.max_marks))
                .label("passed"),
            )
            .select_from(
                fb.join(fu, and_(fu.c.college_id == fb.c.college_id, fu.c.unit_id == fb.c.unit_id))
            )
            .where(in_year, fb.c.college_id == college_id)
        ).one()
        return YearMarks(
            frozen_units=units,
            marked=row.marked,
            unmarked=row.unmarked,
            percent_sum=Decimal(row.percent_sum),
            passed=row.passed,
        )
