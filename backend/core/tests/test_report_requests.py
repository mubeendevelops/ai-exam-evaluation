"""P43 (D255, D256, D260): report requests and the notices of the Governor and the admin.

The Governor asks, the admin initiates or declines, the Governor may withdraw a waiting one;
illegal moves and stale versions are refused; the audit log holds no free text. Submitting and
freezing a unit, and every report event, write one notice per active recipient and none to
anyone else, and email exactly those people with codes, titles and dates only."""

import json
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from tarn_core.domain.audit import AuditAction
from tarn_core.domain.notifications import NotificationKind
from tarn_core.domain.report_request import (
    NAME_MAX,
    NOTE_MAX,
    SCOPE_MAX,
    TITLE_MAX,
    ReportPurpose,
    ReportRequest,
    ReportRequestState,
)
from tarn_core.domain.tenancy import Role, User
from tarn_core.errors import (
    IllegalTransitionError,
    InvariantError,
    NotFoundError,
    PermissionDeniedError,
    StaleWriteError,
)
from tarn_core.ids import CollegeId, ReportRequestId, UserId
from tarn_core.testing import InMemory, MemoryMailer
from tarn_core.testing.builders import (
    CollegeFixture,
    Services,
    add_college,
    ci_shaped_blueprint,
    make_services,
    unit_for,
)
from tarn_core.testing.report_requests_contract import (
    FREE_TEXTS,
    check_isolated,
    check_lifecycle,
)
from tarn_core.testing.workflow import GOOD, HALF, scored_booklet, workflow

K = NotificationKind
S = ReportRequestState
TITLE, SCOPE, NOTE = FREE_TEXTS["title"], FREE_TEXTS["scope"], FREE_TEXTS["note"]
PASSED, ROLE, DECLINE = FREE_TEXTS["passed_to"], FREE_TEXTS["role"], FREE_TEXTS["decline"]


class World:
    def __init__(self) -> None:
        self.mem = InMemory()
        self.mail = MemoryMailer()
        self.svc: Services = make_services(self.mem, mailer=self.mail)
        self.college: CollegeFixture = add_college(self.mem, "A")
        self.governor = self.user("Governor A", "governor.a@example.test", Role.GOVERNOR)
        self.other_sme = self.user("Other SME", "other.sme@example.test", Role.SME)

    def user(self, name: str, email: str, role: Role) -> User:
        user = User(
            id=UserId(self.mem.ids.new()),
            college_id=self.cid,
            display_name=name,
            email=email,
            role=role,
        )
        self.mem.users.save(self.cid, user)
        return user

    @property
    def cid(self) -> CollegeId:
        return self.college.id

    @property
    def admin(self) -> User:
        return self.college.admin

    @property
    def sme(self) -> User:
        return self.college.teacher

    def ask(self, **over: object) -> ReportRequest:
        fields: dict[str, object] = {
            "title": TITLE,
            "purpose": ReportPurpose.NAAC,
            "scope": SCOPE,
            "period_from": date(2026, 7, 1),
            "period_to": date(2026, 12, 31),
            "needed_by": date(2027, 1, 15),
            "note": NOTE,
        } | over
        return self.svc.report_requests.create(self.cid, self.governor.id, **fields)  # type: ignore[arg-type]

    def notices(self, user: User) -> list[NotificationKind]:
        return [n.kind for n in self.mem.notifications.all(self.cid) if n.user_id == user.id]

    def suspend(self, user: User) -> None:
        self.mem.users.save(self.cid, replace(user, active=False))


@pytest.fixture
def w() -> World:
    return World()


# --- the record -------------------------------------------------------------------------------


def test_the_field_limits(w: World) -> None:
    for over in (
        {"title": ""},
        {"title": "x" * (TITLE_MAX + 1)},
        {"scope": "   "},
        {"scope": "x" * (SCOPE_MAX + 1)},
        {"note": "x" * (NOTE_MAX + 1)},
        {"period_from": date(2027, 1, 1), "period_to": date(2026, 1, 1)},
    ):
        with pytest.raises(InvariantError):
            w.ask(**over)
    made = w.ask(title=f"  {TITLE}  ", note="", needed_by=None)
    assert made.title == TITLE and made.note == "" and made.needed_by is None
    assert made.state is S.REQUESTED and made.version == 1
    for name in ("", "x" * (NAME_MAX + 1)):
        with pytest.raises(InvariantError):
            w.svc.report_requests.initiate(
                w.cid, w.admin.id, made.id, passed_to_name=name, expected_version=1
            )
    with pytest.raises(InvariantError):
        w.svc.report_requests.decline(
            w.cid, w.admin.id, made.id, note="x" * (NOTE_MAX + 1), expected_version=1
        )
    with pytest.raises(InvariantError):
        w.svc.report_requests.decline(w.cid, w.admin.id, made.id, note=" ", expected_version=1)
    # Nothing moved: the failed answers changed nothing.
    assert w.mem.report_requests.get(w.cid, made.id) == made


def test_the_record_ties_each_state_to_its_fields(w: World) -> None:
    made = w.ask()
    now = w.mem.clock.now()
    with pytest.raises(InvariantError):  # initiated without a name
        replace(made, state=S.INITIATED, closed_by=w.admin.id, closed_at=now)
    with pytest.raises(InvariantError):  # declined without a note
        replace(made, state=S.DECLINED, closed_by=w.admin.id, closed_at=now)
    with pytest.raises(InvariantError):  # closed but still requested
        replace(made, closed_by=w.admin.id, closed_at=now)
    with pytest.raises(InvariantError):  # a role on a waiting request
        replace(made, passed_to_role="Coordinator")


def test_the_state_machine(w: World) -> None:
    rr = w.svc.report_requests
    first = w.ask()
    done = rr.initiate(
        w.cid,
        w.admin.id,
        first.id,
        passed_to_name=f" {PASSED} ",
        passed_to_role=ROLE,
        expected_version=1,
    )
    assert (done.state, done.passed_to_name, done.passed_to_role) == (S.INITIATED, PASSED, ROLE)
    assert done.closed_by == w.admin.id and done.version == 2
    # An answered request never moves again (409), whatever the version.
    with pytest.raises(IllegalTransitionError):
        rr.withdraw(w.cid, w.governor.id, first.id, expected_version=2)
    with pytest.raises(IllegalTransitionError):
        rr.decline(w.cid, w.admin.id, first.id, note=DECLINE, expected_version=2)

    second = w.ask()
    gone = rr.withdraw(w.cid, w.governor.id, second.id, expected_version=1)
    assert gone.state is S.WITHDRAWN and gone.closed_by == w.governor.id
    with pytest.raises(IllegalTransitionError):
        rr.initiate(w.cid, w.admin.id, second.id, passed_to_name=PASSED, expected_version=2)

    third = w.ask()
    no = rr.decline(w.cid, w.admin.id, third.id, note=DECLINE, expected_version=1)
    assert (no.state, no.decline_note, no.passed_to_name) == (S.DECLINED, DECLINE, None)

    # Waiting first, then the newest.
    fourth = w.ask()
    listed = [r.id for r in rr.list(w.cid, w.admin.id)]
    assert listed == [fourth.id, third.id, second.id, first.id]
    assert [r.id for r in rr.list(w.cid, w.governor.id, state=S.DECLINED)] == [third.id]


def test_a_stale_version_is_refused(w: World) -> None:
    rr = w.svc.report_requests
    made = w.ask()
    with pytest.raises(StaleWriteError):
        rr.initiate(w.cid, w.admin.id, made.id, passed_to_name=PASSED, expected_version=2)
    with pytest.raises(StaleWriteError):
        rr.withdraw(w.cid, w.governor.id, made.id, expected_version=0)
    # The repository refuses a second answer to the same version too (two admins at once).
    answered = made.closed(S.WITHDRAWN, by=w.governor.id, at=w.mem.clock.now())
    w.mem.report_requests.save(w.cid, answered)
    with pytest.raises(StaleWriteError):
        w.mem.report_requests.save(
            w.cid,
            made.closed(S.DECLINED, by=w.admin.id, at=w.mem.clock.now(), decline_note=DECLINE),
        )


def test_only_the_governor_asks_and_only_the_admin_answers(w: World) -> None:
    rr = w.svc.report_requests
    for who in (w.admin, w.sme):
        with pytest.raises(PermissionDeniedError):
            rr.create(
                w.cid,
                who.id,
                title=TITLE,
                purpose=ReportPurpose.NIRF,
                scope=SCOPE,
                period_from=date(2026, 1, 1),
                period_to=date(2026, 1, 2),
            )
    made = w.ask()
    for who in (w.governor, w.sme):
        with pytest.raises(PermissionDeniedError):
            rr.initiate(w.cid, who.id, made.id, passed_to_name=PASSED, expected_version=1)
        with pytest.raises(PermissionDeniedError):
            rr.decline(w.cid, who.id, made.id, note=DECLINE, expected_version=1)
    for who in (w.admin, w.sme):
        with pytest.raises(PermissionDeniedError):
            rr.withdraw(w.cid, who.id, made.id, expected_version=1)
    with pytest.raises(PermissionDeniedError):
        rr.list(w.cid, w.sme.id)
    with pytest.raises(PermissionDeniedError):
        rr.get(w.cid, w.sme.id, made.id)
    assert rr.get(w.cid, w.admin.id, made.id) == rr.get(w.cid, w.governor.id, made.id)
    # A suspended Governor asks for nothing.
    w.suspend(w.governor)
    with pytest.raises(PermissionDeniedError):
        w.ask()


def test_another_colleges_request_is_not_found(w: World) -> None:
    made = w.ask()
    other = add_college(w.mem, "B")
    with pytest.raises(NotFoundError):
        w.mem.report_requests.get(other.id, made.id)
    with pytest.raises(NotFoundError):
        w.svc.report_requests.get(w.cid, w.admin.id, ReportRequestId(other.id))
    assert w.mem.report_requests.list(other.id) == []


def test_the_audit_holds_ids_and_codes_never_the_free_text(w: World) -> None:
    rr = w.svc.report_requests
    first = w.ask()
    rr.initiate(
        w.cid, w.admin.id, first.id, passed_to_name=PASSED, passed_to_role=ROLE, expected_version=1
    )
    rr.decline(w.cid, w.admin.id, w.ask().id, note=DECLINE, expected_version=1)
    rr.withdraw(w.cid, w.governor.id, w.ask(note="").id, expected_version=1)
    events = [e for e in w.mem.audit.events if e.action.value.startswith("report.")]
    assert [e.action for e in events] == [
        AuditAction.REPORT_REQUESTED,
        AuditAction.REPORT_INITIATED,
        AuditAction.REPORT_REQUESTED,
        AuditAction.REPORT_DECLINED,
        AuditAction.REPORT_REQUESTED,
        AuditAction.REPORT_WITHDRAWN,
    ]
    dumped = json.dumps([[e.before, e.after] for e in events])
    for text in FREE_TEXTS.values():
        assert text not in dumped, text
    asked = events[0].after
    assert isinstance(asked, dict)
    assert asked == {
        "request_id": str(first.id),
        "purpose": "naac",
        "state": "requested",
        "version": 1,
        "note_given": True,
    }
    declined = events[3].after
    assert isinstance(declined, dict) and declined["note_given"] is True
    last = events[4].after
    assert isinstance(last, dict) and last["note_given"] is False


# --- notices and emails (D256, D260) ----------------------------------------------------------


def _clean(w: World, texts: list[str]) -> None:
    """No email body holds a roll number, a student's name, a mark or a free-text note."""
    students = list(w.college.students)
    for message in w.mail.sent:
        body = message.subject + message.text
        for s in students:
            assert s.usn not in body and s.name not in body
        for text in texts:
            assert text not in body, text
        assert "mark" not in body.lower().replace("marked", "")


def test_report_events_notify_and_email_their_recipients_only(w: World) -> None:
    rr = w.svc.report_requests
    made = w.ask()
    assert w.notices(w.admin) == [K.REPORT_REQUESTED]
    assert w.notices(w.governor) == w.notices(w.sme) == w.notices(w.other_sme) == []
    notice = w.mem.notifications.all(w.cid)[0]
    assert notice.unit_id is None and notice.report_request_id == made.id
    assert dict(notice.payload) == {"purpose": "naac"}
    assert [m.to for m in w.mail.sent] == [w.admin.email]
    assert TITLE in w.mail.sent[0].text and "NAAC" in w.mail.sent[0].subject

    rr.initiate(w.cid, w.admin.id, made.id, passed_to_name=PASSED, expected_version=1)
    rr.decline(w.cid, w.admin.id, w.ask().id, note=DECLINE, expected_version=1)
    rr.withdraw(w.cid, w.governor.id, w.ask().id, expected_version=1)  # no notice
    assert w.notices(w.governor) == [K.REPORT_INITIATED, K.REPORT_DECLINED]
    assert w.notices(w.admin) == [K.REPORT_REQUESTED] * 3
    assert w.notices(w.sme) == w.notices(w.other_sme) == []
    # One email per notice, to the same person.
    notices = w.mem.notifications.all(w.cid)
    by_id = {u.id: u.email for u in w.mem.users.list(w.cid)}
    assert sorted(m.to for m in w.mail.sent) == sorted(by_id[n.user_id] for n in notices)
    _clean(w, [SCOPE, NOTE, PASSED, DECLINE])


def test_a_suspended_governor_gets_no_notice_and_no_email(w: World) -> None:
    made = w.ask()
    w.suspend(w.governor)
    w.svc.report_requests.decline(w.cid, w.admin.id, made.id, note=DECLINE, expected_version=1)
    assert w.notices(w.governor) == []
    assert w.governor.email not in [m.to for m in w.mail.sent]


class UnitWorld(World):
    def __init__(self) -> None:
        super().__init__()
        self.paper = ci_shaped_blueprint(self.mem, self.college)
        self.unit_id = unit_for(self.mem, self.cid, self.paper.id)
        wf = workflow(self.mem)
        booklet = scored_booklet(self.mem, self.college, self.paper, {"1": GOOD, "2": HALF})
        wf.review.open(self.cid, self.sme.id, booklet.id)
        for a in self.mem.booklets.answers(self.cid, booklet.id):
            wf.review.approve_answer(
                self.cid, self.sme.id, booklet.id, a.id, expected_version=a.version
            )
        wf.review.approve_booklet(
            self.cid,
            self.sme.id,
            booklet.id,
            expected_version=self.mem.booklets.get(self.cid, booklet.id).version,
        )
        self.mail.sent.clear()

    def submit(self) -> None:
        self.svc.unit_flow.submit(self.cid, self.sme.id, self.unit_id, unmarked=[])

    def freeze(self) -> None:
        self.svc.unit_flow.freeze(self.cid, self.governor.id, self.unit_id)

    def unit_notices(self) -> list[tuple[str, NotificationKind]]:
        names = {u.id: u.display_name for u in self.mem.users.list(self.cid)}
        return [
            (names[n.user_id], n.kind)
            for n in self.mem.notifications.all(self.cid)
            if n.kind in (K.UNIT_SUBMITTED, K.UNIT_FROZEN)
        ]


def test_a_submission_and_a_freeze_notify_and_email_their_recipients_only() -> None:
    u = UnitWorld()
    u.submit()
    assert sorted(u.unit_notices()) == sorted(
        [(u.governor.display_name, K.UNIT_SUBMITTED), (u.admin.display_name, K.UNIT_SUBMITTED)]
    )
    assert sorted(m.to for m in u.mail.sent) == sorted([u.governor.email, u.admin.email])
    u.freeze()
    frozen = [x for x in u.unit_notices() if x[1] is K.UNIT_FROZEN]
    assert sorted(frozen) == sorted(
        [(u.admin.display_name, K.UNIT_FROZEN), (u.sme.display_name, K.UNIT_FROZEN)]
    )
    # Nobody else: the other SME has no unit notice; the SME never hears of the submission.
    assert all(name != u.other_sme.display_name for name, _ in u.unit_notices())
    assert (u.sme.display_name, K.UNIT_SUBMITTED) not in u.unit_notices()
    assert sorted(m.to for m in u.mail.sent) == sorted(
        [u.governor.email, u.admin.email, u.admin.email, u.sme.email]
    )
    unit = u.mem.units.get(u.cid, u.unit_id)
    for notice in u.mem.notifications.all(u.cid):
        if notice.kind in (K.UNIT_SUBMITTED, K.UNIT_FROZEN):
            assert dict(notice.payload) == {"unit_code": unit.code}
            assert notice.unit_id == unit.id and notice.report_request_id is None
    for message in u.mail.sent:
        assert unit.code in message.subject and u.paper.exam_code in message.text
    # No mark, total or percentage of the unit in any email.
    totals = {str(Decimal(x)) for x in ("1", "1.5", "2", "3", "4")}
    _clean(u, [])
    for message in u.mail.sent:
        assert "%" not in message.text
        assert not any(f"Total: {t}" in message.text for t in totals)


def test_a_suspended_governor_hears_nothing_of_a_submission() -> None:
    u = UnitWorld()
    u.suspend(u.governor)
    u.submit()
    assert u.unit_notices() == [(u.admin.display_name, K.UNIT_SUBMITTED)]
    assert [m.to for m in u.mail.sent] == [u.admin.email]


# --- the contract, in memory (PostgreSQL: adapters/tests/postgres) ----------------------------


def test_the_contract_in_memory() -> None:
    mem = InMemory()
    a = add_college(mem, "RA")
    b = add_college(mem, "RB")
    made = check_lifecycle(mem, a)
    check_isolated(mem.report_requests, b.id, made)
