"""P21 item 1: every published endpoint, called by college B with college A's ids, on the
in-memory adapters (the same sweep on PostgreSQL + MinIO: ``test_api_tenancy_sweep_postgres``).
See ``tarn_api.tenancy_sweep`` for the classification of each operation."""

from collections.abc import Iterator
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from tarn_adapters.config import Settings
from tarn_adapters.stages import LocalStageRunner
from tarn_adapters.testing import scripted_stages
from tarn_api.app import create_app
from tarn_api.tenancy_sweep import (
    A_GOVERNOR,
    A_INSTITUTION,
    B_INSTITUTION,
    CASES,
    World,
    add_report_request,
    build_world,
    call,
    invite_with_another_colleges_subject,
    login,
    smes_of_another_colleges_subject,
    unclassified,
    upload_for_another_college,
    url,
)
from tarn_api.testing import MemoryBackends
from tarn_core.ids import BookletId, CollegeId
from tarn_core.seed import DEV_PASSWORD
from tarn_core.testing.auth_world import AuthWorld
from tarn_core.testing.seed_world import seed_in_memory

EXPECTED = {"college": {404}}
B_GOVERNOR = "governor@demo-eng.example.test"


@pytest.fixture(scope="module")
def sweep() -> Iterator[tuple[World, MemoryBackends]]:
    backends = MemoryBackends()
    mem = backends.mem
    seed_in_memory(mem)
    app = create_app(
        Settings(_env_file=None, device="cpu", rate_limits_enabled=False), backends=backends
    )

    def process() -> None:
        assert (
            LocalStageRunner(scripted_stages(mem.blobs), mem).run(
                CollegeId(UUID(int=0)), BookletId(UUID(int=0))
            )
            == []
        )

    tenant = mem.identity.find_tenant(B_INSTITUTION)
    assert tenant is not None
    AuthWorld(mem).accounts.invite_governor(
        tenant.college_id, display_name="Sweep Governor", email=B_GOVERNOR, operator="sweep"
    )
    AuthWorld(mem).auth.accept_invite(
        tenant.college_id, mem.mailer.last_token(B_GOVERNOR), DEV_PASSWORD
    )
    a_tenant = mem.identity.find_tenant(A_INSTITUTION)
    assert a_tenant is not None
    AuthWorld(mem).accounts.invite_governor(
        a_tenant.college_id, display_name="A Governor", email=A_GOVERNOR, operator="sweep"
    )
    AuthWorld(mem).auth.accept_invite(
        a_tenant.college_id, mem.mailer.last_token(A_GOVERNOR), DEV_PASSWORD
    )
    with TestClient(app) as client:
        world = build_world(client, process)
        world.b_governor = login(client, B_INSTITUTION, B_GOVERNOR)
        add_report_request(world, login(client, A_INSTITUTION, A_GOVERNOR))
        yield world, backends


def test_every_published_operation_is_classified(sweep: tuple[World, MemoryBackends]) -> None:
    world, _ = sweep
    openapi = world.client.get("/openapi.json").json()
    assert unclassified(openapi) == []
    kinds = [case.kind for case in CASES.values()]
    assert kinds.count("college") >= 45


@pytest.mark.parametrize(
    ("method", "path"),
    [op for op, case in CASES.items() if case.kind != "own"],
    ids=lambda v: str(v),
)
def test_college_b_cannot_reach_college_a(
    sweep: tuple[World, MemoryBackends], method: str, path: str
) -> None:
    world, backends = sweep
    case = CASES[(method, path)]
    a_college = UUID(world.ids["a_college"])
    events = [e for e in backends.mem.audit.events if e.college_id == a_college]
    review = world.client.get(f"/api/v1/booklets/{world.ids['booklet_id']}/review", headers=world.a)
    response = call(world, method, path, case)
    assert response.status_code in EXPECTED[case.kind], (method, path, response.text)
    if case.kind == "college":
        assert response.json() == {"detail": "Not found."}  # indistinguishable from missing
    after = [e for e in backends.mem.audit.events if e.college_id == a_college]
    assert after == events, "college A's audit log changed"
    assert (
        world.client.get(
            f"/api/v1/booklets/{world.ids['booklet_id']}/review", headers=world.a
        ).json()
        == review.json()
    )


def test_b_cannot_register_a_booklet_for_a_student_of_a(
    sweep: tuple[World, MemoryBackends],
) -> None:
    world, _ = sweep
    assert upload_for_another_college(world).status_code == 404


def test_b_is_offered_nobody_for_a_subject_of_a(sweep: tuple[World, MemoryBackends]) -> None:
    world, _ = sweep
    response = smes_of_another_colleges_subject(world)
    assert response.status_code == 200 and response.json() == []
    c, b_admin = world.client, world.b_admin
    assert world.ids["unit_id"] not in c.get("/api/v1/units", headers=b_admin).text
    papers = c.get("/api/v1/units/papers", headers=b_admin).text
    assert world.ids["blueprint_id"] not in papers


def test_b_cannot_grant_a_subject_of_a(sweep: tuple[World, MemoryBackends]) -> None:
    world, _ = sweep
    response = invite_with_another_colleges_subject(world)
    assert response.status_code == 422 and "no such subject" in response.json()["detail"]
    accounts = world.client.get("/api/v1/accounts", headers=world.b_admin).json()
    assert "sweep.sme@demo-eng.example.test" not in {x["user"]["email"] for x in accounts}


def test_lists_show_only_the_callers_college(sweep: tuple[World, MemoryBackends]) -> None:
    world, _ = sweep
    c, b = world.client, world.b
    a_booklet = world.ids["booklet_id"]
    assert a_booklet not in c.get("/api/v1/booklets", headers=b).text
    a_student = world.ids["student_id"]
    a_students = c.get("/api/v1/students", params={"limit": 50}, headers=world.a_admin).json()
    names = {s["name"] for s in a_students}
    b_admin = world.b_admin
    b_students = c.get("/api/v1/students", params={"limit": 50}, headers=b_admin).json()
    assert a_student not in {s["id"] for s in b_students}
    for name in names:
        found = c.get("/api/v1/students", params={"q": name}, headers=b_admin).json()
        assert all(s["id"] != a_student for s in found)
    accounts = c.get("/api/v1/accounts", headers=world.b_admin).json()
    assert world.ids["user_id"] not in {x["user"]["id"] for x in accounts}


def test_content_lists_show_only_the_callers_college(sweep: tuple[World, MemoryBackends]) -> None:
    """Content is private to the college (D165): B's lists never name A's content."""
    world, _ = sweep
    c, a, b = world.client, world.a, world.b
    a_questions = c.get("/api/v1/questions", params={"limit": 100}, headers=a).json()["items"]
    b_questions = c.get("/api/v1/questions", params={"limit": 100}, headers=b).json()["items"]
    assert a_questions and b_questions
    assert not {q["id"] for q in a_questions} & {q["id"] for q in b_questions}
    for q in a_questions[:5]:
        found = c.get("/api/v1/questions", params={"code": q["code"]}, headers=b).json()
        assert all(x["id"] != q["id"] for x in found["items"])
    a_papers = {x["id"] for x in c.get("/api/v1/blueprints", headers=a).json()}
    b_papers = {x["id"] for x in c.get("/api/v1/blueprints", headers=b).json()}
    assert world.ids["blueprint_id"] in a_papers and not a_papers & b_papers
    a_subjects = {x["id"] for x in c.get("/api/v1/subjects", headers=a).json()}
    b_subjects = {x["id"] for x in c.get("/api/v1/subjects", headers=b).json()}
    assert a_subjects and b_subjects and not a_subjects & b_subjects
    a_topics = set(c.get("/api/v1/question-topics", headers=a).json())
    b_topics = set(c.get("/api/v1/question-topics", headers=b).json())
    assert a_topics != b_topics


def test_b_cannot_link_a_question_in_its_own_paper(sweep: tuple[World, MemoryBackends]) -> None:
    """A paper of B that names A's question id is refused like an unknown question."""
    world, _ = sweep
    c, b = world.client, world.b
    document = dict(world.blueprint_document)
    b_subject = c.get("/api/v1/subjects", headers=b).json()[0]["id"]
    document["subject_id"] = b_subject
    response = c.post("/api/v1/blueprints", json=document, headers=b)
    assert response.status_code == 422, response.text
    assert "not in your college" in response.json()["detail"]


# --- subjects inside one college (P24, D178) ----------------------------------------------------


@pytest.fixture(scope="module")
def physics(sweep: tuple[World, MemoryBackends]) -> dict[str, str]:
    """An SME of college A granted only a new Physics subject: A's commerce content and
    booklets are as missing to them as to college B."""
    world, backends = sweep
    c, admin = world.client, world.a_admin
    subject = c.post("/api/v1/subjects", json={"code": "PHY", "name": "Physics"}, headers=admin)
    assert subject.status_code == 201, subject.text
    email = "physics.sme@demo-com.example.test"
    invited = c.post(
        "/api/v1/accounts",
        json={"display_name": "Physics SME", "email": email, "subject_ids": [subject.json()["id"]]},
        headers=admin,
    )
    assert invited.status_code == 201 and invited.json()["subject_ids"] == [subject.json()["id"]]
    token = backends.mem.mailer.last_token(email)
    accepted = c.post(
        "/api/v1/auth/invitations/accept", json={"token": token, "password": DEV_PASSWORD}
    )
    assert accepted.status_code == 204, accepted.text
    return login(c, "DEMO_COM", email)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        op
        for op, case in CASES.items()
        if case.kind == "college" and not (case.as_admin or case.as_governor)
    ],
    ids=lambda v: str(v),
)
def test_a_physics_sme_finds_nothing_of_the_other_subjects(
    sweep: tuple[World, MemoryBackends], physics: dict[str, str], method: str, path: str
) -> None:
    world, _ = sweep
    case = CASES[(method, path)]
    extra = case.request(world) if case.request else {}
    headers = physics | extra.pop("headers", {})
    response = world.client.request(method, url(world, path), headers=headers, **extra)
    assert response.status_code == 404, (method, path, response.text)
    assert response.json() == {"detail": "Not found."}


def test_a_physics_sme_lists_nothing_of_the_other_subjects(
    sweep: tuple[World, MemoryBackends], physics: dict[str, str]
) -> None:
    world, _ = sweep
    c = world.client
    assert c.get("/api/v1/questions", headers=physics).json()["total"] == 0
    assert c.get("/api/v1/blueprints", headers=physics).json() == []
    assert c.get("/api/v1/booklets", headers=physics).json()["total"] == 0
    assert c.get("/api/v1/question-topics", headers=physics).json() == []
    assert [s["code"] for s in c.get("/api/v1/subjects", headers=physics).json()] == ["PHY"]


def test_stage_g_lists_show_only_the_callers_college(sweep: tuple[World, MemoryBackends]) -> None:
    """P38 item 1: B's SME portal lists (schemas, papers and their descriptors, notices, the
    global search, figures and reports) never name A's content, units, students or notices,
    even when B searches for A's own words."""
    world, _ = sweep
    c, a, b = world.client, world.a, world.b
    a_ids: set[str] = set()
    words: set[str] = set()
    papers = c.get("/api/v1/papers", params={"limit": 50}, headers=a).json()
    for p in papers["items"]:
        a_ids.add(p["id"])
        words.add(p["title"][:40])
    a_ids |= {s["id"] for s in c.get("/api/v1/schemas", headers=a).json()["items"]}
    notices = c.get("/api/v1/notifications", headers=a).json()["items"]
    assert notices
    a_ids |= {n["id"] for n in notices} | {n["unit_id"] for n in notices}
    words |= {n["unit_code"] for n in notices}
    units = c.get("/api/v1/units", headers=a).json()
    a_ids |= {u["id"] for u in units}
    unit = next(u for u in units if u["id"] == notices[0]["unit_id"])
    for row in c.get(f"/api/v1/units/{unit['id']}", headers=a).json()["booklets"]:
        a_ids.add(row["id"])
        words |= {row["student"]["name"], row["student"]["usn"]}
    question = c.get("/api/v1/questions", params={"limit": 1}, headers=a).json()["items"][0]
    a_ids.add(question["id"])
    words.add(question["code"])
    # A's own search finds A's things (so B's empty answers below mean something).
    found = c.get("/api/v1/search", params={"q": unit["code"]}, headers=a).json()
    assert unit["id"] in str(found)

    seen = [
        c.get("/api/v1/papers", params={"limit": 50}, headers=b).text,
        c.get("/api/v1/schemas", headers=b).text,
        c.get("/api/v1/notifications", headers=b).text,
        c.get("/api/v1/me/assignments/summary", headers=b).text,
        c.get("/api/v1/me/reports", headers=b).text,
    ]
    seen += [
        c.get("/api/v1/search", params={"q": word}, headers=b).text
        for word in sorted(words)
        if len(word.strip()) >= 2
    ]
    for body in seen:
        leaked = [x for x in a_ids if x in body]
        assert leaked == [], (body[:200], leaked)


def test_stage_h_reads_show_only_the_callers_college(sweep: tuple[World, MemoryBackends]) -> None:
    """P44 item 1: B's Governor reads every Stage H view that takes no id of A's (dashboard,
    analytics, pass percentage, workload, audit log, report requests, the bell) and finds
    none of A's units, subjects, accounts, notices or report request."""
    world, _ = sweep
    c, a_admin = world.client, world.a_admin
    assert world.b_governor is not None
    a_governor = login(c, A_INSTITUTION, A_GOVERNOR)
    a_ids: set[str] = {world.ids["report_request_id"], world.ids["a_college"]}
    a_ids |= {u["id"] for u in c.get("/api/v1/units", headers=a_admin).json()}
    a_ids |= {u["code"] for u in c.get("/api/v1/units", headers=a_admin).json()}
    a_ids |= {s["id"] for s in c.get("/api/v1/subjects", headers=a_admin).json()}
    a_ids |= {x["user"]["id"] for x in c.get("/api/v1/accounts", headers=a_admin).json()}
    a_ids |= {x["user"]["email"] for x in c.get("/api/v1/accounts", headers=a_admin).json()}
    requests = c.get("/api/v1/report-requests", headers=a_governor).json()
    assert [r["id"] for r in requests] == [world.ids["report_request_id"]]
    a_ids.add(requests[0]["title"])
    a_events = c.get("/api/v1/audit-events", headers=a_governor).json()["events"]
    assert a_events  # A's own log is not empty, so B's below means something
    a_ids |= {e["id"] for e in a_events}
    a_ids |= {n["id"] for n in c.get("/api/v1/notifications", headers=a_admin).json()["items"]}

    b = world.b_governor
    seen = [
        c.get(path, params=params, headers=b)
        for path, params in (
            ("/api/v1/governor/summary", {}),
            ("/api/v1/governor/workload", {}),
            ("/api/v1/analytics/options", {}),
            ("/api/v1/analytics/groups", {"by": "subject"}),
            ("/api/v1/analytics/groups", {"by": "paper"}),
            ("/api/v1/analytics/groups", {"by": "year"}),
            ("/api/v1/analytics/agreement", {}),
            ("/api/v1/analytics/trend", {"subject_id": world.ids["subject_id"]}),
            ("/api/v1/college/pass-percent", {}),
            ("/api/v1/audit-events", {}),
            (
                "/api/v1/audit-events",
                {
                    "unit_code": c.get(
                        f"/api/v1/units/{world.ids['unit_id']}", headers=a_admin
                    ).json()["code"]
                },
            ),
            ("/api/v1/audit-events/options", {}),
            ("/api/v1/report-requests", {}),
            ("/api/v1/notifications", {}),
        )
    ]
    for response in seen:
        assert response.status_code == 200, (response.request.url, response.text)
        body = response.json()
        if isinstance(body, dict):
            body.pop("filter", None)  # the caller's own query, echoed back
        leaked = [x for x in a_ids if x in str(body)]
        assert leaked == [], (str(response.request.url), leaked)
        if "/analytics/" in str(response.request.url) and isinstance(body, dict):
            assert not body.get("groups") and not body.get("subjects"), body
