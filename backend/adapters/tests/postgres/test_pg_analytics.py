"""The Governor's analytics on PostgreSQL (P41, migration 0024; D249, D265, D266): the shared
scenario computed by SQL aggregates as ``tarn_app`` under row-level security, with the paper
deleted after the freeze still counted and the open and submitted units never counted; another
college's frozen records never enter a figure. The SME workload's grouped figures (D268) match
My Reports per SME, the transferred unit credited to its current owner."""

from dataclasses import replace

import pytest

from tarn_adapters.postgres.testing import Opener, new_college
from tarn_core.testing import analytics_contract
from tarn_core.testing.builders import make_services
from tarn_core.testing.reports_contract import build as build_reports
from tarn_core.testing.reports_contract import check_handed_in

pytestmark = pytest.mark.integration


def test_the_analytics_on_postgres_match_the_hand_counts(session: Opener) -> None:
    a = new_college(session, "ANA")
    b = new_college(session, "ANB")
    with session(a.id) as s:
        scenario = analytics_contract.build(s, a)
        analytics_contract.check_all(s.analytics, scenario)
    with session(b.id) as s:
        # B has nothing; B's session asking for A's college id sees nothing either.
        analytics_contract.check_empty(s.analytics, replace(scenario, college=b))
        analytics_contract.check_empty(s.analytics, scenario)
        # The same scenario in B, counted on its own.
        analytics_contract.check_all(s.analytics, analytics_contract.build(s, b))
    with session(a.id) as s:
        analytics_contract.check_all(s.analytics, scenario)


def test_the_workload_per_owner_on_postgres(session: Opener) -> None:
    a = new_college(session, "ANC")
    b = new_college(session, "AND")
    with session(a.id) as s:
        scenario = build_reports(s, make_services(s), a)
        check_handed_in(s.overview, scenario)
    with session(b.id) as s:
        assert dict(s.overview.handed_in_by_owner(a.id)) == {}
        assert dict(s.overview.handed_in_by_owner(b.id)) == {}
