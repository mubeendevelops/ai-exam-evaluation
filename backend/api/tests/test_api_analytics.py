"""The Governor's analytics, pass percentage and SME workload over HTTP (P41; D249, D250,
D258, D265-D268) on the demo seed plus the shared scenario (``analytics_contract``): only the
Governor (the admin and the SME 403 on every route; mutation-checked by giving the admin
``view_marks``), only the caller's college, never a student in a response."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tarn_adapters.config import Settings
from tarn_api.app import create_app
from tarn_api.testing import MemoryBackends
from tarn_core.domain.audit import AuditAction
from tarn_core.domain.tenancy import Role
from tarn_core.seed import DEV_PASSWORD
from tarn_core.testing import analytics_contract
from tarn_core.testing.auth_world import AuthWorld
from tarn_core.testing.builders import CollegeFixture
from tarn_core.testing.seed_world import seed_in_memory

BASE = "/api/v1"
GOVERNOR = "governor@demo-com.example.test"
ENG_GOVERNOR = "governor@demo-eng.example.test"


class Demo:
    def __init__(
        self, client: TestClient, backends: MemoryBackends, scenario: analytics_contract.Scenario
    ) -> None:
        self.client = client
        self.backends = backends
        self.s = scenario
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

    def get(self, path: str, who: dict[str, str], **params: Any) -> Any:
        response = self.client.get(f"{BASE}{path}", headers=who, params=params)
        assert response.status_code == 200, response.text
        return response.json()

    def routes(self) -> list[tuple[str, str, dict[str, Any]]]:
        """Every P41 route with a valid request."""
        return [
            ("GET", "/analytics/options", {}),
            ("GET", "/analytics/groups", {"params": {"by": "subject"}}),
            ("GET", "/analytics/trend", {"params": {"subject_id": str(self.s.accounts.id)}}),
            ("GET", f"/analytics/papers/{self.s.p1}/questions", {}),
            ("GET", "/analytics/agreement", {}),
            ("GET", "/college/pass-percent", {}),
            ("PUT", "/college/pass-percent", {"json": {"pass_percent": 55}}),
            ("GET", "/governor/workload", {}),
        ]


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
    scenario = analytics_contract.build(mem, college)
    app = create_app(
        Settings(_env_file=None, device="cpu", rate_limits_enabled=False), backends=backends
    )
    with TestClient(app) as client:
        yield Demo(client, backends, scenario)


def test_the_groups_trend_and_options(demo: Demo) -> None:
    subjects = demo.get("/analytics/groups", demo.governor, by="subject")
    assert subjects["by"] == "subject" and subjects["pass_percent"] == 40
    accounts = next(g for g in subjects["groups"] if g["key"] == str(demo.s.accounts.id))
    assert (accounts["label"], accounts["marked"], accounts["unmarked"]) == ("Accounts", 5, 1)
    assert (accounts["mean_percent"], accounts["median_percent"]) == (59.7, 50.0)
    assert (accounts["lowest_percent"], accounts["highest_percent"]) == (38.3, 100.0)
    assert (accounts["pass_rate"], accounts["small_group"]) == (80.0, False)
    assert accounts["distribution"] == [0, 0, 0, 1, 1, 1, 0, 1, 0, 1]

    years = demo.get("/analytics/groups", demo.governor, by="year", exam_code="zz-law-mid")
    assert [(g["key"], g["marked"]) for g in years["groups"]] == [("2024-25", 5)]
    assert years["filter"] == {"year": None, "subject_id": None, "exam_code": "zz-law-mid"}

    trend = demo.get("/analytics/trend", demo.governor, subject_id=str(demo.s.accounts.id))
    assert [(g["key"], g["small_group"]) for g in trend["groups"]] == [
        ("2024-25", True),
        ("2025-26", True),
    ]
    for bad in ({}, {"subject_id": str(demo.s.accounts.id), "exam_code": "ZZ-ACC-END"}):
        response = demo.client.get(f"{BASE}/analytics/trend", headers=demo.governor, params=bad)
        assert response.status_code == 422, response.text
    response = demo.client.get(
        f"{BASE}/analytics/groups", headers=demo.governor, params={"by": "student"}
    )
    assert response.status_code == 422

    options = demo.get("/analytics/options", demo.governor)
    assert options["years"] == ["2024-25", "2025-26"]
    assert {"ZZ-ACC-END", "ZZ-LAW-MID"} <= set(options["exam_codes"])


def test_the_question_analysis_and_agreement(demo: Demo) -> None:
    found = demo.get(f"/analytics/papers/{demo.s.p1}/questions", demo.governor)
    assert (found["version"], found["versions"]) == (2, [2, 1])
    assert [s["label"] for s in found["slots"]] == ["1", "2", "10"]
    older = demo.get(f"/analytics/papers/{demo.s.p1}/questions", demo.governor, version=1)
    ten = older["slots"][2]
    assert (ten["mean_percent"], ten["zero_share"], ten["changed_share"]) == (46.7, 33.3, 33.3)
    law = demo.get(f"/analytics/papers/{demo.s.p2}/questions", demo.governor)  # deleted paper
    assert law["title"] == "Law mid-term"
    for path, params in (
        (f"/analytics/papers/{demo.s.p1}/questions", {"version": 3}),
        (f"/analytics/papers/{demo.s.accounts.id}/questions", {}),
    ):
        response = demo.client.get(f"{BASE}{path}", headers=demo.governor, params=params)
        assert response.status_code == 404

    agreement = demo.get("/analytics/agreement", demo.governor)
    rows = {r["subject_name"]: r for r in agreement["subjects"]}
    assert (rows["Accounts"]["mean_gap_percent"], rows["Accounts"]["changed_share"]) == (1.4, 14.3)
    assert set(rows["Accounts"]) == {
        "subject_id",
        "subject_name",
        "subject_code",
        "compared",
        "mean_gap_percent",
        "changed_share",
        "small_group",
    }  # nothing per SME


def test_the_pass_percentage_setting(demo: Demo) -> None:
    assert demo.get("/college/pass-percent", demo.governor) == {"pass_percent": 40, "default": 40}
    url = f"{BASE}/college/pass-percent"
    for bad in (0, 101, "forty", 40.5):
        response = demo.client.put(url, headers=demo.governor, json={"pass_percent": bad})
        assert response.status_code == 422, bad
    response = demo.client.put(url, headers=demo.governor, json={"pass_percent": 60})
    assert response.status_code == 200 and response.json()["pass_percent"] == 60
    subjects = demo.get("/analytics/groups", demo.governor, by="subject")
    accounts = next(g for g in subjects["groups"] if g["key"] == str(demo.s.accounts.id))
    assert (subjects["pass_percent"], accounts["pass_rate"], accounts["mean_percent"]) == (
        60,
        40.0,
        59.7,
    )
    assert demo.get("/governor/summary", demo.governor)["pass_percent"] == 60
    events = [
        e
        for e in demo.backends.mem.audit.events
        if e.action is AuditAction.COLLEGE_PASS_PERCENT_SET
    ]
    assert [(e.before, e.after) for e in events] == [({"pass_percent": 40}, {"pass_percent": 60})]
    # Another college keeps its own.
    assert demo.get("/college/pass-percent", demo.eng_governor)["pass_percent"] == 40


def test_the_workload(demo: Demo) -> None:
    found = demo.get("/governor/workload", demo.governor)
    assert found["smes"], found
    names = [r["display_name"] for r in found["smes"]]
    assert names == sorted(names, key=str.lower)
    teacher = next(r for r in found["smes"] if r["user_id"] == str(demo.s.college.teacher.id))
    # The scenario's a1, a2, b1 are frozen and s1 submitted, all the seed SME's.
    assert (teacher["frozen_units"], teacher["submitted_units"]) == (3, 1)
    assert teacher["handed_in"] == 4
    totals = found["totals"]
    assert totals["handed_in"] == sum(r["handed_in"] for r in found["smes"])
    assert totals["booklets_pending"] == sum(r["booklets_pending"] for r in found["smes"])
    text = str(found)
    assert "mean" not in text and "percent" not in text  # no marks


def test_no_student_is_named(demo: Demo) -> None:
    cid = demo.s.college.id
    students = demo.backends.mem.students.list(cid)
    for method, path, extra in demo.routes():
        if method != "GET":
            continue
        text = demo.client.get(f"{BASE}{path}", headers=demo.governor, **extra).text
        for student in students:
            assert student.name not in text and student.usn not in text, path


def test_only_the_governor(demo: Demo) -> None:
    """The admin never sees marks (D167): mutation-checked in P41 by giving the admin
    ``view_marks`` (this test and the persona sweep fail)."""
    for who in (demo.admin, demo.sme):
        for method, path, extra in demo.routes():
            response = demo.client.request(method, f"{BASE}{path}", headers=who, **extra)
            assert response.status_code == 403, (method, path, response.text)
    assert demo.backends.mem.colleges.get(demo.s.college.id).pass_percent == 40
    for method, path, extra in demo.routes():
        assert demo.client.request(method, f"{BASE}{path}", **extra).status_code == 401


def test_another_college_sees_its_own(demo: Demo) -> None:
    assert demo.get("/analytics/groups", demo.eng_governor, by="subject")["groups"] == []
    assert demo.get("/analytics/agreement", demo.eng_governor)["subjects"] == []
    assert demo.get("/analytics/options", demo.eng_governor)["years"] == []
    response = demo.client.get(
        f"{BASE}/analytics/papers/{demo.s.p1}/questions", headers=demo.eng_governor
    )
    assert response.status_code == 404
    workload = demo.get("/governor/workload", demo.eng_governor)
    assert str(demo.s.college.teacher.id) not in {r["user_id"] for r in workload["smes"]}
