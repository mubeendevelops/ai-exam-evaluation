"""Tests only. The cross-college sweep of P21 item 1: every endpoint the API publishes, called
by college B with college A's ids.

College data (booklets, pages, text, segments, answers, drawings, sheets, accounts, students)
and, since P23 (D165), the college's content (subjects, questions, keys, rubrics, glossaries,
key files, reference diagrams, papers) must look missing (404) to another college. ``CASES``
names what each published operation is; ``unclassified`` lists any operation the table does
not know, so a new route cannot slip past the sweep."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal
from uuid import uuid4

from tarn_core.seed import DEV_PASSWORD
from tarn_core.testing import fake_pdf

if TYPE_CHECKING:
    from fastapi.testclient import TestClient

BASE = "/api/v1"
A_INSTITUTION, B_INSTITUTION = "DEMO_COM", "DEMO_ENG"
A_TEACHER = "suresh.naik@demo-com.example.test"
A_SECOND = "anita.desai@demo-com.example.test"
B_TEACHER = "ravi.menon@demo-eng.example.test"
B_ADMIN = "admin@demo-eng.example.test"
A_ADMIN = "admin@demo-com.example.test"
A_GOVERNOR = "governor@demo-com.example.test"
REPORT_REQUEST = {
    "title": "Sweep report",
    "purpose": "naac",
    "scope": "Every subject",
    "period_from": "2026-07-01",
    "period_to": "2026-12-31",
}
PNG_1PX = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)

Kind = Literal["college", "own"]
"""college: another college's row or content, 404 · own: acts on the caller's own college or
account only (no foreign id to try)."""


@dataclass(frozen=True, slots=True)
class Case:
    kind: Kind
    request: Callable[["World"], dict[str, Any]] | None = None
    """``client.request`` keyword arguments besides method and URL (body, params)."""
    as_admin: bool = False
    as_governor: bool = False
    """Called by college B's Governor (``World.b_governor``; P28's freeze routes)."""


@dataclass
class World:
    client: "TestClient"
    a: dict[str, str]
    """College A's SME (questions, papers, review)."""
    b: dict[str, str]
    """College B's SME."""
    b_admin: dict[str, str]
    a_admin: dict[str, str]
    ids: dict[str, str]
    """Path parameters (A's ids) and other values the requests need."""
    review: dict[str, Any]
    blueprint_document: dict[str, Any]
    b_governor: dict[str, str] | None = None
    """College B's Governor, when the fixture made one (the in-memory sweep)."""


def login(client: "TestClient", institution: str, email: str) -> dict[str, str]:
    response = client.post(
        f"{BASE}/auth/login",
        json={"institution_id": institution, "email": email, "password": DEV_PASSWORD},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def build_world(client: "TestClient", process: Callable[[], None]) -> World:
    """College A (demo commerce) with a booklet scored, approved and sheeted, a question with a
    key file and a reference diagram, its own blueprint; college B (demo engineering)."""
    c = client
    a = login(c, A_INSTITUTION, A_TEACHER)
    b = login(c, B_INSTITUTION, B_TEACHER)
    b_admin = login(c, B_INSTITUTION, B_ADMIN)
    a_admin = login(c, A_INSTITUTION, A_ADMIN)
    blueprint = next(
        x for x in c.get(f"{BASE}/blueprints", headers=a).json() if x["title"].startswith("QP-CI")
    )
    # The seed's QP-CI unit belongs to A's SME (P26).
    unit = next(
        u
        for u in c.get(f"{BASE}/units", headers=a_admin).json()
        if u["paper"]["id"] == blueprint["id"]
    )
    # A student without a booklet in the unit yet (a journey may have run first).
    taken = {
        b["student"]["id"]
        for b in c.get(f"{BASE}/units/{unit['id']}", headers=a_admin).json()["booklets"]
    }
    roster = c.get(f"{BASE}/students", params={"limit": 50}, headers=a_admin).json()
    student = next(s for s in roster if s["id"] not in taken)
    upload = c.post(
        f"{BASE}/units/{unit['id']}/booklets",
        headers=a_admin,
        files=[("files", (f"{student['usn']}.pdf", fake_pdf(1, "sweep"), "application/pdf"))],
    )
    assert upload.status_code == 200, upload.text
    booklet = upload.json()["files"][0]["booklet_id"]
    assert booklet, upload.text
    process()
    review = c.post(f"{BASE}/booklets/{booklet}/lock", headers=a).json()
    answers = [x for x in review["answers"] if x["attempted"] and x["suggestion"]]
    for x in answers:
        r = c.post(
            f"{BASE}/booklets/{booklet}/answers/{x['id']}/approve",
            json={"expected_version": x["version"]},
            headers=a,
        )
        assert r.status_code == 200, r.text
    review = c.get(f"{BASE}/booklets/{booklet}/review", headers=a).json()
    assert c.post(
        f"{BASE}/booklets/{booklet}/approve",
        json={"expected_version": review["version"]},
        headers=a,
    ).is_success
    # Locked again by A, so a write by B would otherwise meet 423 rather than 404.
    review = c.post(f"{BASE}/booklets/{booklet}/lock", headers=a).json()
    segments = c.get(f"{BASE}/booklets/{booklet}/segments", headers=a).json()["segments"]
    text = c.get(f"{BASE}/booklets/{booklet}/pages/1/text", headers=a).json()
    region = text["regions"][0]["id"]

    me = c.get(f"{BASE}/auth/me", headers=a).json()
    a_college = me["user"]["college_id"]
    question = c.get(f"{BASE}/questions", params={"limit": 5}, headers=a).json()["items"][0]
    qid = question["id"]
    key = c.post(
        f"{BASE}/questions/{qid}/key-files",
        params={"filename": "key.pdf", "confirm_no_student_data": True},
        content=b"%PDF-1.4 synthetic key",
        headers=a | {"Content-Type": "application/pdf"},
    )
    assert key.status_code == 201, key.text
    diagram = c.post(
        f"{BASE}/questions/{qid}/diagrams",
        params={"filename": "ref.png", "confirm_no_student_data": True},
        content=PNG_1PX,
        headers=a | {"Content-Type": "image/png"},
    )
    assert diagram.status_code == 201, diagram.text
    detail = c.get(f"{BASE}/questions/{qid}", headers=a).json()
    second = next(
        x["user"]["id"]
        for x in c.get(f"{BASE}/accounts", headers=a_admin).json()
        if x["user"]["email"] == A_SECOND
    )
    own_blueprint = c.get(f"{BASE}/blueprints/{blueprint['id']}", headers=a).json()
    # A's SME asks the admin to move the unit (P27): a pending request in the inbox.
    asked = c.post(
        f"{BASE}/units/{unit['id']}/delegation-requests",
        json={"reason": "Sweep: too many units"},
        headers=a,
    )
    assert asked.status_code == 201, asked.text
    # The seed's units were assigned to A's SME through the service: each left a notice (P37).
    notices = c.get(f"{BASE}/notifications", headers=a).json()["items"]
    assert notices, "A's SME has no notification"
    return World(
        client=c,
        a=a,
        b=b,
        b_admin=b_admin,
        a_admin=a_admin,
        review=review,
        blueprint_document=own_blueprint["document"],
        ids={
            "booklet_id": booklet,
            "number": "1",
            "version": "1",
            "answer_id": answers[0]["id"],
            "region_id": region,
            "diagram_id": str(uuid4()),  # the booklet check comes first; no drawing needed
            "user_id": second,
            "owner_id": me["user"]["id"],  # A's SME, the unit's owner
            "request_id": asked.json()["id"],
            "blueprint_id": blueprint["id"],
            "question_id": qid,
            "file_id": key.json()["id"],
            "ref_diagram_id": diagram.json()["id"],
            "ref_answer_id": detail["reference_answers"][0]["id"],
            "student_id": student["id"],
            "student_usn": student["usn"],
            "unit_id": unit["id"],
            "subject_id": blueprint["subject_id"],
            "segment_a": segments[0]["id"],
            "segment_b": segments[-1]["id"],
            "a_college": a_college,
            "notification_id": notices[0]["id"],
        },
    )


def add_report_request(world: World, governor: dict[str, str]) -> None:
    """College A's Governor asks for a report (P43): the request the sweeps try."""
    made = world.client.post(f"{BASE}/report-requests", json=REPORT_REQUEST, headers=governor)
    assert made.status_code == 201, made.text
    world.ids["report_request_id"] = made.json()["id"]


def _v(w: World) -> int:
    return int(w.review["version"])


def _answer_v(w: World) -> int:
    return int(next(x["version"] for x in w.review["answers"] if x["id"] == w.ids["answer_id"]))


def _json(body: Callable[[World], Any]) -> Callable[[World], dict[str, Any]]:
    return lambda w: {"json": body(w)}


CASES: Mapping[tuple[str, str], Case] = {
    # --- public or the caller's own account ----------------------------------------------
    ("GET", "/api/v1/health"): Case("own"),
    ("POST", "/api/v1/auth/login"): Case("own"),
    ("POST", "/api/v1/auth/refresh"): Case("own"),
    ("POST", "/api/v1/auth/logout"): Case("own"),
    ("GET", "/api/v1/auth/me"): Case("own"),
    ("POST", "/api/v1/auth/password/forgot"): Case("own"),
    ("POST", "/api/v1/auth/password/reset"): Case("own"),
    ("POST", "/api/v1/auth/password/recover"): Case("own"),
    ("POST", "/api/v1/auth/password/change"): Case("own"),
    ("POST", "/api/v1/auth/recovery-codes"): Case("own"),
    ("POST", "/api/v1/auth/invitations/accept"): Case("own"),
    ("GET", "/api/v1/auth/password-bloom"): Case("own"),
    ("GET", "/api/v1/registrations/availability"): Case("own"),
    ("POST", "/api/v1/registrations"): Case("own"),
    ("POST", "/api/v1/registrations/verify-email"): Case("own"),
    ("GET", "/api/v1/accounts"): Case("own"),
    ("POST", "/api/v1/accounts"): Case("own"),  # see ``invite_with_another_colleges_subject``
    ("POST", "/api/v1/roster/import"): Case("own"),
    ("GET", "/api/v1/students"): Case("own"),
    ("POST", "/api/v1/students"): Case("own"),
    ("GET", "/api/v1/subjects"): Case("own"),
    ("POST", "/api/v1/subjects"): Case("own"),
    ("POST", "/api/v1/blueprints/validate"): Case("own"),
    ("GET", "/api/v1/blueprints"): Case("own"),
    ("POST", "/api/v1/blueprints"): Case("own"),
    ("GET", "/api/v1/schemas"): Case("own"),
    ("GET", "/api/v1/papers"): Case("own"),
    # Naming another college's subject or schema: ``test_api_papers``.
    ("POST", "/api/v1/papers"): Case("own"),
    ("GET", "/api/v1/questions"): Case("own"),
    ("POST", "/api/v1/questions"): Case("own"),
    ("GET", "/api/v1/question-topics"): Case("own"),
    ("GET", "/api/v1/booklets"): Case("own"),
    ("GET", "/api/v1/units"): Case("own"),
    # The admin's figures count only the caller's college (P29; ``test_api_overview``).
    ("GET", "/api/v1/overview"): Case("own"),
    ("GET", "/api/v1/overview/progress"): Case("own"),
    ("GET", "/api/v1/overview/system"): Case("own"),
    # The Governor's figures count only the caller's college (P39; ``test_api_governor``).
    ("GET", "/api/v1/governor/summary"): Case("own"),
    # Likewise the analytics, the pass percentage and the SME workload (P41; ``test_api_analytics``
    # and the analytics contract on PostgreSQL); a paper is "college": another college's is 404.
    ("GET", "/api/v1/analytics/options"): Case("own"),
    ("GET", "/api/v1/analytics/groups"): Case("own"),
    ("GET", "/api/v1/analytics/trend"): Case("own"),
    ("GET", "/api/v1/analytics/agreement"): Case("own"),
    ("GET", "/api/v1/college/pass-percent"): Case("own"),
    ("PUT", "/api/v1/college/pass-percent"): Case("own"),
    ("GET", "/api/v1/governor/workload"): Case("own"),
    # The audit log browser lists the caller's college only (P42; ``test_api_audit``, and the
    # contract on PostgreSQL as ``tarn_app``).
    ("GET", "/api/v1/audit-events"): Case("own"),
    ("GET", "/api/v1/audit-events/options"): Case("own"),
    # The SME's own figures: their own units in their own college (P31; ``test_api_assignments``).
    ("GET", "/api/v1/me/assignments/summary"): Case("own"),
    # Likewise My Reports (P36; ``test_api_reports``).
    ("GET", "/api/v1/me/reports"): Case("own"),
    # The SME's own notices and search (P37): their own college and account only; another
    # college's notice is 404 like a missing one, and the search never reaches it
    # (``test_api_search``, the search contract).
    # Report requests (P43): the list and a new request are the caller's own college; a
    # request of another college is 404 to its Governor and its admin alike.
    ("GET", "/api/v1/report-requests"): Case("own"),
    ("POST", "/api/v1/report-requests"): Case("own"),
    ("GET", "/api/v1/report-requests/{report_request_id}"): Case("college", as_governor=True),
    ("POST", "/api/v1/report-requests/{report_request_id}/withdraw"): Case(
        "college", _json(lambda w: {"expected_version": 1}), as_governor=True
    ),
    ("POST", "/api/v1/report-requests/{report_request_id}/initiate"): Case(
        "college",
        _json(lambda w: {"passed_to_name": "Sweep", "expected_version": 1}),
        as_admin=True,
    ),
    ("POST", "/api/v1/report-requests/{report_request_id}/decline"): Case(
        "college", _json(lambda w: {"note": "Sweep", "expected_version": 1}), as_admin=True
    ),
    ("GET", "/api/v1/notifications"): Case("own"),
    ("GET", "/api/v1/notifications/unread-count"): Case("own"),
    ("POST", "/api/v1/notifications/read-all"): Case("own"),
    ("POST", "/api/v1/notifications/{notification_id}/read"): Case("college"),
    ("GET", "/api/v1/search"): Case("own", lambda w: {"params": {"q": "QP"}}),
    ("GET", "/api/v1/units/papers"): Case("own"),
    # A's subject: B is offered nobody (an empty list), see ``smes_of_another_colleges_subject``
    ("GET", "/api/v1/units/smes"): Case(
        "own", lambda w: {"params": {"subject_id": w.ids["subject_id"]}}
    ),
    # --- another college's units (P26) --------------------------------------------------------
    ("POST", "/api/v1/units"): Case(
        "college",
        _json(
            lambda w: {
                "paper_id": w.ids["blueprint_id"],
                "year": "Sweep",
                "owner_id": w.ids["user_id"],
                "due_date": "2030-01-01",
            }
        ),
        as_admin=True,
    ),
    ("GET", "/api/v1/units/{unit_id}"): Case("college", as_admin=True),
    # --- another college's transfers and delegation requests (P27) --------------------------
    ("POST", "/api/v1/units/{unit_id}/transfer"): Case(
        "college", _json(lambda w: {"owner_id": w.ids["owner_id"], "reason": "x"}), as_admin=True
    ),
    ("GET", "/api/v1/units/{unit_id}/transfers"): Case("college", as_admin=True),
    ("POST", "/api/v1/units/{unit_id}/delegation-requests"): Case(
        "college", _json(lambda w: {"reason": "Mine now?"})
    ),
    # The suggestion list of another college's unit (P32).
    ("GET", "/api/v1/units/{unit_id}/delegates"): Case("college"),
    ("GET", "/api/v1/delegation-requests"): Case("own"),
    ("POST", "/api/v1/delegation-requests/{request_id}/decline"): Case(
        "college", _json(lambda w: {"note": "No"}), as_admin=True
    ),
    ("POST", "/api/v1/delegation-requests/{request_id}/withdraw"): Case("college"),
    ("DELETE", "/api/v1/accounts/{user_id}"): Case("college", as_admin=True),
    # Another college's SME: not found, and nothing of theirs changes (P36).
    ("PUT", "/api/v1/accounts/{user_id}"): Case(
        "college",
        _json(lambda w: {"display_name": "Sweep", "employee_id": None, "department": None}),
        as_admin=True,
    ),
    ("POST", "/api/v1/accounts/{user_id}/subjects/{subject_id}/revoke"): Case(
        "college", _json(lambda w: {"transfers": [], "reason": ""}), as_admin=True
    ),
    # --- another college's submit, return, freeze, deletion (P28) ----------------------------
    ("POST", "/api/v1/units/{unit_id}/submit"): Case("college", _json(lambda w: {"unmarked": []})),
    ("POST", "/api/v1/units/{unit_id}/return"): Case(
        "college", _json(lambda w: {"note": "Taken back"}), as_admin=True
    ),
    ("POST", "/api/v1/units/{unit_id}/freeze"): Case(
        "college", _json(lambda w: {}), as_governor=True
    ),
    ("GET", "/api/v1/units/{unit_id}/frozen-record"): Case("college", as_governor=True),
    # --- another college's marks and sheets for the Governor's review (P40, D251) -------------
    ("GET", "/api/v1/units/{unit_id}/marks"): Case("college", as_governor=True),
    ("GET", "/api/v1/analytics/papers/{blueprint_id}/questions"): Case("college", as_governor=True),
    ("GET", "/api/v1/units/{unit_id}/booklets/{booklet_id}/sheets/{version}/pdf"): Case(
        "college", as_governor=True
    ),
    ("GET", "/api/v1/questions/{question_id}/deletion"): Case("college"),
    ("GET", "/api/v1/questions/{question_id}/usage"): Case("college"),
    ("DELETE", "/api/v1/questions/{question_id}"): Case("college"),
    ("GET", "/api/v1/blueprints/{blueprint_id}/deletion"): Case("college"),
    ("DELETE", "/api/v1/blueprints/{blueprint_id}"): Case("college"),
    ("POST", "/api/v1/units/{unit_id}/booklets"): Case(
        "college",
        lambda w: {
            "files": [
                ("files", (f"{w.ids['student_usn']}.pdf", fake_pdf(1, "b"), "application/pdf"))
            ]
        },
        as_admin=True,
    ),
    ("POST", "/api/v1/booklets/{booklet_id}/replace"): Case(
        "college",
        lambda w: {"files": [("file", ("r.pdf", fake_pdf(1, "b-retake"), "application/pdf"))]},
        as_admin=True,
    ),
    # --- another college's accounts ----------------------------------------------------------
    ("POST", "/api/v1/accounts/{user_id}/disable"): Case("college", as_admin=True),
    ("POST", "/api/v1/accounts/{user_id}/enable"): Case("college", as_admin=True),
    ("POST", "/api/v1/accounts/{user_id}/force-reset"): Case("college", as_admin=True),
    ("POST", "/api/v1/accounts/{user_id}/unlock"): Case("college", as_admin=True),
    ("GET", "/api/v1/accounts/{user_id}/subjects"): Case("college", as_admin=True),
    ("POST", "/api/v1/accounts/{user_id}/subjects/{subject_id}"): Case("college", as_admin=True),
    ("DELETE", "/api/v1/accounts/{user_id}/subjects/{subject_id}"): Case("college", as_admin=True),
    # --- another college's subjects (the admin's list, D160) ----------------------------------
    ("PUT", "/api/v1/subjects/{subject_id}"): Case(
        "college", _json(lambda w: {"code": "TAKEN", "name": "Taken over"}), as_admin=True
    ),
    ("POST", "/api/v1/subjects/{subject_id}/retire"): Case("college", as_admin=True),
    # --- another college's student (P25) -------------------------------------------------------
    ("PUT", "/api/v1/students/{student_id}"): Case(
        "college",
        _json(lambda w: {"name": "Taken Over", "usn": "TAKEN001", "class_section": ""}),
        as_admin=True,
    ),
    # --- another college's content (D165) ---------------------------------------------------
    ("GET", "/api/v1/blueprints/{blueprint_id}"): Case("college"),
    ("GET", "/api/v1/blueprints/{blueprint_id}/versions"): Case("college"),
    ("PUT", "/api/v1/blueprints/{blueprint_id}"): Case(
        "college", _json(lambda w: w.blueprint_document)
    ),
    ("POST", "/api/v1/blueprints/{blueprint_id}/clone"): Case("college"),
    ("POST", "/api/v1/blueprints/{blueprint_id}/paper"): Case("college"),
    ("GET", "/api/v1/blueprints/{blueprint_id}/versions/{version}/paper.pdf"): Case("college"),
    ("GET", "/api/v1/questions/{question_id}"): Case("college"),
    ("GET", "/api/v1/questions/{question_id}/key-files/{file_id}/content"): Case("college"),
    ("GET", "/api/v1/questions/{question_id}/diagrams/{diagram_id}/content"): Case("college"),
    ("GET", "/api/v1/questions/{question_id}/diagrams/{diagram_id}/graph"): Case("college"),
    ("PUT", "/api/v1/questions/{question_id}"): Case(
        "college",
        _json(
            lambda w: {"code": "X-1", "text": "Taken over", "max_marks": 5, "difficulty": "easy"}
        ),
    ),
    ("PUT", "/api/v1/questions/{question_id}/rubric"): Case(
        "college", _json(lambda w: {"criteria": []})
    ),
    ("POST", "/api/v1/questions/{question_id}/reference-answers"): Case(
        "college", _json(lambda w: {"text": "Another college's key"})
    ),
    ("PUT", "/api/v1/questions/{question_id}/reference-answers/{answer_id}"): Case(
        "college", _json(lambda w: {"text": "Another college's key"})
    ),
    ("DELETE", "/api/v1/questions/{question_id}/reference-answers/{answer_id}"): Case("college"),
    ("PUT", "/api/v1/questions/{question_id}/glossary"): Case(
        "college", _json(lambda w: {"terms": []})
    ),
    ("POST", "/api/v1/questions/{question_id}/key-files"): Case(
        "college",
        lambda w: {
            "params": {"filename": "k.pdf", "confirm_no_student_data": True},
            "content": b"%PDF-1.4 other",
            "headers": {"Content-Type": "application/pdf"},
        },
    ),
    ("POST", "/api/v1/questions/{question_id}/diagrams"): Case(
        "college",
        lambda w: {
            "params": {"filename": "r.png", "confirm_no_student_data": True},
            "content": PNG_1PX,
            "headers": {"Content-Type": "image/png"},
        },
    ),
    ("POST", "/api/v1/questions/{question_id}/diagrams/{diagram_id}/graph/edits"): Case(
        "college", _json(lambda w: {"expected_version": 1, "edits": []})
    ),
    ("POST", "/api/v1/questions/{question_id}/diagrams/{diagram_id}/recognize"): Case("college"),
    # --- another college's booklet, by id in the path ---------------------------------------
    ("GET", "/api/v1/booklets/{booklet_id}"): Case("college"),
    ("DELETE", "/api/v1/booklets/{booklet_id}"): Case("college"),
    ("GET", "/api/v1/booklets/{booklet_id}/pages/{number}/image"): Case("college"),
    ("GET", "/api/v1/booklets/{booklet_id}/pages/{number}/text"): Case("college"),
    ("POST", "/api/v1/booklets/{booklet_id}/pages/{number}/use-anyway"): Case(
        "college", as_admin=True
    ),
    ("GET", "/api/v1/booklets/{booklet_id}/diagrams"): Case("college"),
    ("POST", "/api/v1/booklets/{booklet_id}/diagrams/{diagram_id}/edits"): Case(
        "college",
        _json(lambda w: {"expected_version": 1, "edits": [{"op": "remove_node", "id": "n1"}]}),
    ),
    ("GET", "/api/v1/booklets/{booklet_id}/answers/{answer_id}/diagram-comparisons"): Case(
        "college"
    ),
    ("GET", "/api/v1/booklets/{booklet_id}/result-sheets/{version}/pdf"): Case("college"),
    ("POST", "/api/v1/booklets/{booklet_id}/lock"): Case("college"),
    ("DELETE", "/api/v1/booklets/{booklet_id}/lock"): Case("college"),
    ("GET", "/api/v1/booklets/{booklet_id}/review"): Case("college"),
    ("GET", "/api/v1/booklets/{booklet_id}/result-sheets"): Case("college"),
    ("POST", "/api/v1/booklets/{booklet_id}/answers/{answer_id}/approve"): Case(
        "college", _json(lambda w: {"expected_version": _answer_v(w), "teacher_mark": 0})
    ),
    ("POST", "/api/v1/booklets/{booklet_id}/answers/{answer_id}/skip"): Case(
        "college", _json(lambda w: {"expected_version": _answer_v(w)})
    ),
    ("POST", "/api/v1/booklets/{booklet_id}/answers/{answer_id}/reopen"): Case(
        "college", _json(lambda w: {"expected_version": _answer_v(w), "reason": "x"})
    ),
    ("POST", "/api/v1/booklets/{booklet_id}/answers/{answer_id}/withdraw"): Case(
        "college", _json(lambda w: {"expected_version": _answer_v(w)})
    ),
    ("POST", "/api/v1/booklets/{booklet_id}/approve"): Case(
        "college", _json(lambda w: {"expected_version": _v(w)})
    ),
    ("POST", "/api/v1/booklets/{booklet_id}/regions/{region_id}"): Case(
        "college", _json(lambda w: {"expected_version": _v(w), "text": "overwritten"})
    ),
    ("GET", "/api/v1/booklets/{booklet_id}/segments"): Case("college"),
    ("POST", "/api/v1/booklets/{booklet_id}/segments/merge"): Case(
        "college",
        _json(
            lambda w: {
                "expected_version": _v(w),
                "first": w.ids["segment_a"],
                "second": w.ids["segment_b"],
            }
        ),
    ),
    ("POST", "/api/v1/booklets/{booklet_id}/segments/split"): Case(
        "college",
        _json(
            lambda w: {
                "expected_version": _v(w),
                "segment_id": w.ids["segment_a"],
                "at_region": w.ids["region_id"],
            }
        ),
    ),
    ("POST", "/api/v1/booklets/{booklet_id}/segments/reassign"): Case(
        "college",
        _json(lambda w: {"expected_version": _v(w), "segment_id": w.ids["segment_a"]}),
    ),
    ("POST", "/api/v1/booklets/{booklet_id}/segments/move-boundary"): Case(
        "college",
        _json(
            lambda w: {
                "expected_version": _v(w),
                "upper": w.ids["segment_a"],
                "lower": w.ids["segment_b"],
                "region": w.ids["region_id"],
            }
        ),
    ),
    ("POST", "/api/v1/booklets/{booklet_id}/segments/resegment"): Case(
        "college", _json(lambda w: {"expected_version": _v(w)})
    ),
}

# Path parameters whose name differs between the question and booklet families.
_RENAMES = {
    ("/questions/", "diagram_id"): "ref_diagram_id",
    ("/questions/", "answer_id"): "ref_answer_id",
}


def operations(openapi: Mapping[str, Any]) -> list[tuple[str, str]]:
    return [
        (method.upper(), path)
        for path, ops in openapi["paths"].items()
        for method in ops
        if method in ("get", "post", "put", "delete", "patch")
    ]


def unclassified(openapi: Mapping[str, Any]) -> list[tuple[str, str]]:
    return [op for op in operations(openapi) if op not in CASES]


def url(world: World, path: str) -> str:
    out = path
    for name in ("booklet_id", "number", "version", "answer_id", "region_id", "diagram_id"):
        key = name
        for (family, param), renamed in _RENAMES.items():
            if family in path and param == name:
                key = renamed
        out = out.replace("{" + name + "}", world.ids[key])
    for name in (
        "user_id",
        "blueprint_id",
        "question_id",
        "file_id",
        "subject_id",
        "student_id",
        "unit_id",
        "request_id",
        "notification_id",
    ):
        out = out.replace("{" + name + "}", world.ids[name])
    # A's report request, when the world has A's Governor (``add_report_request``); otherwise
    # an id no college has.
    out = out.replace("{report_request_id}", world.ids.get("report_request_id", str(uuid4())))
    assert "{" not in out, out
    return out


def call(world: World, method: str, path: str, case: Case) -> Any:
    if case.as_governor:
        assert world.b_governor is not None, "this case needs college B's Governor"
        headers = dict(world.b_governor)
    else:
        headers = dict(world.b_admin if case.as_admin else world.b)
    extra = case.request(world) if case.request else {}
    headers |= extra.pop("headers", {})
    return world.client.request(method, url(world, path), headers=headers, **extra)


def invite_with_another_colleges_subject(world: World) -> Any:
    """B's admin invites an SME with A's subject: the subject is not B's, so it is refused
    (422 "no such subject", the subject is never named) and nobody is invited."""
    return world.client.post(
        f"{BASE}/accounts",
        headers=world.b_admin,
        json={
            "display_name": "Sweep SME",
            "email": "sweep.sme@demo-eng.example.test",
            "subject_ids": [world.ids["subject_id"]],
        },
    )


def upload_for_another_college(world: World) -> Any:
    """B's admin uploads A's student's roll number into B's own unit (if B has one) or into
    A's unit: A's unit is not found, and in B's college A's roll number is unknown."""
    return world.client.post(
        f"{BASE}/units/{world.ids['unit_id']}/booklets",
        headers=world.b_admin,
        files=[
            ("files", (f"{world.ids['student_usn']}.pdf", fake_pdf(1, "b-a"), "application/pdf"))
        ],
    )


def smes_of_another_colleges_subject(world: World) -> Any:
    """B's admin asks which SMEs may own a unit of A's subject: nobody (an empty list)."""
    return world.client.get(
        f"{BASE}/units/smes",
        headers=world.b_admin,
        params={"subject_id": world.ids["subject_id"]},
    )
