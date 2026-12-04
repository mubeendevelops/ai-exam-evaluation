"""The Governor's analytics (P41; D249, D265, D266) on one scenario, for every
``AnalyticsRepository``: the in-memory twin and PostgreSQL's SQL aggregates must give the same
answers. Test code that lives in the package so adapters reuse it.

``build`` makes, in one college, two subjects and two papers (slots "1", "2", "10", 10 marks
each, 30 in all; text order would put "10" before "2"):

- **a1**: paper P1 v1 (Accounts), year 2024-25, frozen 30 days ago with the subject named
  "Accounts (old)": totals 30, 12, 11.5 (100 %, 40 %, 38.33 %) and one absent booklet.
- **a2**: paper P1 **v2** (retitled), year 2025-26, submitted, returned, submitted again and
  frozen 10 days ago (one record): totals 15, 21 (50 %, 70 %).
- **b1**: paper P2 (Law), year 2024-25, frozen 20 days ago: totals 0, 27, 6, 18, 24 (0, 90,
  20, 60, 80 %); **P2 is deleted after the freeze** and still counts.
- **o1** (P1, 2026-27) open and **s1** (P1, 2027-28) submitted: never in a figure.

Per answer (AI mark, SME mark) the scenario keeps two changes in Accounts (a1's first booklet,
slot 10: 9 -> 10; a2's second, slot 2: 7 -> 8), one answer without an AI mark (a2's first,
slot 10) and one change in Law (b1's first, slot 10: 1 -> 0)."""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal

from tarn_core.domain.analytics import AnalyticsFilter, GroupBy, GroupCounts, slot_order
from tarn_core.domain.blueprint import ExamBlueprint, QuestionSlot, Section
from tarn_core.domain.common import JsonValue
from tarn_core.domain.content import Subject
from tarn_core.domain.unit import (
    FrozenAnswer,
    FrozenBooklet,
    FrozenOutcome,
    FrozenSheet,
    FrozenUnit,
    UnitState,
    UnitSubmission,
    UnmarkedReason,
)
from tarn_core.ids import AnswerId, BlueprintId, BookletId, SubjectId, UnitId, UnitSubmissionId
from tarn_core.ports.repositories import AnalyticsRepository
from tarn_core.services.blueprint_document import blueprint_to_document
from tarn_core.testing.builders import Backend, CollegeFixture, add_subject, meta, unit_for

SLOTS = ("1", "2", "10")
MAX = Decimal(30)

Marks = tuple[tuple[str | None, str], ...]
"""Per slot (AI mark or None, SME mark)."""

_A1: tuple[Marks | None, ...] = (
    (("10", "10"), ("10", "10"), ("9", "10")),
    (("4", "4"), ("4", "4"), ("4", "4")),
    (("5", "5"), ("6.5", "6.5"), ("0", "0")),
    None,  # absent
)
_A2: tuple[Marks | None, ...] = (
    (("5", "5"), ("5", "5"), (None, "5")),
    (("7", "7"), ("7", "8"), ("6", "6")),
)
_B1: tuple[Marks | None, ...] = (
    (("0", "0"), ("0", "0"), ("1", "0")),
    (("9", "9"), ("9", "9"), ("9", "9")),
    (("2", "2"), ("2", "2"), ("2", "2")),
    (("6", "6"), ("6", "6"), ("6", "6")),
    (("8", "8"), ("8", "8"), ("8", "8")),
)


@dataclass
class Scenario:
    college: CollegeFixture
    accounts: Subject
    law: Subject
    p1: BlueprintId
    p2: BlueprintId
    units: dict[str, UnitId]
    now: datetime


def _paper(
    mem: Backend, college: CollegeFixture, subject: Subject, exam_code: str, title: str
) -> ExamBlueprint:
    paper = ExamBlueprint(
        id=BlueprintId(mem.ids.new()),
        meta=meta(college),
        subject_id=subject.id,
        title=title,
        exam_code=exam_code,
        total_marks=MAX,
        sections=(
            Section(
                label="A",
                items=tuple(QuestionSlot(label=s, marks=Decimal(10)) for s in SLOTS),
            ),
        ),
    )
    mem.content.save(college.id, paper)
    return paper


def _snapshot(paper: ExamBlueprint) -> dict[str, JsonValue]:
    return {
        "paper_id": str(paper.id),
        "version": paper.meta.version,
        "title": paper.title,
        "exam_code": paper.exam_code,
        "course_code": paper.course_code,
        "total_marks": str(paper.total_marks),
        "mark_step": str(paper.mark_step),
        "document": blueprint_to_document(paper),
        "questions": [],
    }


def build(mem: Backend, college: CollegeFixture) -> Scenario:
    cid = college.id
    owner = college.teacher.id
    now = mem.runtime.clock.now()
    accounts = add_subject(mem, college, "ZZACC", "Accounts")
    law = add_subject(mem, college, "ZZLAW", "Business Law")
    p1 = _paper(mem, college, accounts, "ZZ-ACC-END", "Accounts end-term")
    p1v2 = replace(p1, meta=meta(college, 2), title="Accounts end-term (revised)")
    mem.content.save(cid, p1v2)
    p2 = _paper(mem, college, law, "ZZ-LAW-MID", "Law mid-term")
    units = {
        "a1": unit_for(mem, cid, p1.id, owner_id=owner, year="2024-25"),
        "a2": unit_for(mem, cid, p1.id, owner_id=owner, year="2025-26"),
        "b1": unit_for(mem, cid, p2.id, owner_id=owner, year="2024-25"),
        "o1": unit_for(mem, cid, p1.id, owner_id=owner, year="2026-27"),
        "s1": unit_for(mem, cid, p1.id, owner_id=owner, year="2027-28"),
    }

    def set_state(key: str, state: UnitState) -> None:
        unit = mem.units.get(cid, units[key])
        mem.units.save(cid, replace(unit, state=state, version=unit.version + 1))

    def submit(key: str, at: datetime) -> UnitSubmission:
        submission = UnitSubmission(
            id=UnitSubmissionId(mem.ids.new()),
            college_id=cid,
            unit_id=units[key],
            submitted_by=owner,
            submitted_at=at,
        )
        mem.units.save_submission(cid, submission)
        set_state(key, UnitState.SUBMITTED)
        return submission

    def booklet(n: int, paper: ExamBlueprint, marks: Marks | None, at: datetime) -> FrozenBooklet:
        booklet_id = BookletId(mem.ids.new())
        student = college.students[n % len(college.students)].id
        if marks is None:
            return FrozenBooklet(
                booklet_id=booklet_id,
                student_id=student,
                paper_id=paper.id,
                paper_version=paper.meta.version,
                outcome=FrozenOutcome.UNMARKED,
                reason=UnmarkedReason.ABSENT,
                note="",
                total=None,
                max_marks=MAX,
                sheets=(),
                answers=(),
            )
        total = sum((Decimal(sme) for _, sme in marks), Decimal(0))
        return FrozenBooklet(
            booklet_id=booklet_id,
            student_id=student,
            paper_id=paper.id,
            paper_version=paper.meta.version,
            outcome=FrozenOutcome.APPROVED,
            reason=None,
            note="",
            total=total,
            max_marks=MAX,
            sheets=(
                FrozenSheet(
                    version=1,
                    total=total,
                    max_marks=MAX,
                    issued_by=owner,
                    issued_at=at,
                    note="",
                    pdf_key=None,
                ),
            ),
            answers=tuple(
                FrozenAnswer(
                    booklet_id=booklet_id,
                    answer_id=AnswerId(mem.ids.new()),
                    slot_label=slot,
                    question_id=None,
                    question_version=None,
                    question_code=f"Q{slot}",
                    max_marks=Decimal(10),
                    ai_mark=None if ai is None else Decimal(ai),
                    sme_mark=Decimal(sme),
                    reviewer=owner,
                    reviewed_at=at,
                    counted=True,
                )
                for slot, (ai, sme) in zip(SLOTS, marks, strict=True)
            ),
        )

    def freeze(
        key: str,
        submission: UnitSubmission,
        paper: ExamBlueprint,
        subject_name: str,
        at: datetime,
        marks: tuple[Marks | None, ...],
    ) -> None:
        set_state(key, UnitState.FROZEN)
        unit = mem.units.get(cid, units[key])
        mem.units.save_frozen(
            cid,
            FrozenUnit(
                college_id=cid,
                unit_id=unit.id,
                unit_code=unit.code,
                year=unit.year,
                subject_id=paper.subject_id,
                subject_code="ZZACC" if paper.subject_id == accounts.id else "ZZLAW",
                subject_name=subject_name,
                submission_id=submission.id,
                frozen_by=college.admin.id,
                frozen_at=at,
                papers=(_snapshot(paper),),
                booklets=tuple(booklet(n, paper, m, at) for n, m in enumerate(marks)),
            ),
        )

    at = now - timedelta(days=30)
    freeze("a1", submit("a1", at - timedelta(days=1)), p1, "Accounts (old)", at, _A1)
    at = now - timedelta(days=20)
    freeze("b1", submit("b1", at - timedelta(days=1)), p2, "Business Law", at, _B1)
    at = now - timedelta(days=10)
    first = submit("a2", at - timedelta(days=3))
    mem.units.save_submission(
        cid,
        replace(
            first,
            returned_by=college.admin.id,
            returned_at=at - timedelta(days=2),
            return_note="Recheck",
        ),
    )
    set_state("a2", UnitState.OPEN)
    freeze("a2", submit("a2", at - timedelta(days=1)), p1v2, "Accounts", at, _A2)
    submit("s1", now - timedelta(hours=1))
    # The Law paper is deleted after the freeze (D166, D203): its figures stay.
    mem.content.delete_blueprint(cid, p2.id)
    return Scenario(
        college=college,
        accounts=accounts,
        law=law,
        p1=p1.id,
        p2=p2.id,
        units=units,
        now=now,
    )


def _d(text: str) -> Decimal:
    return Decimal(text)


def _figures(g: GroupCounts) -> tuple[object, ...]:
    """What the screens show of a group: rounded figures only (stores divide differently in
    the last digits)."""
    return (
        g.label,
        g.code,
        g.booklets,
        g.marked,
        g.unmarked,
        g.mean_percent,
        g.median_percent,
        g.lowest_percent,
        g.highest_percent,
        g.passed,
        g.pass_rate,
        g.bands,
        g.small_group,
    )


def _bands(*indexes: int) -> tuple[int, ...]:
    out = [0] * 10
    for i in indexes:
        out[i] += 1
    return tuple(out)


def _by_key(rows: object) -> dict[str, GroupCounts]:
    assert isinstance(rows, (list, tuple))
    return {g.key: g for g in rows}


ACCOUNTS = (
    "Accounts",  # the name frozen most recently
    "ZZACC",
    6,
    5,
    1,
    _d("59.7"),  # (100 + 40 + 38.33 + 50 + 70) / 5
    _d("50.0"),
    _d("38.3"),
    _d("100.0"),
    4,
    _d("80.0"),
    _bands(9, 4, 3, 5, 7),
    False,
)
LAW = (
    "Business Law",
    "ZZLAW",
    5,
    5,
    0,
    _d("50.0"),
    _d("60.0"),
    _d("0.0"),
    _d("90.0"),
    3,
    _d("60.0"),
    _bands(0, 9, 2, 6, 8),
    False,
)


def check_groups(analytics: AnalyticsRepository, s: Scenario) -> None:
    cid = s.college.id
    every = AnalyticsFilter()
    subjects = _by_key(analytics.groups(cid, GroupBy.SUBJECT, every, 40))
    assert set(subjects) == {str(s.accounts.id), str(s.law.id)}
    assert _figures(subjects[str(s.accounts.id)]) == ACCOUNTS
    assert _figures(subjects[str(s.law.id)]) == LAW

    papers = _by_key(analytics.groups(cid, GroupBy.PAPER, every, 40))
    assert set(papers) == {str(s.p1), str(s.p2)}  # P2 deleted, still counted
    p1 = papers[str(s.p1)]
    assert (p1.label, p1.code) == ("Accounts end-term (revised)", "ZZ-ACC-END")
    assert _figures(p1)[2:] == ACCOUNTS[2:]
    p2 = papers[str(s.p2)]
    assert (p2.label, p2.code) == ("Law mid-term", "ZZ-LAW-MID")
    assert _figures(p2)[2:] == LAW[2:]

    years = _by_key(analytics.groups(cid, GroupBy.YEAR, every, 40))
    assert set(years) == {"2024-25", "2025-26"}  # never the open or submitted unit's year
    older = years["2024-25"]
    assert _figures(older) == (
        "2024-25",
        "",
        9,
        8,
        1,
        _d("53.5"),  # 428.33 / 8
        _d("50.0"),  # even count: (40 + 60) / 2
        _d("0.0"),
        _d("100.0"),
        5,
        _d("62.5"),
        _bands(9, 4, 3, 0, 9, 2, 6, 8),
        False,
    )
    newer = years["2025-26"]  # the returned-then-frozen unit, counted once
    assert (newer.booklets, newer.marked, newer.mean_percent, newer.median_percent) == (
        2,
        2,
        _d("60.0"),
        _d("60.0"),
    )
    assert newer.small_group and newer.pass_rate == _d("100.0")


def check_filters(analytics: AnalyticsRepository, s: Scenario) -> None:
    cid = s.college.id
    only_older = analytics.groups(cid, GroupBy.SUBJECT, AnalyticsFilter(year="2024-25 "), 40)
    accounts = _by_key(only_older)[str(s.accounts.id)]
    assert (accounts.marked, accounts.unmarked, accounts.median_percent) == (3, 1, _d("40.0"))
    assert accounts.small_group
    assert accounts.label == "Accounts (old)"  # the most recent freeze in the filter
    law_years = analytics.groups(cid, GroupBy.YEAR, AnalyticsFilter(exam_code="zz-law-mid"), 40)
    assert [(g.key, g.marked) for g in law_years] == [("2024-25", 5)]
    by_subject = analytics.groups(cid, GroupBy.PAPER, AnalyticsFilter(subject_id=s.law.id), 40)
    assert [g.key for g in by_subject] == [str(s.p2)]
    both = AnalyticsFilter(year="2025-26", subject_id=s.accounts.id, exam_code="ZZ-ACC-END")
    assert [g.marked for g in analytics.groups(cid, GroupBy.SUBJECT, both, 40)] == [2]
    for nothing in (
        AnalyticsFilter(year="2026-27"),  # the open unit's year
        AnalyticsFilter(year="2027-28"),  # the submitted unit's year
        AnalyticsFilter(exam_code="NOPE"),
        AnalyticsFilter(subject_id=SubjectId(s.college.id)),
        AnalyticsFilter(year="2025-26", subject_id=s.law.id),
    ):
        for by in GroupBy:
            assert list(analytics.groups(cid, by, nothing, 40)) == []
        assert list(analytics.agreement(cid, nothing)) == []


def check_pass_percent(analytics: AnalyticsRepository, s: Scenario) -> None:
    """The pass percentage changes the figure, never a record (D250)."""
    cid = s.college.id
    at_60 = _by_key(analytics.groups(cid, GroupBy.SUBJECT, AnalyticsFilter(), 60))
    accounts = at_60[str(s.accounts.id)]
    assert (accounts.passed, accounts.pass_rate) == (2, _d("40.0"))  # 100 and 70
    assert accounts.mean_percent == ACCOUNTS[5]
    assert at_60[str(s.law.id)].passed == 3
    at_100 = _by_key(analytics.groups(cid, GroupBy.SUBJECT, AnalyticsFilter(), 100))
    assert at_100[str(s.accounts.id)].passed == 1


def check_options(analytics: AnalyticsRepository, s: Scenario) -> None:
    found = analytics.options(s.college.id)
    assert sorted(found.years) == ["2024-25", "2025-26"]
    assert {(o.subject_id, o.name, o.code) for o in found.subjects} == {
        (s.accounts.id, "Accounts", "ZZACC"),
        (s.law.id, "Business Law", "ZZLAW"),
    }
    assert sorted(found.exam_codes) == ["ZZ-ACC-END", "ZZ-LAW-MID"]


def _slots(
    analytics: AnalyticsRepository, s: Scenario, paper: BlueprintId, version: int
) -> dict[str, tuple[object, ...]]:
    return {
        c.label: (
            c.question_code,
            c.max_marks,
            c.answers,
            c.mean_percent,
            c.zeros,
            c.zero_share,
            c.compared,
            c.changed,
            c.changed_share,
        )
        for c in analytics.question_counts(s.college.id, paper, version)
    }


def check_questions(analytics: AnalyticsRepository, s: Scenario) -> None:
    cid = s.college.id
    versions = analytics.paper_versions(cid, s.p1)
    assert [(v.version, v.title, v.exam_code) for v in versions] == [
        (2, "Accounts end-term (revised)", "ZZ-ACC-END"),
        (1, "Accounts end-term", "ZZ-ACC-END"),
    ]
    assert slot_order(versions[0].document) == SLOTS
    assert _slots(analytics, s, s.p1, 1) == {
        "1": ("Q1", 10, 3, _d("63.3"), 0, _d("0.0"), 3, 0, _d("0.0")),
        "2": ("Q2", 10, 3, _d("68.3"), 0, _d("0.0"), 3, 0, _d("0.0")),
        "10": ("Q10", 10, 3, _d("46.7"), 1, _d("33.3"), 3, 1, _d("33.3")),
    }
    assert _slots(analytics, s, s.p1, 2) == {
        "1": ("Q1", 10, 2, _d("60.0"), 0, _d("0.0"), 2, 0, _d("0.0")),
        "2": ("Q2", 10, 2, _d("65.0"), 0, _d("0.0"), 2, 1, _d("50.0")),
        "10": ("Q10", 10, 2, _d("55.0"), 0, _d("0.0"), 1, 0, _d("0.0")),  # one had no AI mark
    }
    # The deleted Law paper keeps its analysis.
    law = _slots(analytics, s, s.p2, 1)
    assert law["1"][2:6] == (5, _d("50.0"), 1, _d("20.0"))
    assert law["10"][6:] == (5, 1, _d("20.0"))
    assert [v.version for v in analytics.paper_versions(cid, s.p2)] == [1]
    # Unknown paper or version: nothing.
    assert list(analytics.paper_versions(cid, BlueprintId(s.college.id))) == []
    assert list(analytics.question_counts(cid, s.p1, 3)) == []


def check_agreement(analytics: AnalyticsRepository, s: Scenario) -> None:
    cid = s.college.id
    rows = {r.subject_id: r for r in analytics.agreement(cid, AnalyticsFilter())}
    accounts, law = rows[s.accounts.id], rows[s.law.id]
    assert (accounts.subject_name, accounts.compared, accounts.changed) == ("Accounts", 14, 2)
    assert (accounts.mean_gap, accounts.changed_share) == (_d("1.4"), _d("14.3"))
    assert (law.subject_code, law.compared, law.changed) == ("ZZLAW", 15, 1)
    assert (law.mean_gap, law.changed_share) == (_d("0.7"), _d("6.7"))
    newer = list(analytics.agreement(cid, AnalyticsFilter(year="2025-26")))
    assert [(r.subject_id, r.compared, r.mean_gap, r.changed_share) for r in newer] == [
        (s.accounts.id, 5, _d("2.0"), _d("20.0"))
    ]


def check_all(analytics: AnalyticsRepository, s: Scenario) -> None:
    check_groups(analytics, s)
    check_filters(analytics, s)
    check_pass_percent(analytics, s)
    check_options(analytics, s)
    check_questions(analytics, s)
    check_agreement(analytics, s)


def check_empty(analytics: AnalyticsRepository, s: Scenario) -> None:
    """Another college (or a session asking for one) sees none of the scenario."""
    cid = s.college.id
    for by in GroupBy:
        assert list(analytics.groups(cid, by, AnalyticsFilter(), 40)) == []
    assert list(analytics.agreement(cid, AnalyticsFilter())) == []
    assert list(analytics.paper_versions(cid, s.p1)) == []
    assert list(analytics.question_counts(cid, s.p1, 1)) == []
    found = analytics.options(cid)
    assert (found.years, found.subjects, found.exam_codes) == ((), (), ())
