"""The Governor's audit log browser over HTTP (P42; D254, D210) on the demo seed plus the shared
scenario (``audit_log_contract``): only the Governor (the admin and the SME 403), only the
caller's college, and never an event's before/after, a roll number, a note, a mark or a student
in a response. Mutation-checked in P42: mapping ``after`` into the row (and the response) makes
``test_no_detail_ever_leaves`` fail; giving the admin ``view_audit`` fails
``test_only_the_governor`` and the persona sweep."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tarn_adapters.config import Settings
from tarn_api.app import create_app
from tarn_api.testing import MemoryBackends
from tarn_core.domain.audit import AuditAction
from tarn_core.domain.audit_view import AuditFilter
from tarn_core.domain.tenancy import Role
from tarn_core.seed import DEV_PASSWORD
from tarn_core.testing import audit_log_contract as contract
from tarn_core.testing.auth_world import AuthWorld
from tarn_core.testing.builders import CollegeFixture, make_services
from tarn_core.testing.seed_world import seed_in_memory

BASE = "/api/v1"
GOVERNOR = "governor@demo-com.example.test"
ENG_GOVERNOR = "governor@demo-eng.example.test"
EXTRA_LOGINS = 60  # at one instant: more than a page, told apart by id only


class Demo:
    def __init__(
        self,
        client: TestClient,
        backends: MemoryBackends,
        scenario: contract.Scenario,
        other: contract.Scenario,
    ) -> None:
        self.client = client
        self.backends = backends
        self.s = scenario
        self.other = other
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

    def get(self, who: dict[str, str], path: str = "/audit-events", **params: Any) -> Any:
        response = self.client.get(f"{BASE}{path}", headers=who, params=params)
        assert response.status_code == 200, response.text
        return response.json()

    def walk(self, who: dict[str, str], **params: Any) -> list[dict[str, Any]]:
        """Every event of the filter, page by page."""
        events: list[dict[str, Any]] = []
        before: str | None = None
        for _ in range(50):
            page = self.get(who, **params, **({"before": before} if before else {}))
            events.extend(page["events"])
            before = page["next"]
            if before is None:
                return events
        raise AssertionError("the walk does not end")


def _college_of(mem: Any, institution: str) -> CollegeFixture:
    tenant = mem.identity.find_tenant(institution)
    assert tenant is not None
    cid = tenant.college_id
    users = mem.users.list(cid)
    return CollegeFixture(
        college=mem.colleges.get(cid),
        teacher=next(u for u in users if u.role is Role.SME),
        admin=next(u for u in users if u.role is Role.ADMIN),
        students=tuple(mem.students.list(cid)),
    )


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
    com, eng = _college_of(mem, "DEMO_COM"), _college_of(mem, "DEMO_ENG")
    services = make_services(mem)
    scenario = contract.build(mem, services, com, mem.clock)
    other = contract.build(mem, make_services(mem), eng, mem.clock)
    for _ in range(EXTRA_LOGINS):
        mem.runtime.record(com.id, com.teacher.id, AuditAction.LOGIN)
    app = create_app(
        Settings(_env_file=None, device="cpu", rate_limits_enabled=False), backends=backends
    )
    with TestClient(app) as client:
        yield Demo(client, backends, scenario, other)


def test_the_log_pages_newest_first_without_gaps_or_repeats(demo: Demo) -> None:
    first = demo.get(demo.governor)
    assert len(first["events"]) == 50 and first["next"] is not None
    whole = demo.walk(demo.governor)
    expected = demo.backends.mem.audit_log.page(
        demo.s.college.id, AuditFilter(), before=None, limit=10_000
    )
    assert [e["id"] for e in whole] == [str(r.id) for r in expected]
    assert len(whole) > 50 + EXTRA_LOGINS - 1
    assert [e["at"] for e in whole] == sorted((e["at"] for e in whole), reverse=True)
    last = demo.get(demo.governor, before=first["next"])
    assert last["events"][0]["id"] == whole[50]["id"]
    # A page that ends the log has no next page.
    assert demo.walk(demo.governor, group="system")[-1]["id"] in {e["id"] for e in whole}


def test_one_row_has_the_words_the_actor_and_the_unit(demo: Demo) -> None:
    created = demo.get(demo.governor, group="units", unit_code=demo.s.unit_one.lower())
    event = next(e for e in created["events"] if e["action"] == "unit.created")
    assert set(event) == {
        "id",
        "at",
        "action",
        "label",
        "group",
        "actor_kind",
        "actor_id",
        "actor_name",
        "actor_role",
        "unit_code",
        "content_code",
    }
    assert event["label"] == "Unit created" and event["group"] == "units"
    assert (event["actor_kind"], event["actor_role"]) == ("user", "admin")
    assert event["actor_name"] == demo.s.college.admin.display_name
    assert event["unit_code"] == demo.s.unit_one and event["content_code"] is None
    content = [e for e in demo.walk(demo.governor, group="content") if e["content_code"]]
    assert {e["content_code"] for e in content} >= {contract.PAPER_CODE, demo.s.question_code}
    system = demo.walk(demo.governor, actor="system")
    assert {e["actor_kind"] for e in system} == {"system"}
    operator = demo.walk(demo.governor, actor="operator")
    assert {e["actor_kind"] for e in operator} == {"operator"}
    assert {"College suspended", "Governor invited"} <= {e["label"] for e in operator}
    mine = demo.walk(demo.governor, actor=str(demo.s.college.teacher.id))
    assert mine and {e["actor_id"] for e in mine} == {str(demo.s.college.teacher.id)}
    day = demo.s.first_day.isoformat()
    assert {e["at"][:10] for e in demo.walk(demo.governor, **{"from": day, "to": day})} == {day}


def test_the_options(demo: Demo) -> None:
    options = demo.get(demo.governor, "/audit-events/options")
    assert [g["key"] for g in options["groups"]] == [
        "access",
        "units",
        "marking",
        "content",
        "reports",
        "system",
    ]
    assert options["groups"][0]["label"] == "Sign-in and accounts"
    keys = [a["key"] for a in options["actors"]]
    assert keys[-2:] == ["system", "operator"]
    assert str(demo.s.college.teacher.id) in keys
    assert str(demo.other.college.teacher.id) not in keys  # another college's account


def test_bad_filters_are_refused(demo: Demo) -> None:
    for params in (
        {"before": "nonsense"},
        {"before": "1." + "0" * 31},
        {"actor": "everyone"},
        {"group": "secrets"},
        {"from": "2026-12-02", "to": "2026-12-01"},
        {"from": "yesterday"},
        {"unit_code": "x" * 51},
    ):
        response = demo.client.get(f"{BASE}/audit-events", headers=demo.governor, params=params)
        assert response.status_code == 422, (params, response.text)


def test_no_detail_ever_leaves(demo: Demo) -> None:
    """The scenario's events hold a roll number, a note, a mark and a name in before/after (and
    a student's name in a failed sign-in): none may appear anywhere in any response, and no
    response has a before or after at all."""
    everything = [
        demo.client.get(f"{BASE}/audit-events/options", headers=demo.governor).text,
        demo.client.get(f"{BASE}/audit-events", headers=demo.governor).text,
    ]
    pages = demo.walk(demo.governor)
    everything.append(repr(pages))
    for group in ("access", "units", "marking", "content", "system"):
        everything.append(
            demo.client.get(
                f"{BASE}/audit-events", params={"group": group}, headers=demo.governor
            ).text
        )
    text = "\n".join(everything)
    for secret in contract.SECRETS:
        assert secret not in text, secret
    for event in pages:
        assert "before" not in event and "after" not in event
    for student in demo.backends.mem.students.list(demo.s.college.id):
        assert student.name not in text and student.usn not in text
    assert '"before"' not in text and '"after"' not in text and "booklet_id" not in text


def test_only_the_governor(demo: Demo) -> None:
    routes = [("GET", "/audit-events"), ("GET", "/audit-events/options")]
    for who in (demo.admin, demo.sme):
        for method, path in routes:
            response = demo.client.request(method, f"{BASE}{path}", headers=who)
            assert response.status_code == 403, (method, path, response.text)
    for method, path in routes:
        assert demo.client.request(method, f"{BASE}{path}").status_code == 401


def test_another_college_sees_its_own(demo: Demo) -> None:
    mine = {e["id"] for e in demo.walk(demo.governor)}
    theirs = demo.walk(demo.eng_governor)
    assert theirs and not mine & {e["id"] for e in theirs}
    names = {e["actor_name"] for e in theirs} - {None}
    assert demo.s.college.teacher.display_name not in names
    assert demo.other.college.teacher.display_name in names
