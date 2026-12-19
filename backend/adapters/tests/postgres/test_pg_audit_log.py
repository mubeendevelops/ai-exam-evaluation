"""The Governor's audit browser on PostgreSQL (P42, migration 0025): the same scenario as the
in-memory adapter, read as ``tarn_app`` under row-level security; another college's events never
enter a page, before/after never leave the database, and the keyset order uses the new index."""

import pytest

from tarn_adapters.postgres.testing import Opener, TestDatabase, new_college
from tarn_core.domain.audit_view import AuditFilter
from tarn_core.testing import audit_log_contract as contract
from tarn_core.testing.builders import make_services

pytestmark = pytest.mark.integration


def test_the_browser_on_postgres_meets_the_contract(session: Opener) -> None:
    a = new_college(session, "AUDA")
    b = new_college(session, "AUDB")
    with session(a.id) as s:
        one = contract.build(s, make_services(s), a, session.clock)
    with session(b.id) as s:
        two = contract.build(s, make_services(s), b, session.clock)
    with session(a.id) as s:
        contract.check_rows(s.audit_log, one)
        contract.check_filters(s.audit_log, one)
        contract.check_paging(s.audit_log, one)
    with session(b.id) as s:
        contract.check_rows(s.audit_log, two)
        contract.check_paging(s.audit_log, two)


def test_another_colleges_id_shows_nothing(session: Opener) -> None:
    a = new_college(session, "AUDC")
    b = new_college(session, "AUDD")
    with session(a.id) as s:
        contract.build(s, make_services(s), a, session.clock)
    with session(b.id) as s:
        # B's session asks for A's college id: row-level security leaves nothing.
        assert list(s.audit_log.page(a.id, AuditFilter(), before=None, limit=50)) == []
        assert list(s.audit_log.page(b.id, AuditFilter(), before=None, limit=50)) == []
    with session(a.id) as s:
        assert len(s.audit_log.page(a.id, AuditFilter(), before=None, limit=50)) >= 15
        # And A's session asking for B's id: nothing either.
        assert list(s.audit_log.page(b.id, AuditFilter(), before=None, limit=50)) == []


def test_the_log_is_walked_by_the_new_index(test_database: TestDatabase) -> None:
    with test_database.owner() as conn:
        names = {
            r[0]
            for r in conn.execute(
                "SELECT indexname FROM pg_indexes WHERE tablename = 'audit_events'"
            ).fetchall()
        }
        definition = conn.execute(
            "SELECT indexdef FROM pg_indexes WHERE indexname = 'audit_events_college_at_id'"
        ).fetchone()
    assert "audit_events_college_at_id" in names
    assert definition is not None
    assert "(college_id, at DESC, id DESC)" in str(definition[0])
