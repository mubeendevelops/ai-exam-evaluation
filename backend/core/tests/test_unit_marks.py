"""The Governor's review before the freeze (P40, D251, D252): the preview of a submitted unit is
the frozen record the freeze writes right after, built by the same code, and writes nothing;
the marks summary and rows; the sheet PDFs; the Governor's send-back."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tarn_core.domain.analytics import band
from tarn_core.domain.audit import AuditAction
from tarn_core.domain.booklet import Booklet, BookletStatus
from tarn_core.domain.notifications import NotificationKind
from tarn_core.domain.tenancy import Role, User
from tarn_core.domain.unit import (
    FrozenAnswer,
    FrozenBooklet,
    FrozenOutcome,
    FrozenSheet,
    Unit,
    UnitState,
    UnmarkedBooklet,
    UnmarkedReason,
)
from tarn_core.domain.unit_marks import MarksQuery, booklet_percent, changed, summarize
from tarn_core.errors import (
    IllegalTransitionError,
    InvariantError,
    NotFoundError,
    PermissionDeniedError,
)
from tarn_core.ids import AnswerId, BlueprintId, BookletId, CollegeId, StudentId, UserId
from tarn_core.testing import InMemory, MemoryMailer
from tarn_core.testing.builders import (
    CollegeFixture,
    Services,
    add_college,
    ci_shaped_blueprint,
    make_services,
    unit_for,
)
from tarn_core.testing.workflow import GOOD, HALF, Workflow, scored_booklet, workflow

NOTE = "Please recheck Q2 across the unit"
TORN = "Pages 3 to 6 torn out"


class World:
    def __init__(self) -> None:
        self.mem = InMemory()
        self.mail = MemoryMailer()
        self.svc: Services = make_services(self.mem, mailer=self.mail)
        self.college: CollegeFixture = add_college(self.mem, "A")
        self.paper = ci_shaped_blueprint(self.mem, self.college)
        self.wf: Workflow = workflow(self.mem)
        self.governor = self.user("Governor", "governor@example.test", Role.GOVERNOR)
        self.owner = self.college.teacher.id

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
    def admin(self) -> UserId:
        return self.college.admin.id

    def unit(self) -> Unit:
        return self.mem.units.get(self.cid, unit_for(self.mem, self.cid, self.paper.id))

    def approved(self, marks: dict[str, str] | None = None, student: int = 0) -> Booklet:
        booklet = scored_booklet(
            self.mem, self.college, self.paper, marks or {"1": GOOD, "2": HALF}, student=student
        )
        sme = self.college.teacher.id
        self.wf.review.open(self.cid, sme, booklet.id)
        for a in self.mem.booklets.answers(self.cid, booklet.id):
            self.wf.review.approve_answer(
                self.cid, sme, booklet.id, a.id, expected_version=a.version
            )
        self.wf.review.approve_booklet(
            self.cid,
            sme,
            booklet.id,
            expected_version=self.mem.booklets.get(self.cid, booklet.id).version,
        )
        self.wf.review.close(self.cid, sme, booklet.id)
        return self.mem.booklets.get(self.cid, booklet.id)

    def amend(self, booklet: Booklet, slot: str) -> None:
        """Reopen one approved answer and approve it with another mark than the AI's: v2."""
        sme = self.college.teacher.id
        answer = next(
            a for a in self.mem.booklets.answers(self.cid, booklet.id) if a.slot_label == slot
        )
        self.wf.review.open(self.cid, sme, booklet.id)
        self.wf.review.reopen(
            self.cid, sme, booklet.id, answer.id, expected_version=answer.version, reason="Recount"
        )
        answer = self.mem.booklets.get_answer(self.cid, answer.id)
        ai = self.mem.scores.reviews(self.cid, answer.id)[-1].ai_mark
        mark = Decimal(1) if ai == 0 else Decimal(0)
        self.wf.review.approve_answer(
            self.cid,
            sme,
            booklet.id,
            answer.id,
            expected_version=answer.version,
            teacher_mark=mark,
        )
        self.wf.review.close(self.cid, sme, booklet.id)

    def unmarked(self, student: int) -> Booklet:
        booklet = scored_booklet(self.mem, self.college, self.paper, {"1": GOOD}, student=student)
        return booklet

    def submit(self, *unmarked: UnmarkedBooklet) -> Unit:
        return self.svc.unit_flow.submit(
            self.cid, self.owner, self.unit().id, unmarked=list(unmarked)
        )


@pytest.fixture
def w() -> World:
    return World()


def _state(mem: InMemory) -> str:
    """Everything the in-memory adapters hold, as text (the audit log included)."""
    parts = [
        repr(vars(repo))
        for repo in (
            mem.units,
            mem.booklets,
            mem.scores,
            mem.sheets,
            mem.content,
            mem.notifications,
            mem.users,
            mem.students,
        )
    ]
    return "\n".join(parts) + repr(mem.audit.events) + repr(mem.jobs)


def _story(w: World) -> tuple[Booklet, Booklet, Booklet]:
    """A unit with an amended booklet, a plain approved one and one unmarked with a note,
    transferred to a second SME before submission."""
    amended = w.approved(student=0)
    w.amend(amended, "2")
    plain = w.approved(student=1)
    torn = w.unmarked(student=2)
    second = w.user("Second SME", "second@example.test", Role.SME)
    w.svc.entitlements.grant(w.cid, w.admin, second.id, w.paper.subject_id)
    w.svc.transfers.transfer(w.cid, w.admin, w.unit().id, owner_id=second.id, reason="Leave")
    w.owner = second.id
    w.submit(UnmarkedBooklet(booklet_id=torn.id, reason=UnmarkedReason.OTHER, note=TORN))
    return amended, plain, torn


# --- the preview is the frozen record -------------------------------------------------------


def test_the_preview_equals_the_frozen_record_written_right_after(w: World) -> None:
    amended, plain, torn = _story(w)
    assert w.mem.booklets.get(w.cid, amended.id).status is BookletStatus.APPROVED_AMENDED
    unit = w.unit()
    preview = w.svc.unit_flow.preview(w.cid, w.governor.id, unit.id)
    w.svc.unit_flow.freeze(w.cid, w.governor.id, unit.id)
    record = w.mem.units.frozen(w.cid, unit.id)
    assert record is not None
    assert preview == record
    by_id = {b.booklet_id: b for b in preview.booklets}
    assert [s.version for s in by_id[amended.id].sheets] == [1, 2]
    assert by_id[torn.id].note == TORN and by_id[torn.id].reason is UnmarkedReason.OTHER
    assert by_id[plain.id].outcome is FrozenOutcome.APPROVED


def test_the_preview_writes_nothing_and_audits_nothing(w: World) -> None:
    _story(w)
    unit = w.unit()
    before = _state(w.mem)
    events = len(w.mem.audit.events)
    marks = w.svc.unit_marks.marks(w.cid, w.governor.id, unit.id, MarksQuery())
    assert marks.preview and marks.unit.state is UnitState.SUBMITTED
    w.svc.unit_flow.preview(w.cid, w.governor.id, unit.id)
    assert len(w.mem.audit.events) == events
    assert _state(w.mem) == before
    assert w.mem.units.frozen(w.cid, unit.id) is None


def test_only_a_submitted_or_frozen_unit_has_marks(w: World) -> None:
    w.approved()
    unit = w.unit()
    for call in (
        lambda: w.svc.unit_flow.preview(w.cid, w.governor.id, unit.id),
        lambda: w.svc.unit_marks.marks(w.cid, w.governor.id, unit.id, MarksQuery()),
    ):
        with pytest.raises(NotFoundError):  # open: not found, like another college's
            call()
    w.submit()
    for nobody in (w.admin, w.owner):
        with pytest.raises(PermissionDeniedError):
            w.svc.unit_marks.marks(w.cid, nobody, unit.id, MarksQuery())
        with pytest.raises(PermissionDeniedError):
            w.svc.unit_flow.preview(w.cid, nobody, unit.id)
    assert w.svc.unit_marks.marks(w.cid, w.governor.id, unit.id, MarksQuery()).preview
    w.svc.unit_flow.freeze(w.cid, w.governor.id, unit.id)
    frozen = w.svc.unit_marks.marks(w.cid, w.governor.id, unit.id, MarksQuery())
    assert not frozen.preview and frozen.record == w.mem.units.frozen(w.cid, unit.id)
    with pytest.raises(NotFoundError):  # a frozen unit has no preview: it has its record
        w.svc.unit_flow.preview(w.cid, w.governor.id, unit.id)


def test_another_college_never_sees_the_unit(w: World) -> None:
    w.approved()
    w.submit()
    other = add_college(w.mem, "B")
    governor = User(
        id=UserId(w.mem.ids.new()),
        college_id=other.id,
        display_name="B Governor",
        email="gov-b@example.test",
        role=Role.GOVERNOR,
    )
    w.mem.users.save(other.id, governor)
    with pytest.raises(NotFoundError):
        w.svc.unit_marks.marks(other.id, governor.id, w.unit().id, MarksQuery())


# --- rows, filters and the summary -----------------------------------------------------------


def test_rows_carry_names_marks_and_sheets_never_text(w: World) -> None:
    amended, _plain, torn = _story(w)
    unit = w.unit()
    marks = w.svc.unit_marks.marks(w.cid, w.governor.id, unit.id, MarksQuery())
    assert marks.matching == 3 and len(marks.rows) == 3
    assert [r.usn for r in marks.rows] == sorted(r.usn for r in marks.rows)
    students = {s.id: s for s in w.college.students}
    for row in marks.rows:
        assert row.name == students[row.booklet.student_id].name
    s = marks.summary
    assert (s.booklets, s.marked) == (3, 2)
    assert s.unmarked[UnmarkedReason.OTHER] == 1 and s.unmarked[UnmarkedReason.ABSENT] == 0
    assert sum(s.distribution) == 2 and s.pass_percent == 40
    assert s.answers_changed >= 1 and s.answers_compared >= s.answers_changed
    # Filters: outcome, roll number from its start, name anywhere; paging.
    only = w.svc.unit_marks.marks(
        w.cid, w.governor.id, unit.id, MarksQuery(outcome=FrozenOutcome.UNMARKED)
    )
    assert [r.booklet.booklet_id for r in only.rows] == [torn.id]
    assert only.summary == s  # the summary ignores the filter
    usn = students[w.mem.booklets.get(w.cid, amended.id).student_id].usn
    by_usn = w.svc.unit_marks.marks(w.cid, w.governor.id, unit.id, MarksQuery(text=usn.lower()))
    assert [r.booklet.booklet_id for r in by_usn.rows] == [amended.id]
    name = students[w.mem.booklets.get(w.cid, torn.id).student_id].name
    by_name = w.svc.unit_marks.marks(
        w.cid, w.governor.id, unit.id, MarksQuery(text=name[1:].upper())
    )
    assert torn.id in [r.booklet.booklet_id for r in by_name.rows]
    page = w.svc.unit_marks.marks(w.cid, w.governor.id, unit.id, MarksQuery(offset=2, limit=1))
    assert page.matching == 3 and len(page.rows) == 1
    with pytest.raises(InvariantError):
        MarksQuery(limit=26)


def test_sheet_pdfs_for_submitted_and_frozen_units_only(w: World) -> None:
    done = w.approved()
    unit = w.unit()
    with pytest.raises(NotFoundError):
        w.svc.unit_marks.sheet_pdf(w.cid, w.governor.id, unit.id, done.id, 1)
    w.submit()
    sheet, student, pdf = w.svc.unit_marks.sheet_pdf(w.cid, w.governor.id, unit.id, done.id, 1)
    assert sheet.version == 1 and pdf.startswith(b"%PDF") and student.id == done.student_id
    with pytest.raises(NotFoundError):
        w.svc.unit_marks.sheet_pdf(w.cid, w.governor.id, unit.id, done.id, 2)
    with pytest.raises(PermissionDeniedError):
        w.svc.unit_marks.sheet_pdf(w.cid, w.admin, unit.id, done.id, 1)
    w.svc.unit_flow.freeze(w.cid, w.governor.id, unit.id)
    assert w.svc.unit_marks.sheet_pdf(w.cid, w.governor.id, unit.id, done.id, 1)[2] == pdf


# --- the Governor sends a unit back (D252) -----------------------------------------------------


def test_the_governor_sends_back_the_sme_is_told_and_the_freeze_waits(w: World) -> None:
    done = w.approved()
    w.submit()
    unit = w.unit()
    with pytest.raises(InvariantError):
        w.svc.unit_flow.return_(w.cid, w.governor.id, unit.id, note=" ")
    back = w.svc.unit_flow.return_(w.cid, w.governor.id, unit.id, note=NOTE)
    assert back.state is UnitState.OPEN
    (submission,) = w.mem.units.submissions(w.cid, unit.id)
    assert submission.returned_by == w.governor.id and submission.return_note == NOTE
    mail = w.mail.sent[-1]
    assert mail.to == w.college.teacher.email and NOTE in mail.text
    assert "The Governor has returned" in mail.text and "admin" not in mail.text
    notice = w.mem.notifications.page(w.cid, w.owner, limit=5, offset=0).items[0]
    assert notice.kind is NotificationKind.RETURNED
    assert notice.payload["note"] == NOTE and notice.payload["by"] == "governor"
    event = next(e for e in w.mem.audit.events if e.action is AuditAction.UNIT_RETURNED)
    assert isinstance(event.after, dict) and event.after["by"] == "governor"
    assert NOTE not in str(event.after)
    # Returned: no freeze, no marks, until the SME submits again.
    with pytest.raises(IllegalTransitionError):
        w.svc.unit_flow.freeze(w.cid, w.governor.id, unit.id)
    with pytest.raises(NotFoundError):
        w.svc.unit_marks.marks(w.cid, w.governor.id, unit.id, MarksQuery())
    w.submit()
    assert w.svc.unit_flow.freeze(w.cid, w.governor.id, unit.id).state is UnitState.FROZEN
    assert w.mem.booklets.get(w.cid, done.id).status is BookletStatus.APPROVED


def test_the_admins_return_still_says_the_admin(w: World) -> None:
    w.approved()
    w.submit()
    w.svc.unit_flow.return_(w.cid, w.admin, w.unit().id, note=NOTE)
    assert "Your admin has returned" in w.mail.sent[-1].text
    notice = w.mem.notifications.page(w.cid, w.owner, limit=5, offset=0).items[0]
    assert notice.payload["by"] == "admin"


# --- the pure summary -------------------------------------------------------------------------


def _booklet(
    total: str | None, max_marks: str = "50", **answers: tuple[str, str | None]
) -> FrozenBooklet:
    mem = InMemory()
    bid = BookletId(mem.ids.new())
    sheets = (
        ()
        if total is None
        else (
            FrozenSheet(
                version=1,
                total=Decimal(total),
                max_marks=Decimal(max_marks),
                issued_by=UserId(mem.ids.new()),
                issued_at=mem.clock.now(),
                note="",
                pdf_key=None,
            ),
        )
    )
    return FrozenBooklet(
        booklet_id=bid,
        student_id=StudentId(mem.ids.new()),
        paper_id=BlueprintId(mem.ids.new()),
        paper_version=1,
        outcome=FrozenOutcome.UNMARKED if total is None else FrozenOutcome.APPROVED,
        reason=UnmarkedReason.ABSENT if total is None else None,
        note="",
        total=None if total is None else Decimal(total),
        max_marks=Decimal(max_marks),
        sheets=sheets,
        answers=tuple(
            FrozenAnswer(
                booklet_id=bid,
                answer_id=AnswerId(mem.ids.new()),
                slot_label=slot,
                question_id=None,
                question_version=None,
                question_code="",
                max_marks=Decimal(10),
                ai_mark=Decimal(ai),
                sme_mark=None if sme is None else Decimal(sme),
                reviewer=None,
                reviewed_at=None,
                counted=True,
            )
            for slot, (ai, sme) in answers.items()
        ),
    )


def test_the_summary_definitions() -> None:
    booklets = [
        _booklet("20", q1=("5", "5"), q2=("4", "6")),  # 40 %: passes, band 4
        _booklet("19.5", q1=("5", "5")),  # 39 %: fails, band 3
        _booklet("50", q1=("10", "10")),  # 100 %: last band
        _booklet(None, q1=("3", None)),  # absent: out of every average
    ]
    s = summarize(booklets, 40)
    assert (s.booklets, s.marked, s.unmarked[UnmarkedReason.ABSENT]) == (4, 3, 1)
    assert s.mean_percent == Decimal("59.7")  # (40 + 39 + 100) / 3
    assert s.pass_rate == Decimal("66.7")
    assert s.distribution == (0, 0, 0, 1, 1, 0, 0, 0, 0, 1)
    assert (s.answers_compared, s.answers_changed, s.changed_share) == (4, 1, Decimal("25.0"))
    assert summarize(booklets, 39).pass_rate == Decimal(100)
    empty = summarize([], 40)
    assert empty.mean_percent is None and empty.pass_rate is None and empty.changed_share is None
    assert booklet_percent(booklets[1]) == Decimal("39.0") and booklet_percent(booklets[3]) is None
    assert not changed(booklets[3].answers[0])
    assert [band(Decimal(x), Decimal(100)) for x in ("0", "9.99", "10", "99", "100")] == [
        0,
        0,
        1,
        9,
        9,
    ]
    with pytest.raises(InvariantError):
        band(Decimal(1), Decimal(0))
    assert replace(booklets[0], note="") == booklets[0]
