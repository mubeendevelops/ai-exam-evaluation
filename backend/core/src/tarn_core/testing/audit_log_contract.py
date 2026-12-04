"""The audit log browser (P42) on one scenario, for every ``AuditLog``: the in-memory one and
PostgreSQL's SQL must give the same rows.

``build`` records, for a college, events of every shape the browser has to read: an actor, no
actor (the system, a Tarn operator), a unit named in the event, a unit reached through the
booklet, content events (a question, a paper, a part of a question, a deleted item), several
events at the very same instant (the paging has to keep them apart) and events on different
days. Some carry roll numbers, notes and marks in before/after (``SECRETS``): no row may show
them. Test code that lives in the package so adapters can reuse it."""

from dataclasses import dataclass, fields, replace
from datetime import date, timedelta
from uuid import UUID

from tarn_core.domain.audit import AuditAction
from tarn_core.domain.audit_view import (
    ActorFilter,
    ActorKind,
    AuditCursor,
    AuditFilter,
    AuditGroup,
    AuditRow,
)
from tarn_core.domain.common import JsonValue
from tarn_core.domain.content import Question
from tarn_core.domain.tenancy import Role
from tarn_core.ids import BookletId, CollegeId, QuestionId, UserId
from tarn_core.ports.repositories import AuditLog
from tarn_core.testing.builders import (
    Backend,
    CollegeFixture,
    Services,
    ci_shaped_blueprint,
    unit_for,
)
from tarn_core.testing.memory_runtime import FixedClock

SECRETS = ("1XX21CS042", "Copied from the neighbour", "7.25", "Ananya Sharma")
"""What events hold in before/after and no row may show: a roll number, a note, a mark, a name."""

PAPER_CODE = "QP-AUDIT-1"
GONE = UUID(int=0xDEAD)


@dataclass
class Scenario:
    college: CollegeFixture
    unit_one: str
    unit_two: str
    question_code: str
    subject_code: str
    first_day: date
    last_day: date


def _secrets() -> dict[str, JsonValue]:
    roll, note, mark, name = SECRETS
    return {"roll_number": roll, "note": note, "mark": mark, "student": name}


def build(mem: Backend, svc: Services, college: CollegeFixture, clock: FixedClock) -> Scenario:
    cid, teacher, admin = college.id, college.teacher.id, college.admin.id
    paper = ci_shaped_blueprint(mem, college)
    mem.content.save(cid, replace(paper, exam_code=PAPER_CODE, meta=replace(paper.meta, version=2)))
    question_id = QuestionId(paper.leaf("1")[1])
    unit_one = unit_for(mem, cid, paper.id, year="2024")
    unit_two = unit_for(mem, cid, paper.id, year="2025")
    codes = {u.id: u.code for u in mem.units.list(cid)}
    assert codes[unit_one] != codes[unit_two]
    booklet = svc.booklets.register(
        cid, teacher, student_id=college.students[0].id, unit_id=unit_one, file_sha256="a" * 64
    ).booklet
    question_code = mem.content.get(cid, Question, question_id).code
    subject_code = "SYN101"

    def say(
        who: UserId | None,
        action: AuditAction,
        *,
        booklet_id: BookletId | None = None,
        before: JsonValue = None,
        after: JsonValue = None,
    ) -> None:
        mem.runtime.record(cid, who, action, booklet_id=booklet_id, before=before, after=after)

    first_day = clock.now().date()
    # Day one: one instant, five events (the paging must keep equal times apart).
    say(teacher, AuditAction.LOGIN)
    say(admin, AuditAction.UNIT_CREATED, after={"unit_id": str(unit_one), "year": "2024"})
    say(admin, AuditAction.UNIT_UPLOADED, after={"unit_id": str(unit_one), "counts": {"ok": 1}})
    say(
        teacher,
        AuditAction.BOOKLET_APPROVED,
        booklet_id=booklet.id,
        before=_secrets(),
        after=_secrets(),
    )
    say(None, AuditAction.BOOKLET_PROCESSED, booklet_id=booklet.id)
    # Day two.
    clock.advance(days=1)
    say(
        teacher,
        AuditAction.CONTENT_EDITED,
        before={"kind": "question", "id": str(question_id), "version": 1, **_secrets()},
        after={"kind": "question", "id": str(question_id), "version": 2},
    )
    say(
        teacher,
        AuditAction.CONTENT_EDITED,
        after={"kind": "blueprint", "id": str(paper.id), "version": 2},
    )
    say(
        admin,
        AuditAction.CONTENT_CREATED,
        after={"kind": "subject", "id": str(paper.subject_id), "version": 1},
    )
    svc.bank.add_reference_answer(cid, teacher, question_id, text="A synthetic model answer.")
    say(
        teacher,
        AuditAction.CONTENT_DELETED,
        before={"kind": "question", "id": str(GONE), "versions": 1},
    )
    say(None, AuditAction.TENANT_SUSPENDED)
    say(None, AuditAction.LOGIN_FAILED, after={"email": SECRETS[3]})
    # Day three: the unit two events, and a note that names a unit that is not the college's.
    clock.advance(days=1)
    say(admin, AuditAction.UNIT_TRANSFERRED, after={"unit_id": str(unit_two), "reason": SECRETS[1]})
    say(
        admin,
        AuditAction.UNIT_RETURNED,
        before={"unit_id": str(unit_two)},
        after={"note": SECRETS[1]},
    )
    say(admin, AuditAction.UNIT_SUBMITTED, after={"unit_id": str(UUID(int=0xBAD))})
    # A report request answered (P43): its own group, no unit.
    say(
        admin,
        AuditAction.REPORT_DECLINED,
        after={"request_id": str(UUID(int=0xBEE)), "purpose": "naac", "note_given": True},
    )
    last_day = clock.now().date()
    return Scenario(
        college=college,
        unit_one=codes[unit_one],
        unit_two=codes[unit_two],
        question_code=question_code,
        subject_code=subject_code,
        first_day=first_day,
        last_day=last_day,
    )


def _walk(log: AuditLog, cid: CollegeId, where: AuditFilter, size: int) -> list[AuditRow]:
    """Every row of ``where``, ``size`` at a time, by cursor."""
    rows: list[AuditRow] = []
    cursor: AuditCursor | None = None
    for _ in range(1000):
        page = log.page(cid, where, before=cursor, limit=size)
        rows.extend(page)
        if len(page) < size:
            return rows
        cursor = AuditCursor(at=page[-1].at, id=page[-1].id)
    raise AssertionError("the walk does not end")


def _of(rows: list[AuditRow], action: AuditAction) -> list[AuditRow]:
    return [r for r in rows if r.action is action]


def check_rows(log: AuditLog, s: Scenario) -> None:
    """Every row, newest first, with the right actor, unit code and content code, and none
    of the secrets in before/after."""
    cid = s.college.id
    rows = _walk(log, cid, AuditFilter(), 100)
    assert len(rows) >= 15  # the 15 below, and the booklet registration
    assert [(r.at, r.id) for r in rows] == sorted(((r.at, r.id) for r in rows), reverse=True)
    teacher, admin = s.college.teacher, s.college.admin

    (approved,) = _of(rows, AuditAction.BOOKLET_APPROVED)
    assert (approved.actor_kind, approved.actor_name, approved.actor_role) == (
        ActorKind.USER,
        teacher.display_name,
        Role.SME,
    )
    assert approved.unit_code == s.unit_one  # through the booklet
    (created,) = _of(rows, AuditAction.UNIT_CREATED)
    assert (created.actor_name, created.actor_role) == (admin.display_name, Role.ADMIN)
    assert created.unit_code == s.unit_one  # from the event's unit id
    (returned,) = _of(rows, AuditAction.UNIT_RETURNED)
    assert returned.unit_code == s.unit_two  # from its before
    (transferred,) = _of(rows, AuditAction.UNIT_TRANSFERRED)
    assert transferred.unit_code == s.unit_two
    (stranger,) = _of(rows, AuditAction.UNIT_SUBMITTED)
    assert stranger.unit_code is None  # a unit id the college does not have
    (login,) = _of(rows, AuditAction.LOGIN)
    assert login.unit_code is None and login.content_code is None

    (processed,) = _of(rows, AuditAction.BOOKLET_PROCESSED)
    assert (processed.actor_kind, processed.actor_id, processed.actor_name) == (
        ActorKind.SYSTEM,
        None,
        None,
    )
    assert processed.unit_code == s.unit_one
    (suspended,) = _of(rows, AuditAction.TENANT_SUSPENDED)
    assert suspended.actor_kind is ActorKind.OPERATOR
    (failed,) = _of(rows, AuditAction.LOGIN_FAILED)
    assert failed.actor_kind is ActorKind.SYSTEM

    edited = _of(rows, AuditAction.CONTENT_EDITED)
    assert sorted(r.content_code or "" for r in edited) == sorted([s.question_code, PAPER_CODE])
    (subject,) = [
        r for r in _of(rows, AuditAction.CONTENT_CREATED) if r.actor_name == admin.display_name
    ]
    assert subject.content_code == s.subject_code
    parts = [
        r for r in _of(rows, AuditAction.CONTENT_CREATED) if r.actor_name != admin.display_name
    ]
    assert [r.content_code for r in parts] == [s.question_code]  # a reference answer: its question
    (deleted,) = _of(rows, AuditAction.CONTENT_DELETED)
    assert deleted.content_code is None  # the item is gone

    # What no row may show: a roll number, a note, a mark, a name (string search).
    shown = repr(rows)
    for secret in SECRETS:
        assert secret not in shown, secret
    assert {f.name for f in fields(AuditRow)}.isdisjoint({"before", "after"})


def check_filters(log: AuditLog, s: Scenario) -> None:
    cid = s.college.id
    everything = _walk(log, cid, AuditFilter(), 100)
    teacher, admin = s.college.teacher, s.college.admin

    for group in AuditGroup:
        kept = _walk(log, cid, AuditFilter(group=group), 100)
        assert kept == [r for r in everything if r.group is group], group
    assert {r.group for r in everything} == set(AuditGroup)

    by_teacher = _walk(
        log, cid, AuditFilter(actor=ActorFilter(kind=ActorKind.USER, user_id=teacher.id)), 100
    )
    assert by_teacher and all(r.actor_id == teacher.id for r in by_teacher)
    assert by_teacher == [r for r in everything if r.actor_id == teacher.id]
    system = _walk(log, cid, AuditFilter(actor=ActorFilter(kind=ActorKind.SYSTEM)), 100)
    assert {r.action for r in system} >= {AuditAction.BOOKLET_PROCESSED, AuditAction.LOGIN_FAILED}
    assert all(r.actor_kind is ActorKind.SYSTEM for r in system)
    operator = _walk(log, cid, AuditFilter(actor=ActorFilter(kind=ActorKind.OPERATOR)), 100)
    assert [r.action for r in operator] == [AuditAction.TENANT_SUSPENDED]
    assert admin.id != teacher.id

    one = _walk(log, cid, AuditFilter(unit_code=s.unit_one), 100)
    assert one and all(r.unit_code == s.unit_one for r in one)
    assert one == _walk(log, cid, AuditFilter(unit_code=s.unit_one.lower()), 100)  # any case
    two = _walk(log, cid, AuditFilter(unit_code=s.unit_two), 100)
    assert {r.action for r in two} == {AuditAction.UNIT_TRANSFERRED, AuditAction.UNIT_RETURNED}
    assert _walk(log, cid, AuditFilter(unit_code="NO-SUCH-UNIT"), 100) == []

    # Dates are UTC and inclusive at both ends.
    day_one = _walk(log, cid, AuditFilter(from_date=s.first_day, to_date=s.first_day), 100)
    day_two = s.first_day + timedelta(days=1)
    assert {r.at.date() for r in day_one} == {s.first_day}
    only_two = _walk(log, cid, AuditFilter(from_date=day_two, to_date=day_two), 100)
    assert {r.at.date() for r in only_two} == {day_two}
    assert {r.action for r in only_two} >= {
        AuditAction.CONTENT_DELETED,
        AuditAction.TENANT_SUSPENDED,
    }
    from_two = _walk(log, cid, AuditFilter(from_date=day_two), 100)
    until_one = _walk(log, cid, AuditFilter(to_date=s.first_day), 100)
    assert len(from_two) + len(until_one) == len(everything)
    assert day_one == until_one

    combined = _walk(
        log,
        cid,
        AuditFilter(
            group=AuditGroup.UNITS, unit_code=s.unit_one, from_date=s.first_day, to_date=s.first_day
        ),
        100,
    )
    assert {r.action for r in combined} == {
        AuditAction.UNIT_CREATED,
        AuditAction.UNIT_UPLOADED,
        AuditAction.BOOKLET_REGISTERED,  # the booklet's own registration (its unit, by booklet)
    }


def check_paging(log: AuditLog, s: Scenario) -> None:
    """Pages of any size, cut across five events at one instant, add up to the whole log with
    no row repeated or skipped; the cursor is strict."""
    cid = s.college.id
    whole = _walk(log, cid, AuditFilter(), 1000)
    ids = [r.id for r in whole]
    assert len(set(ids)) == len(ids)
    assert len({r.at for r in whole}) < len(whole)  # some share an instant
    for size in (1, 2, 3, 4, 7):
        assert _walk(log, cid, AuditFilter(), size) == whole, size
    first = log.page(cid, AuditFilter(), before=None, limit=2)
    assert list(first) == whole[:2]
    after_first = log.page(
        cid, AuditFilter(), before=AuditCursor(at=whole[0].at, id=whole[0].id), limit=1
    )
    assert list(after_first) == whole[1:2]
    # A filtered walk pages the same way.
    kept = _walk(log, cid, AuditFilter(group=AuditGroup.CONTENT), 1000)
    assert _walk(log, cid, AuditFilter(group=AuditGroup.CONTENT), 2) == kept


def check_other_college(log: AuditLog, s: Scenario, other: Scenario) -> None:
    """Each college's walk holds its own events only."""
    mine = _walk(log, s.college.id, AuditFilter(), 1000)
    theirs = _walk(log, other.college.id, AuditFilter(), 1000)
    assert mine and theirs
    assert not {r.id for r in mine} & {r.id for r in theirs}
    assert not {r.actor_id for r in mine} & {r.actor_id for r in theirs} - {None}
