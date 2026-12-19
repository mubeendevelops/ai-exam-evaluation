"""Report requests and the Stage H notices on PostgreSQL (P43, migration 0026): the same contract
as the in-memory adapter as ``tarn_app``; college row-level security, forced; composite foreign
keys; the app role inserts, answers only through the answering columns and never deletes; the
CHECKs tie each state to its fields; a notice is about a unit or a request, never both."""

from uuid import uuid4

import psycopg
import pytest
from psycopg import errors

from tarn_adapters.postgres.testing import Opener, TestDatabase, World, new_college
from tarn_core.testing.report_requests_contract import check_isolated, check_lifecycle

pytestmark = pytest.mark.integration

Conn = psycopg.Connection[tuple[object, ...]]

_INSERT = (
    "INSERT INTO report_requests (college_id, id, title, purpose, scope, period_from, "
    "period_to, requested_by, requested_at{extra_cols}) VALUES (%s, %s, %s, %s, %s, "
    "'2026-07-01', '2026-12-31', %s, now(){extra_vals})"
)


def _insert(
    conn: Conn,
    college: object,
    user: object,
    *,
    title: str = "T",
    purpose: str = "naac",
    scope: str = "S",
    **extra: object,
) -> None:
    cols = "".join(f", {k}" for k in extra)
    vals = "".join(", %s" for _ in extra)
    conn.execute(
        _INSERT.format(extra_cols=cols, extra_vals=vals).encode(),
        (college, uuid4(), title, purpose, scope, user, *extra.values()),
    )


def _refused(conn: Conn, statement: str, kind: type[Exception]) -> bool:
    try:
        with conn.transaction():
            conn.execute(statement.encode())
    except kind:
        return True
    return False


def test_the_contract_on_postgres(session: Opener) -> None:
    a = new_college(session, "RRA")
    b = new_college(session, "RRB")
    with session(a.id) as s:
        made = check_lifecycle(s, a)
    with session(b.id) as s:
        check_isolated(s.report_requests, b.id, made)
        # B's session naming A's college: row-level security leaves nothing.
        check_isolated(s.report_requests, a.id, made)


def test_the_table_is_forced_and_the_app_role_cannot_delete_or_rewrite(
    test_database: TestDatabase, world: World
) -> None:
    a, b = world.a, world.b
    with test_database.owner() as conn:
        row = conn.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
            "WHERE relname = 'report_requests'"
        ).fetchone()
        assert row == (True, True)
    with test_database.app(b.id) as conn:
        assert conn.execute(
            "SELECT count(*) FROM report_requests WHERE college_id = %s", (a.id,)
        ).fetchone() == (0,)
        # B cannot write a request into A's college.
        with pytest.raises(errors.InsufficientPrivilege), conn.transaction():
            _insert(conn, a.id, a.college.admin.id)
        with conn.transaction():
            changed = conn.execute(
                "UPDATE report_requests SET state = 'declined' WHERE college_id = %s", (a.id,)
            )
            assert changed.rowcount == 0
    with test_database.app(a.id) as conn:
        for statement in (
            "DELETE FROM report_requests",
            "UPDATE report_requests SET title = 'x'",
            "UPDATE report_requests SET scope = 'x'",
            "UPDATE report_requests SET requested_by = closed_by",
            "UPDATE report_requests SET college_id = college_id",
        ):
            assert _refused(conn, statement, errors.InsufficientPrivilege), statement
        own = conn.execute("SELECT count(*) FROM report_requests").fetchone()
        assert own is not None and int(str(own[0])) > 0


def test_the_checks_tie_each_state_to_its_fields(test_database: TestDatabase, world: World) -> None:
    a = world.a
    cid, user = a.id, a.college.admin.id
    with test_database.app(cid) as conn:
        for bad in (
            {"title": ""},
            {"title": " padded"},
            {"title": "x" * 121},
            {"scope": "x" * 501},
            {"purpose": "magazine"},
            {"state": "filed"},
            {"state": "initiated"},  # no passed-to name, not closed
            {"state": "declined", "closed_by": user, "closed_at": "2030-01-01"},  # no note
            {"passed_to_name": "X"},  # a name on a waiting request
            {"decline_note": "X"},
            {"version": 2},  # a waiting request is at version 1
            {"period_from": "2027-01-01"},
        ):
            fields = {"title": "T", "purpose": "naac", "scope": "S"} | bad
            title, purpose, scope = fields.pop("title"), fields.pop("purpose"), fields.pop("scope")
            with pytest.raises(errors.CheckViolation), conn.transaction():
                if "period_from" in fields:
                    conn.execute(
                        "INSERT INTO report_requests (college_id, id, title, purpose, scope, "
                        "period_from, period_to, requested_by, requested_at) VALUES "
                        "(%s, %s, 'T', 'naac', 'S', '2027-01-01', '2026-01-01', %s, now())",
                        (cid, uuid4(), user),
                    )
                else:
                    _insert(
                        conn,
                        cid,
                        user,
                        title=str(title),
                        purpose=str(purpose),
                        scope=str(scope),
                        **fields,
                    )


def test_requests_and_notices_point_at_their_own_college(
    test_database: TestDatabase, world: World
) -> None:
    """Composite foreign keys, tried by the owner (row-level security does not stop it)."""
    a, b = world.a, world.b
    with test_database.owner() as conn:
        with pytest.raises(errors.ForeignKeyViolation), conn.transaction():
            _insert(conn, b.id, a.college.admin.id)
        a_request = conn.execute(
            "SELECT id FROM report_requests WHERE college_id = %s", (a.id,)
        ).fetchone()
        assert a_request is not None
        insert = (
            "INSERT INTO notifications (college_id, id, user_id, kind, unit_id, "
            "report_request_id, day, payload, created_at) VALUES (%s, %s, %s, %s, %s, %s, "
            "current_date, '{}', now())"
        )
        with pytest.raises(errors.ForeignKeyViolation), conn.transaction():
            conn.execute(
                insert,
                (b.id, uuid4(), b.college.admin.id, "report_requested", None, a_request[0]),
            )
        a_unit = conn.execute("SELECT id FROM units WHERE college_id = %s", (a.id,)).fetchone()
        assert a_unit is not None
        # About a unit and a request at once, or a report kind about a unit: refused.
        for kind, unit, request in (
            ("report_requested", a_unit[0], a_request[0]),
            ("report_declined", a_unit[0], None),
            ("unit_submitted", None, a_request[0]),
            ("unit_frozen", None, None),
        ):
            with pytest.raises(errors.CheckViolation), conn.transaction():
                conn.execute(insert, (a.id, uuid4(), a.college.admin.id, kind, unit, request))
        # The new kinds are allowed where they belong.
        with conn.transaction():
            conn.execute(
                insert, (a.id, uuid4(), a.college.admin.id, "unit_submitted", a_unit[0], None)
            )
            conn.execute(
                insert,
                (a.id, uuid4(), a.college.admin.id, "report_initiated", None, a_request[0]),
            )
