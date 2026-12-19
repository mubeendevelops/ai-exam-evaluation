"""The Governor's analytics and SME workload (P41; D249, D250, D258, D265-D268): the domain
rules, the in-memory twin on the shared scenario (``analytics_contract``), the services'
capability checks, the pass percentage (figures change, records do not) and the workload's
credit after a transfer (``reports_contract``)."""

from dataclasses import replace
from decimal import Decimal
from uuid import UUID

import pytest

from tarn_core.domain.analytics import (
    BANDS,
    AgreementCounts,
    AnalyticsFilter,
    GroupBy,
    GroupCounts,
    SlotCounts,
    band,
    median,
    one_decimal,
    percent,
    slot_order,
    small_group,
)
from tarn_core.domain.audit import AuditAction
from tarn_core.domain.overview import HandedIn, SmeStatus, pooled
from tarn_core.domain.reports import TurnaroundCounts
from tarn_core.domain.tenancy import Role, User
from tarn_core.errors import InvariantError, NotFoundError, PermissionDeniedError
from tarn_core.ids import BlueprintId, CollegeId, SubjectId, UserId
from tarn_core.services.analytics import AnalyticsService
from tarn_core.services.governor import GovernorService
from tarn_core.testing import InMemory, analytics_contract
from tarn_core.testing.builders import add_college, make_services
from tarn_core.testing.reports_contract import build as build_reports
from tarn_core.testing.reports_contract import check_handed_in

D = Decimal


def _governor(mem: InMemory, cid: CollegeId) -> User:
    user = User(
        id=UserId(mem.ids.new()),
        college_id=cid,
        display_name="Governor",
        email=f"governor.{cid.hex[:6]}@example.test",
        role=Role.GOVERNOR,
    )
    mem.users.save(cid, user)
    return user


def _analytics(mem: InMemory) -> AnalyticsService:
    return AnalyticsService(
        analytics=mem.analytics, colleges=mem.colleges, users=mem.users, runtime=mem.runtime
    )


def _governor_service(mem: InMemory) -> GovernorService:
    return GovernorService(
        overview=mem.overview,
        analytics=mem.analytics,
        colleges=mem.colleges,
        users=mem.users,
        content=mem.content,
        runtime=mem.runtime,
        report_requests=mem.report_requests,
    )


@pytest.fixture
def mem() -> InMemory:
    return InMemory()


# --- domain -----------------------------------------------------------------------------------


def test_the_median_of_odd_and_even_counts_is_exact() -> None:
    assert median([]) is None
    assert median([D(7)]) == D(7)
    assert median([D(3), D(1), D(2)]) == D(2)
    assert median([D(40), D(0), D(60), D(100)]) == D(50)  # the two middle values averaged
    # The case floating point gets wrong (D266): (39.5 + 39.6) / 2 = 39.55 rounds to 39.6.
    assert one_decimal(median([D("39.5"), D("39.6")])) == D("39.6")
    assert one_decimal(D("0.05")) == D("0.1") and one_decimal(None) is None


def test_the_bands_hold_their_lower_edge_and_full_marks_go_last() -> None:
    assert BANDS == 10
    assert band(D(0), D(50)) == 0
    assert band(D("19.99"), D(50)) == 3  # 39.98 %
    assert band(D(20), D(50)) == 4  # exactly 40 %
    assert band(D("49.99"), D(50)) == 9
    assert band(D(50), D(50)) == 9  # 100 %
    with pytest.raises(InvariantError):
        band(D(1), D(0))  # no marks to give: no percent
    with pytest.raises(InvariantError):
        percent(D(1), D(0))


def test_small_groups_are_under_five() -> None:
    assert small_group(0) and small_group(4) and not small_group(5)
    with pytest.raises(InvariantError):
        small_group(-1)


def test_unmarked_booklets_stay_out_of_the_figures() -> None:
    group = GroupCounts(
        key="2024-25",
        label="2024-25",
        booklets=4,
        marked=1,
        unmarked=3,
        percent_sum=D(80),
        median=D(80),
        lowest=D(80),
        highest=D(80),
        passed=1,
        bands=(0,) * 8 + (1, 0),
    )
    assert (group.mean_percent, group.pass_rate, group.small_group) == (D("80.0"), D("100.0"), True)
    nobody = GroupCounts(key="x", label="x", booklets=2, unmarked=2)
    assert nobody.mean_percent is None and nobody.median_percent is None
    assert nobody.pass_rate is None


def test_the_counts_refuse_what_cannot_be_true() -> None:
    with pytest.raises(InvariantError):  # a band count off the marked count
        GroupCounts(
            key="x", label="x", booklets=1, marked=1, median=D(1), lowest=D(1), highest=D(1)
        )
    with pytest.raises(InvariantError):  # more passed than marked
        GroupCounts(key="x", label="x", booklets=1, passed=1)
    with pytest.raises(InvariantError):  # a median without marks
        GroupCounts(key="x", label="x", median=D(1))
    with pytest.raises(InvariantError):
        SlotCounts(label="1", answers=1, compared=1, changed=2)
    with pytest.raises(InvariantError):
        AgreementCounts(
            subject_id=SubjectId(UUID(int=1)),
            subject_name="S",
            subject_code="S",
            compared=1,
            gap_sum=D(5),
        )
    with pytest.raises(InvariantError):
        AnalyticsFilter(year="x" * 21)
    with pytest.raises(InvariantError):
        AnalyticsFilter(exam_code="x" * 41)
    with pytest.raises(InvariantError):
        HandedIn(handed_in=1, on_time=2)


def test_the_filter_ignores_case_and_spaces() -> None:
    where = AnalyticsFilter(year=" 2024-25", exam_code="acc-end ")
    sid = SubjectId(UUID(int=2))
    assert where.keeps(year="2024-25", subject_id=sid, exam_code="ACC-END")
    assert not where.keeps(year="2025-26", subject_id=sid, exam_code="ACC-END")


def test_the_slot_order_is_the_papers() -> None:
    document = {
        "sections": [
            {"items": [{"type": "question", "label": "2"}, {"type": "question", "label": "10"}]},
            {
                "items": [
                    {"type": "or", "alternatives": [{"label": "11"}, {"label": "3"}]},
                    {"type": "question", "label": "12", "parts": [{"label": "a"}, {"label": "b"}]},
                ]
            },
            "nonsense",
        ]
    }
    assert slot_order(document) == ("2", "10", "11", "3", "12.a", "12.b")  # type: ignore[arg-type]
    assert slot_order({}) == ()


def test_the_workload_totals_are_pooled() -> None:
    rows = [
        HandedIn(
            submitted=1,
            frozen=1,
            handed_in=2,
            on_time=2,
            turnaround=TurnaroundCounts(units=2, seconds=D(2 * 86_400)),
        ),
        HandedIn(
            submitted=1,
            handed_in=1,
            on_time=0,
            turnaround=TurnaroundCounts(units=1, seconds=D(8 * 86_400)),
        ),
    ]
    total = pooled(rows)
    # 2 of 3 on time (not the mean of 100 % and 0 %); (2 + 8) days over 3 units.
    assert (total.on_time_rate, total.average_turnaround_days) == (D("66.7"), D("3.3"))
    assert pooled([]) == HandedIn()


# --- the in-memory twin on the shared scenario -------------------------------------------------


def test_the_figures_in_memory_match_the_hand_counts(mem: InMemory) -> None:
    a = add_college(mem, "AAA")
    b = add_college(mem, "BBB")
    scenario = analytics_contract.build(mem, a)
    analytics_contract.check_all(mem.analytics, scenario)
    analytics_contract.check_empty(mem.analytics, replace(scenario, college=b))
    # B's identical set is counted on its own; A's figures stay.
    analytics_contract.check_all(mem.analytics, analytics_contract.build(mem, b))
    analytics_contract.check_all(mem.analytics, scenario)


def test_the_workload_credit_follows_the_unit_after_a_transfer(mem: InMemory) -> None:
    scenario = build_reports(mem, make_services(mem), add_college(mem, "A"))
    check_handed_in(mem.overview, scenario)


# --- the services ------------------------------------------------------------------------------


def test_only_the_governor_reads_the_analytics(mem: InMemory) -> None:
    college = add_college(mem, "AAA")
    scenario = analytics_contract.build(mem, college)
    service = _analytics(mem)
    for who in (college.admin, college.teacher):
        for call in (
            lambda u: service.options(college.id, u),
            lambda u: service.groups(college.id, u, GroupBy.SUBJECT, AnalyticsFilter()),
            lambda u: service.trend(college.id, u, subject_id=scenario.accounts.id),
            lambda u: service.questions(college.id, u, scenario.p1),
            lambda u: service.agreement(college.id, u, AnalyticsFilter()),
            lambda u: service.pass_percent(college.id, u),
            lambda u: service.set_pass_percent(college.id, u, 50),
            lambda u: _governor_service(mem).workload(college.id, u),
        ):
            with pytest.raises(PermissionDeniedError):
                call(who.id)
    assert mem.colleges.get(college.id).pass_percent == 40


def test_the_service_sorts_and_orders(mem: InMemory) -> None:
    college = add_college(mem, "AAA")
    scenario = analytics_contract.build(mem, college)
    governor = _governor(mem, college.id)
    service = _analytics(mem)
    subjects = service.groups(college.id, governor.id, GroupBy.SUBJECT, AnalyticsFilter())
    assert [g.label for g in subjects.rows] == ["Accounts", "Business Law"]
    assert subjects.pass_percent == 40
    papers = service.groups(college.id, governor.id, GroupBy.PAPER, AnalyticsFilter())
    assert [g.code for g in papers.rows] == ["ZZ-ACC-END", "ZZ-LAW-MID"]
    trend = service.trend(college.id, governor.id, subject_id=scenario.accounts.id)
    assert [(g.key, g.marked) for g in trend.rows] == [("2024-25", 3), ("2025-26", 2)]
    by_code = service.trend(college.id, governor.id, exam_code=" zz-law-mid ")
    assert [g.key for g in by_code.rows] == ["2024-25"]
    for bad in ({}, {"subject_id": scenario.accounts.id, "exam_code": "ZZ-ACC-END"}):
        with pytest.raises(InvariantError):
            service.trend(college.id, governor.id, **bad)  # type: ignore[arg-type]
    newest = service.questions(college.id, governor.id, scenario.p1)
    assert (newest.paper.version, newest.versions) == (2, (2, 1))
    assert [s.label for s in newest.slots] == ["1", "2", "10"]  # paper order, not text order
    assert service.questions(college.id, governor.id, scenario.p1, 1).paper.version == 1
    for paper, version in ((scenario.p1, 3), (BlueprintId(college.id), None)):
        with pytest.raises(NotFoundError):
            service.questions(college.id, governor.id, paper, version)
    agreement = service.agreement(college.id, governor.id, AnalyticsFilter())
    assert [r.subject_name for r in agreement.rows] == ["Accounts", "Business Law"]
    options = service.options(college.id, governor.id)
    assert options.years == ("2024-25", "2025-26")
    assert [s.name for s in options.subjects] == ["Accounts", "Business Law"]
    assert options.exam_codes == ("ZZ-ACC-END", "ZZ-LAW-MID")


def test_the_pass_percentage_changes_figures_not_records(mem: InMemory) -> None:
    college = add_college(mem, "AAA")
    scenario = analytics_contract.build(mem, college)
    governor = _governor(mem, college.id)
    service = _analytics(mem)
    records = list(mem.units.frozen_records(college.id))
    before = service.groups(college.id, governor.id, GroupBy.SUBJECT, AnalyticsFilter())
    assert service.pass_percent(college.id, governor.id) == 40

    assert service.set_pass_percent(college.id, governor.id, 60) == 60
    after = service.groups(college.id, governor.id, GroupBy.SUBJECT, AnalyticsFilter())
    accounts = next(g for g in after.rows if g.key == str(scenario.accounts.id))
    assert (after.pass_percent, accounts.passed, accounts.pass_rate) == (60, 2, D("40.0"))
    assert [g.mean_percent for g in after.rows] == [g.mean_percent for g in before.rows]
    assert list(mem.units.frozen_records(college.id)) == records  # no record changed
    events = [e for e in mem.audit.events if e.action is AuditAction.COLLEGE_PASS_PERCENT_SET]
    assert [(e.actor_id, e.before, e.after) for e in events] == [
        (governor.id, {"pass_percent": 40}, {"pass_percent": 60})
    ]
    # The same value again writes and audits nothing; out of range is refused.
    service.set_pass_percent(college.id, governor.id, 60)
    assert len([e for e in mem.audit.events if e.action is events[0].action]) == 1
    for bad in (0, 101):
        with pytest.raises(InvariantError):
            service.set_pass_percent(college.id, governor.id, bad)
    assert mem.colleges.get(college.id).pass_percent == 60


def test_the_workload_rows_and_totals(mem: InMemory) -> None:
    college = add_college(mem, "A")
    scenario = build_reports(mem, make_services(mem), college)
    governor = _governor(mem, college.id)
    found = _governor_service(mem).workload(college.id, governor.id)
    rows = {r.progress.user_id: r for r in found.rows}
    first, second = rows[scenario.first.id], rows[scenario.second.id]
    assert first.handed.handed_in == 6 and second.handed.handed_in == 1  # u5 went with its unit
    assert first.progress.status is SmeStatus.ACTIVE  # owns the open u3
    assert second.progress.status is SmeStatus.IDLE
    assert found.totals.handed_in == sum(r.handed.handed_in for r in found.rows)
    assert found.booklets_pending == sum(r.progress.pending for r in found.rows) == 3
    assert governor.id not in rows and college.admin.id not in rows
