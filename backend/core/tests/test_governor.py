"""The Governor's dashboard (P39; D248-D250, D261): the in-memory figures on the shared
scenario, the service's capability check and its names, and the analytics domain rules."""

from dataclasses import replace
from decimal import Decimal
from uuid import UUID

import pytest

from tarn_core.domain.analytics import (
    DEFAULT_PASS_PERCENT,
    YearMarks,
    check_pass_percent,
    mean_percent,
    passes,
    percent,
    rate,
)
from tarn_core.domain.overview import AttentionKind
from tarn_core.domain.tenancy import College, Role, User
from tarn_core.errors import InvariantError, PermissionDeniedError
from tarn_core.ids import CollegeId, UserId
from tarn_core.services.governor import GovernorService
from tarn_core.testing import InMemory
from tarn_core.testing.builders import add_college
from tarn_core.testing.governor_contract import build, check_attention, check_marks


def _service(mem: InMemory) -> GovernorService:
    return GovernorService(
        overview=mem.overview,
        analytics=mem.analytics,
        colleges=mem.colleges,
        users=mem.users,
        content=mem.content,
        runtime=mem.runtime,
        report_requests=mem.report_requests,
    )


def _governor(mem: InMemory, cid: CollegeId) -> User:
    user = User(
        id=UserId(mem.ids.new()),
        college_id=cid,
        display_name="Governor",
        email="governor@example.test",
        role=Role.GOVERNOR,
    )
    mem.users.save(cid, user)
    return user


@pytest.fixture
def mem() -> InMemory:
    return InMemory()


# --- domain -----------------------------------------------------------------------------------


def test_the_pass_percentage_is_a_whole_number_from_1_to_100() -> None:
    assert DEFAULT_PASS_PERCENT == 40
    for good in (1, 40, 100):
        assert check_pass_percent(good) == good
    for bad in (0, 101, -5, True):
        with pytest.raises(InvariantError):
            check_pass_percent(bad)
    with pytest.raises(InvariantError):
        College(id=CollegeId(UUID(int=1)), name="A", code="A", pass_percent=0)


def test_percent_and_the_exact_pass_rule() -> None:
    assert percent(Decimal(20), Decimal(50)) == Decimal(40)
    assert passes(Decimal(20), Decimal(50), 40)  # exactly 40 % passes
    assert not passes(Decimal("19.995"), Decimal(50), 40)  # 39.99 % fails, no rounding first
    assert passes(Decimal(50), Decimal(50), 100)
    assert passes(Decimal(0), Decimal(50), 1) is False
    for bad in ((Decimal(1), Decimal(0)), (Decimal(-1), Decimal(10))):
        with pytest.raises(InvariantError):
            percent(*bad)
    with pytest.raises(InvariantError):
        passes(Decimal(1), Decimal(2), 0)


def test_means_and_rates_round_half_up_to_one_decimal() -> None:
    assert mean_percent(Decimal(0), 0) is None
    assert mean_percent(Decimal("100.25"), 2) == Decimal("50.1")  # 50.125
    assert mean_percent(Decimal("100.3"), 2) == Decimal("50.2")  # 50.15 half up
    assert rate(0, 0) is None
    assert rate(1, 3) == Decimal("33.3")
    assert rate(2, 3) == Decimal("66.7")
    assert rate(3, 3) == Decimal("100.0")
    for part, whole in ((4, 3), (-1, 3), (0, -1)):
        with pytest.raises(InvariantError):
            rate(part, whole)


def test_year_marks_hold_together() -> None:
    assert YearMarks().mean_percent is None and YearMarks().pass_rate is None
    with pytest.raises(InvariantError):
        YearMarks(frozen_units=1, marked=1, passed=2)
    with pytest.raises(InvariantError):
        YearMarks(marked=1)  # booklets belong to frozen units
    with pytest.raises(InvariantError):
        YearMarks(frozen_units=1, percent_sum=Decimal(-1))


# --- repositories (the shared scenario) -------------------------------------------------------


def test_the_in_memory_figures_match_the_hand_counts(mem: InMemory) -> None:
    a = add_college(mem, "A")
    b = add_college(mem, "B")
    scenario = build(mem, a)
    check_marks(mem.analytics, scenario)
    check_attention(mem.overview, scenario)
    # Another college counts only its own: empty B, then B with the same scenario.
    assert mem.analytics.year_marks(b.id, scenario.year, 40) == YearMarks()
    assert list(mem.overview.attention(b.id, scenario.now.date(), 25)) == []
    check_marks(mem.analytics, build(mem, b))
    check_marks(mem.analytics, scenario)


# --- service ----------------------------------------------------------------------------------


def test_the_summary_is_the_governors_alone(mem: InMemory) -> None:
    a = add_college(mem, "A")
    build(mem, a)
    svc = _service(mem)
    for who in (a.admin.id, a.teacher.id):
        with pytest.raises(PermissionDeniedError):
            svc.summary(a.id, who)
    governor = _governor(mem, a.id)
    mem.users.save(a.id, replace(governor, active=False))
    with pytest.raises(PermissionDeniedError):
        svc.summary(a.id, governor.id)


def test_the_summary_on_the_scenario(mem: InMemory) -> None:
    a = add_college(mem, "A")
    s = build(mem, a)
    governor = _governor(mem, a.id)
    found = _service(mem).summary(a.id, governor.id)
    assert found.year == s.year
    assert (found.units_waiting, found.overdue_units) == (2, 2)
    assert (found.frozen_this_year, found.booklets_marked, found.booklets_unmarked) == (2, 5, 1)
    assert (found.mean_percent, found.pass_rate, found.pass_percent) == (
        Decimal("46.1"),
        Decimal("60.0"),
        40,
    )
    assert found.open_report_requests == 0
    assert [r.kind for r in found.attention] == [AttentionKind.SUBMITTED] * 2 + [
        AttentionKind.OVERDUE
    ] * 2
    first = found.attention[0]
    assert first.owner_name == a.teacher.display_name
    assert first.paper_title is not None and first.subject_name is not None
    # The college's pass percentage applies when read: the records stay as they were.
    mem.colleges.save(replace(mem.colleges.get(a.id), pass_percent=75))
    again = _service(mem).summary(a.id, governor.id)
    assert (again.pass_rate, again.pass_percent, again.mean_percent) == (
        Decimal("20.0"),
        75,
        Decimal("46.1"),
    )


def test_an_empty_college(mem: InMemory) -> None:
    a = add_college(mem, "A")
    governor = _governor(mem, a.id)
    found = _service(mem).summary(a.id, governor.id)
    assert (found.units_waiting, found.frozen_this_year, found.booklets_marked) == (0, 0, 0)
    assert found.mean_percent is None and found.pass_rate is None
    assert list(found.attention) == []
