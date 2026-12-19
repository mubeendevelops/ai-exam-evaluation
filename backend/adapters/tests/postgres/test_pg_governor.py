"""The Governor's dashboard figures on PostgreSQL (P39, migration 0023; D249, D250, D261): the
shared scenario computed by SQL aggregates as ``tarn_app`` under row-level security; another
college's frozen records and units never enter a figure; the pass percentage is a whole
number from 1 to 100, 40 by default, kept by the college repository."""

from dataclasses import replace

import psycopg
import pytest

from tarn_adapters.postgres.testing import Opener, TestDatabase, new_college
from tarn_core.domain.analytics import YearMarks
from tarn_core.testing.governor_contract import build, check_attention, check_marks

pytestmark = pytest.mark.integration


def test_the_figures_on_postgres_match_the_hand_counts(session: Opener) -> None:
    a = new_college(session, "GVA")
    b = new_college(session, "GVB")
    with session(a.id) as s:
        scenario = build(s, a)
        check_marks(s.analytics, scenario)
        check_attention(s.overview, scenario)
    with session(b.id) as s:
        # B has nothing yet; then the same scenario, counted on its own.
        assert s.analytics.year_marks(b.id, scenario.year, 40) == YearMarks()
        assert list(s.overview.attention(b.id, scenario.now.date(), 25)) == []
        check_marks(s.analytics, build(s, b))
    with session(a.id) as s:
        check_marks(s.analytics, scenario)


def test_another_colleges_id_shows_nothing(session: Opener) -> None:
    a = new_college(session, "GVC")
    b = new_college(session, "GVD")
    with session(a.id) as s:
        scenario = build(s, a)
    with session(b.id) as s:
        # B's session asks for A's college id: row-level security leaves nothing.
        assert s.analytics.year_marks(a.id, scenario.year, 40) == YearMarks()
        assert list(s.overview.attention(a.id, scenario.now.date(), 25)) == []


def test_the_pass_percentage_column(session: Opener, test_database: TestDatabase) -> None:
    a = new_college(session, "GVE")
    with session(a.id) as s:
        assert s.colleges.get(a.id).pass_percent == 40
        s.colleges.save(replace(s.colleges.get(a.id), pass_percent=55))
    with session(a.id) as s:
        assert s.colleges.get(a.id).pass_percent == 55
    with test_database.app(a.id) as conn:
        for bad in (0, 101):
            with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
                conn.execute("UPDATE colleges SET pass_percent = %s", (bad,))
