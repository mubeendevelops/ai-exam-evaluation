"""The Governor's dashboard over HTTP (P39; D248-D250, D261): ``GET /governor/summary`` on the
demo seed plus the shared scenario (``governor_contract``): only the Governor (the admin and
the SME 403), only the caller's college, mark figures from frozen records only, and never a
student in the response."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tarn_adapters.config import Settings
from tarn_api.app import create_app
from tarn_api.testing import MemoryBackends
from tarn_core.domain.tenancy import Role
from tarn_core.seed import DEV_PASSWORD
from tarn_core.testing.auth_world import AuthWorld
from tarn_core.testing.builders import CollegeFixture
from tarn_core.testing.governor_contract import Scenario, build
from tarn_core.testing.seed_world import seed_in_memory

BASE = "/api/v1"
SUMMARY = f"{BASE}/governor/summary"
GOVERNOR = "governor@demo-com.example.test"
ENG_GOVERNOR = "governor@demo-eng.example.test"


class Demo:
    def __init__(self, client: TestClient, backends: MemoryBackends, scenario: Scenario) -> None:
        self.client = client
        self.backends = backends
        self.scenario = scenario
        self.governor = self.login("DEMO_COM", GOVERNOR)
        self.admin = self.login("DEMO_COM", "admin@demo-com.example.test")
        self.sme = self.login("DEMO_COM", "suresh.naik@demo-com.example.test")
        self.eng_governor = self.login("DEMO_ENG", ENG_GOVERNOR)

    def login(self, institution: str, email: str) -> dict[str, str]:
        response = self.client.post(
            f"{BASE}/auth/login",
            json={"institution_id": institution, "email": email, "password": DEV_PASSWORD},
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def summary(self, who: dict[str, str]) -> Any:
        response = self.client.get(SUMMARY, headers=who)
        assert response.status_code == 200, response.text
        return response.json()


@pytest.fixture
def demo() -> Iterator[Demo]:
    backends = MemoryBackends()
    mem = backends.mem
    seed_in_memory(mem)
    world = AuthWorld(mem)
    for institution, email in (("DEMO_COM", GOVERNOR), ("DEMO_ENG", ENG_GOVERNOR)):
        tenant = mem.identity.find_tenant(institution)
        assert tenant is not None
        world.accounts.invite_governor(
            tenant.college_id, display_name="Governor", email=email, operator="test"
        )
        world.auth.accept_invite(tenant.college_id, mem.mailer.last_token(email), DEV_PASSWORD)
    tenant = mem.identity.find_tenant("DEMO_COM")
    assert tenant is not None
    cid = tenant.college_id
    users = mem.users.list(cid)
    college = CollegeFixture(
        college=mem.colleges.get(cid),
        teacher=next(u for u in users if u.role is Role.SME),
        admin=next(u for u in users if u.role is Role.ADMIN),
        students=tuple(mem.students.list(cid)),
    )
    scenario = build(mem, college)
    app = create_app(
        Settings(_env_file=None, device="cpu", rate_limits_enabled=False), backends=backends
    )
    with TestClient(app) as client:
        yield Demo(client, backends, scenario)


def test_the_governors_figures(demo: Demo) -> None:
    found = demo.summary(demo.governor)
    year = demo.scenario.year
    assert found["academic_year"]["start"] == year.start.isoformat()
    assert found["units_waiting"] == 2  # the seed has no submitted unit
    assert (found["frozen_this_year"], found["booklets_marked"], found["booklets_unmarked"]) == (
        2,
        5,
        1,
    )
    assert (found["mean_percent"], found["pass_rate"], found["pass_percent"]) == (46.1, 60.0, 40)
    assert found["open_report_requests"] == 0
    assert found["overdue_units"] >= 2
    kinds = [a["kind"] for a in found["attention"]]
    assert kinds[:2] == ["submitted", "submitted"] and set(kinds[2:]) == {"overdue"}
    first = found["attention"][0]
    assert first["unit_id"] == str(demo.scenario.units["u4"])
    assert first["owner_name"] and first["paper_title"] and first["subject_name"]
    assert len([k for k in kinds if k == "overdue"]) == found["overdue_units"]


def test_no_student_is_named(demo: Demo) -> None:
    text = demo.client.get(SUMMARY, headers=demo.governor).text
    cid = demo.scenario.college.id
    for student in demo.backends.mem.students.list(cid):
        assert student.name not in text and student.usn not in text


def test_only_the_governor_sees_marks(demo: Demo) -> None:
    for who in (demo.admin, demo.sme):
        response = demo.client.get(SUMMARY, headers=who)
        assert response.status_code == 403
        assert "mean" not in response.text
    assert demo.client.get(SUMMARY).status_code == 401


def test_another_college_counts_its_own(demo: Demo) -> None:
    found = demo.summary(demo.eng_governor)
    assert (found["units_waiting"], found["frozen_this_year"], found["booklets_marked"]) == (
        0,
        0,
        0,
    )
    assert found["mean_percent"] is None and found["pass_rate"] is None
    assert all(a["kind"] == "overdue" for a in found["attention"])
    com = {str(u) for u in demo.scenario.units.values()}
    assert not {a["unit_id"] for a in found["attention"]} & com
