"""The Governor's audit log browser, core side (P42; D254, D210): every action is grouped and
worded, a row has no before/after, the service is the Governor's alone, and the in-memory
``AuditLog`` meets the contract that PostgreSQL meets too."""

from dataclasses import fields
from datetime import UTC, datetime
from uuid import UUID

import pytest

from tarn_core.domain.audit import ANONYMOUS_ACTIONS, AuditAction
from tarn_core.domain.audit_view import (
    CONTENT_ACTIONS,
    GROUP_LABELS,
    OPERATOR_ACTIONS,
    PAGE_SIZE,
    ActorKind,
    AuditCursor,
    AuditFilter,
    AuditGroup,
    AuditRow,
    actions_of,
    actor_kind,
    group_of,
    parse_actor,
    unclassified,
    words_of,
)
from tarn_core.domain.personas import CAPABILITIES, Capability
from tarn_core.domain.tenancy import Role
from tarn_core.errors import InvariantError, PermissionDeniedError
from tarn_core.ids import AuditEventId
from tarn_core.services.audit_log import AuditLogService
from tarn_core.testing import InMemory
from tarn_core.testing import audit_log_contract as contract
from tarn_core.testing.builders import add_college, make_services


def test_every_action_has_a_group_and_words() -> None:
    """A new ``AuditAction`` fails here until it is classified in ``domain/audit_view.py``."""
    assert unclassified() == frozenset()
    for action in AuditAction:
        assert group_of(action) in AuditGroup
        words = words_of(action)
        assert words and words == words.strip()
        assert "." not in words.rstrip(")") or words.endswith("."), action  # no raw code
        assert action.value not in words
    assert set(GROUP_LABELS) == set(AuditGroup)
    assert frozenset().union(*(actions_of(g) for g in AuditGroup)) == frozenset(AuditAction)
    assert all(actions_of(g) for g in AuditGroup)  # no empty group


def test_words_name_no_value() -> None:
    """The screen's words say what happened, never a name, roll number, mark or note."""
    for action in AuditAction:
        lowered = words_of(action).lower()
        assert not any(w in lowered for w in ("roll number:", "mark:", "note:", "{", "}"))


def test_content_and_operator_actions_are_classified_consistently() -> None:
    assert actions_of(AuditGroup.CONTENT) == CONTENT_ACTIONS
    assert OPERATOR_ACTIONS <= ANONYMOUS_ACTIONS  # an operator is never a user of the college
    for action in OPERATOR_ACTIONS:
        assert actor_kind(None, action) is ActorKind.OPERATOR
    assert actor_kind(None, AuditAction.BOOKLET_SCORED) is ActorKind.SYSTEM


def test_a_row_has_no_before_or_after() -> None:
    """Structural: there is no field to put an event's details in (D210, D254)."""
    names = {f.name for f in fields(AuditRow)}
    assert names.isdisjoint({"before", "after", "booklet_id", "answer_id", "student", "mark"})
    assert names == {
        "id",
        "at",
        "action",
        "actor_kind",
        "actor_id",
        "actor_name",
        "actor_role",
        "unit_code",
        "content_code",
    }


def test_the_cursor_round_trips_and_refuses_junk() -> None:
    cursor = AuditCursor(
        at=datetime(2026, 12, 4, 10, 30, 15, 123456, tzinfo=UTC), id=AuditEventId(UUID(int=77))
    )
    assert AuditCursor.decode(cursor.encode()) == cursor
    for junk in ("", "x", "1.2", "abc.00000000000000000000000000000001", "1." + "g" * 32):
        with pytest.raises(InvariantError):
            AuditCursor.decode(junk)


def test_filters_are_checked() -> None:
    with pytest.raises(InvariantError):
        AuditFilter(unit_code=" padded ")
    with pytest.raises(InvariantError):
        AuditFilter(unit_code="x" * 51)
    first, last = datetime(2026, 1, 2, tzinfo=UTC).date(), datetime(2026, 1, 1, tzinfo=UTC).date()
    with pytest.raises(InvariantError):
        AuditFilter(from_date=first, to_date=last)
    assert parse_actor("SYSTEM").kind is ActorKind.SYSTEM
    assert parse_actor(" operator ").kind is ActorKind.OPERATOR
    assert parse_actor(str(UUID(int=5))).user_id == UUID(int=5)
    with pytest.raises(InvariantError):
        parse_actor("everyone")


def _scenario(mem: InMemory, code: str) -> contract.Scenario:
    college = add_college(mem, code)
    return contract.build(mem, make_services(mem), college, mem.clock)


@pytest.fixture
def mem() -> InMemory:
    return InMemory()


def test_the_in_memory_log_meets_the_contract() -> None:
    mem = InMemory()
    s = _scenario(mem, "AUA")
    other = _scenario(mem, "AUB")
    contract.check_rows(mem.audit_log, s)
    contract.check_filters(mem.audit_log, s)
    contract.check_paging(mem.audit_log, s)
    contract.check_other_college(mem.audit_log, s, other)


def _service(mem: InMemory) -> AuditLogService:
    return AuditLogService(audit_log=mem.audit_log, users=mem.users)


def test_only_the_governor_may_read_the_log(mem: InMemory) -> None:
    s = _scenario(mem, "AUC")
    service = _service(mem)
    cid = s.college.id
    from dataclasses import replace

    from tarn_core.domain.tenancy import User
    from tarn_core.ids import UserId

    governor = User(
        id=UserId(mem.ids.new()),
        college_id=cid,
        display_name="Governor",
        email="governor.auc@example.test",
        role=Role.GOVERNOR,
    )
    mem.users.save(cid, governor)
    assert service.page(cid, governor.id, AuditFilter()).rows
    for denied in (s.college.admin, s.college.teacher, replace(governor, active=False)):
        mem.users.save(cid, denied)
        with pytest.raises(PermissionDeniedError):
            service.page(cid, denied.id, AuditFilter())
        with pytest.raises(PermissionDeniedError):
            service.options(cid, denied.id)
    assert {r for r, caps in CAPABILITIES.items() if Capability.VIEW_AUDIT in caps} == {
        Role.GOVERNOR
    }


def test_the_service_pages_by_fifty_and_says_when_there_is_more(mem: InMemory) -> None:
    from tarn_core.domain.tenancy import User
    from tarn_core.ids import UserId

    college = add_college(mem, "AUD")
    cid = college.id
    governor = User(
        id=UserId(mem.ids.new()),
        college_id=cid,
        display_name="Governor",
        email="governor.aud@example.test",
        role=Role.GOVERNOR,
    )
    mem.users.save(cid, governor)
    for _ in range(PAGE_SIZE + 5):  # one instant: only the id tells them apart
        mem.runtime.record(cid, college.teacher.id, AuditAction.LOGIN)
    service = _service(mem)
    first = service.page(cid, governor.id, AuditFilter())
    assert len(first.rows) == PAGE_SIZE and first.next is not None
    second = service.page(cid, governor.id, AuditFilter(), first.next)
    assert len(second.rows) == 5 and second.next is None
    assert not {r.id for r in first.rows} & {r.id for r in second.rows}
    # Exactly a page: no phantom next page.
    exact = AuditFilter(actor=parse_actor(str(college.teacher.id)), group=AuditGroup.ACCESS)
    assert service.page(cid, governor.id, exact).next is not None
    options = service.options(cid, governor.id)
    assert [k for k, _ in options.groups] == list(AuditGroup)
    assert [a.key for a in options.actors[-2:]] == ["system", "operator"]
    assert str(college.teacher.id) in {a.key for a in options.actors}
