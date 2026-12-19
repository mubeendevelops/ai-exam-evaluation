"""P44 item 1: row-level security on what Stage H added (migrations 0023-0026), checked with
raw SQL as the application role: ``colleges.pass_percent``, ``report_requests`` and the
notices' ``report_request_id``. The tables themselves are also in the generic crafted-query
tests of ``test_pg_security.py`` (``COLLEGE_TABLES``)."""

import psycopg
import pytest
from psycopg import errors

from tarn_adapters.postgres import metadata as m
from tarn_adapters.postgres.testing import TestDatabase, World

pytestmark = pytest.mark.integration

STAGE_H_COLUMNS = {
    ("colleges", "pass_percent"),
    ("notifications", "report_request_id"),
    *(("report_requests", c.name) for c in m.report_requests.c),
}
"""Every column Stage H added."""


def test_every_stage_h_column_is_on_a_forced_college_table(test_database: TestDatabase) -> None:
    college = {t.name for t in m.COLLEGE_TABLES}
    with test_database.owner() as conn:
        found = set(
            conn.execute(
                "SELECT table_name, column_name FROM information_schema.columns "
                "WHERE table_schema = 'public'"
            ).fetchall()
        )
        assert found >= STAGE_H_COLUMNS
        for table in {t for t, _ in STAGE_H_COLUMNS}:
            assert table in college, table
            row = conn.execute(
                "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = %s",
                (table,),
            ).fetchone()
            assert row == (True, True), table


def test_the_app_role_may_not_rewrite_what_stage_h_fixed(test_database: TestDatabase) -> None:
    """Column grants: a notice's subject and a request's text, requester and college are never
    updatable by the application role (only ``read_at``, and the answering columns)."""
    with test_database.owner() as conn:
        for table, column in (
            ("notifications", "report_request_id"),
            ("notifications", "unit_id"),
            ("notifications", "payload"),
            ("report_requests", "title"),
            ("report_requests", "scope"),
            ("report_requests", "note"),
            ("report_requests", "purpose"),
            ("report_requests", "requested_by"),
            ("report_requests", "college_id"),
        ):
            allowed = conn.execute(
                "SELECT has_column_privilege('tarn_app', %s, %s, 'UPDATE')", (table, column)
            ).fetchone()
            assert allowed == (False,), (table, column)
        for table in ("notifications", "report_requests"):
            assert conn.execute(
                "SELECT has_table_privilege('tarn_app', %s, 'DELETE')", (table,)
            ).fetchone() == (False,), table


def test_b_neither_reads_nor_sets_the_pass_percentage_of_a(
    test_database: TestDatabase, world: World
) -> None:
    a, b = world.a.id, world.b.id
    with test_database.owner() as conn:
        before = conn.execute("SELECT pass_percent FROM colleges WHERE id = %s", (a,)).fetchone()
    with test_database.app(b) as conn:
        assert (
            conn.execute("SELECT pass_percent FROM colleges WHERE id = %s", (a,)).fetchall() == []
        )
        with conn.transaction():
            changed = conn.execute("UPDATE colleges SET pass_percent = 99 WHERE id = %s", (a,))
            assert changed.rowcount == 0
        # Its own row: the CHECK still holds for B.
        with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
            conn.execute("UPDATE colleges SET pass_percent = 0 WHERE id = %s", (b,))
    with test_database.owner() as conn:
        assert (
            conn.execute("SELECT pass_percent FROM colleges WHERE id = %s", (a,)).fetchone()
            == before
        )


def test_b_sees_no_report_notice_or_request_of_a(test_database: TestDatabase, world: World) -> None:
    a, b = world.a.id, world.b.id
    with test_database.owner() as conn:
        request = conn.execute(
            "SELECT id FROM report_requests WHERE college_id = %s", (a,)
        ).fetchone()
        assert request is not None
    with test_database.app(b) as conn:
        for query in (
            "SELECT count(*) FROM report_requests WHERE id = %s",
            "SELECT count(*) FROM notifications WHERE report_request_id = %s",
        ):
            assert conn.execute(query, (request[0],)).fetchone() == (0,), query
        with conn.transaction():
            changed = conn.execute(
                "UPDATE notifications SET read_at = now() WHERE report_request_id = %s",
                (request[0],),
            )
            assert changed.rowcount == 0
        with pytest.raises(errors.InsufficientPrivilege), conn.transaction():
            conn.execute("DELETE FROM notifications WHERE report_request_id = %s", (request[0],))
