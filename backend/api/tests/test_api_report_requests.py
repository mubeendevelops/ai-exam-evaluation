"""Report requests and the Governor's and admin's bells over HTTP (P43; D255, D256, D260).

The Governor asks, the admin initiates or declines, the Governor withdraws; 409 for a stale
version or an answered request; 403 for the wrong persona; another college's request is 404;
the dashboard counts the waiting ones; notices reach the admin's and the Governor's bells and
emails go out only after the commit, with no free text."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tarn_adapters.config import Settings
from tarn_api.app import create_app
from tarn_api.testing import MemoryBackends
from tarn_core.seed import DEV_PASSWORD
from tarn_core.testing.auth_world import AuthWorld
from tarn_core.testing.report_requests_contract import FREE_TEXTS
from tarn_core.testing.seed_world import seed_in_memory

BASE = "/api/v1"
REQUESTS = f"{BASE}/report-requests"
GOVERNOR = "governor@demo-com.example.test"
ENG_GOVERNOR = "governor@demo-eng.example.test"
BODY = {
    "title": FREE_TEXTS["title"],
    "purpose": "nirf",
    "scope": FREE_TEXTS["scope"],
    "period_from": "2026-07-01",
    "period_to": "2026-12-31",
    "needed_by": "2027-01-20",
    "note": FREE_TEXTS["note"],
}


class Demo:
    def __init__(self, client: TestClient, backends: MemoryBackends) -> None:
        self.client = client
        self.backends = backends
        self.governor = self.login("DEMO_COM", GOVERNOR)
        self.admin = self.login("DEMO_COM", "admin@demo-com.example.test")
        self.sme = self.login("DEMO_COM", "suresh.naik@demo-com.example.test")
        self.eng_governor = self.login("DEMO_ENG", ENG_GOVERNOR)
        self.eng_admin = self.login("DEMO_ENG", "admin@demo-eng.example.test")

    def login(self, institution: str, email: str) -> dict[str, str]:
        response = self.client.post(
            f"{BASE}/auth/login",
            json={"institution_id": institution, "email": email, "password": DEV_PASSWORD},
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def ask(self, **over: Any) -> Any:
        response = self.client.post(REQUESTS, json=BODY | over, headers=self.governor)
        assert response.status_code == 201, response.text
        return response.json()

    def notices(self, who: dict[str, str]) -> list[Any]:
        response = self.client.get(f"{BASE}/notifications", headers=who)
        assert response.status_code == 200, response.text
        return list(response.json()["items"])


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
    app = create_app(
        Settings(_env_file=None, device="cpu", rate_limits_enabled=False), backends=backends
    )
    with TestClient(app) as client:
        yield Demo(client, backends)


def test_the_governor_asks_and_the_admin_answers(demo: Demo) -> None:
    c = demo.client
    made = demo.ask()
    assert made["state"] == "requested" and made["version"] == 1
    assert made["requested_by"]["name"] == "Governor"
    assert (
        c.get(f"{BASE}/governor/summary", headers=demo.governor).json()["open_report_requests"] == 1
    )
    # Both read it; the SME may not.
    for who in (demo.admin, demo.governor):
        assert c.get(f"{REQUESTS}/{made['id']}", headers=who).json() == made
    assert c.get(REQUESTS, headers=demo.sme).status_code == 403

    initiated = c.post(
        f"{REQUESTS}/{made['id']}/initiate",
        json={
            "passed_to_name": "Dr. Rao",
            "passed_to_role": "NAAC coordinator",
            "expected_version": 1,
        },
        headers=demo.admin,
    )
    assert initiated.status_code == 200, initiated.text
    out = initiated.json()
    assert (out["state"], out["passed_to_name"], out["passed_to_role"], out["version"]) == (
        "initiated",
        "Dr. Rao",
        "NAAC coordinator",
        2,
    )
    assert out["closed_by"]["name"] and out["closed_at"]
    # Answered: a withdrawal is 409 (stale version or not, it cannot move).
    for version in (1, 2):
        refused = c.post(
            f"{REQUESTS}/{made['id']}/withdraw",
            json={"expected_version": version},
            headers=demo.governor,
        )
        assert refused.status_code == 409, refused.text

    second = demo.ask(purpose="university", needed_by=None, note="")
    stale = c.post(
        f"{REQUESTS}/{second['id']}/decline",
        json={"note": "No", "expected_version": 3},
        headers=demo.admin,
    )
    assert stale.status_code == 409
    declined = c.post(
        f"{REQUESTS}/{second['id']}/decline",
        json={"note": FREE_TEXTS["decline"], "expected_version": 1},
        headers=demo.admin,
    ).json()
    assert declined["state"] == "declined" and declined["decline_note"] == FREE_TEXTS["decline"]

    third = demo.ask()
    gone = c.post(
        f"{REQUESTS}/{third['id']}/withdraw", json={"expected_version": 1}, headers=demo.governor
    ).json()
    assert gone["state"] == "withdrawn"
    late = c.post(
        f"{REQUESTS}/{third['id']}/initiate",
        json={"passed_to_name": "Too late", "expected_version": 2},
        headers=demo.admin,
    )
    assert late.status_code == 409

    fourth = demo.ask()
    listed = [r["id"] for r in c.get(REQUESTS, headers=demo.admin).json()]
    assert listed[0] == fourth["id"] and set(listed) == {
        made["id"],
        second["id"],
        third["id"],
        fourth["id"],
    }
    only = c.get(REQUESTS, params={"state": "declined"}, headers=demo.governor).json()
    assert [r["id"] for r in only] == [second["id"]]


def test_the_wrong_persona_is_refused(demo: Demo) -> None:
    c = demo.client
    assert c.post(REQUESTS, json=BODY, headers=demo.admin).status_code == 403
    assert c.post(REQUESTS, json=BODY, headers=demo.sme).status_code == 403
    made = demo.ask()
    initiate = {"passed_to_name": "X", "expected_version": 1}
    assert (
        c.post(f"{REQUESTS}/{made['id']}/initiate", json=initiate, headers=demo.governor)
    ).status_code == 403
    assert (
        c.post(
            f"{REQUESTS}/{made['id']}/withdraw", json={"expected_version": 1}, headers=demo.admin
        )
    ).status_code == 403


def test_field_limits_are_422(demo: Demo) -> None:
    c = demo.client
    for over in (
        {"title": ""},
        {"title": "x" * 121},
        {"scope": "x" * 501},
        {"note": "x" * 501},
        {"purpose": "magazine"},
        {"period_from": "2027-01-01", "period_to": "2026-01-01"},
        {"title": "   "},
    ):
        response = c.post(REQUESTS, json=BODY | over, headers=demo.governor)
        assert response.status_code == 422, (over, response.text)
    made = demo.ask()
    for body in (
        {"passed_to_name": "", "expected_version": 1},
        {"passed_to_name": "x" * 121, "expected_version": 1},
        {"passed_to_name": "X"},
    ):
        response = c.post(f"{REQUESTS}/{made['id']}/initiate", json=body, headers=demo.admin)
        assert response.status_code == 422, body


def test_another_colleges_request_is_404(demo: Demo) -> None:
    c = demo.client
    made = demo.ask()
    assert c.get(f"{REQUESTS}/{made['id']}", headers=demo.eng_governor).status_code == 404
    assert c.get(REQUESTS, headers=demo.eng_admin).json() == []
    for path, body, who in (
        ("withdraw", {"expected_version": 1}, demo.eng_governor),
        ("initiate", {"passed_to_name": "X", "expected_version": 1}, demo.eng_admin),
        ("decline", {"note": "X", "expected_version": 1}, demo.eng_admin),
    ):
        response = c.post(f"{REQUESTS}/{made['id']}/{path}", json=body, headers=who)
        assert response.status_code == 404, (path, response.text)
    assert c.get(f"{REQUESTS}/{made['id']}", headers=demo.governor).json()["state"] == ("requested")


def test_the_bells_and_the_emails(demo: Demo) -> None:
    c = demo.client
    mail = demo.backends.mem.mailer
    before = len(mail.sent)
    made = demo.ask()
    (asked,) = [n for n in demo.notices(demo.admin) if n["kind"] == "report_requested"]
    assert asked["report_request_id"] == made["id"] and asked["unit_id"] is None
    assert asked["purpose"] == "nirf" and asked["unit_code"] == ""
    assert not [n for n in demo.notices(demo.governor) if n["kind"].startswith("report")]
    assert not [n for n in demo.notices(demo.sme) if n["kind"].startswith("report")]
    c.post(
        f"{REQUESTS}/{made['id']}/decline",
        json={"note": FREE_TEXTS["decline"], "expected_version": 1},
        headers=demo.admin,
    )
    (told,) = [n for n in demo.notices(demo.governor) if n["kind"] == "report_declined"]
    assert told["report_request_id"] == made["id"]
    sent = mail.sent[before:]
    assert [m.to for m in sent] == ["admin@demo-com.example.test", GOVERNOR]
    for message in sent:
        body = message.subject + message.text
        assert FREE_TEXTS["title"] in body
        for key in ("scope", "note", "decline"):
            assert FREE_TEXTS[key] not in body, key
    # A refused answer sends nothing.
    c.post(
        f"{REQUESTS}/{made['id']}/initiate",
        json={"passed_to_name": "X", "expected_version": 2},
        headers=demo.admin,
    )
    assert len(mail.sent) == before + 2
