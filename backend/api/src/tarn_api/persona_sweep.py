"""Tests only. The persona sweep of P24 (like ``tenancy_sweep``): every operation the API
publishes, called by the admin, an SME and the Governor of one college, with that college's own
ids. ``ACCESS`` names what each operation needs; an operation it does not know fails the test,
so a new route cannot slip past the capability table (``tarn_core.domain.personas``).

- a set of capabilities: the persona may call it iff it has one of them (403 otherwise);
- ``public``: needs no sign-in (sign-in, registration, links, health);
- ``signed_in``: any signed-in persona, for their own account (me, logout, passwords).

Allowed calls must not be refused for the role (anything but 403); the request bodies are
valid, so a 403 means the capability check. Calls that remove things run last."""

from collections.abc import Callable, Mapping
from typing import Any, Literal

from tarn_api.tenancy_sweep import BASE, CASES, REPORT_REQUEST, World, url
from tarn_core.domain.personas import Capability
from tarn_core.testing import fake_pdf

C = Capability
Access = frozenset[Capability] | Literal["public", "signed_in"]
PERSONAS = ("admin", "sme", "governor")


def _needs(*capabilities: Capability) -> frozenset[Capability]:
    return frozenset(capabilities)


_PUBLIC: Access = "public"
_SIGNED_IN: Access = "signed_in"
_SMES = _needs(C.MANAGE_SMES)
_SUBJECTS = _needs(C.MANAGE_SUBJECTS)
_STUDENTS = _needs(C.MANAGE_STUDENTS)
_UPLOAD = _needs(C.UPLOAD_BOOKLETS)
_ASSIGN = _needs(C.ASSIGN_UNITS)
_PROGRESS = _needs(C.VIEW_PROGRESS)
_OVERVIEW = _needs(C.VIEW_OVERVIEW)
_REDISTRIBUTE = _needs(C.REDISTRIBUTE_UNITS)
_REQUEST = _needs(C.REQUEST_REASSIGNMENT)
_AUTHOR = _needs(C.AUTHOR_CONTENT)
_EVALUATE = _needs(C.EVALUATE)
_FREEZE = _needs(C.FREEZE_UNITS)

ACCESS: Mapping[tuple[str, str], Access] = {
    # --- no sign-in, or the caller's own account ----------------------------------------------
    ("GET", "/api/v1/health"): _PUBLIC,
    ("POST", "/api/v1/auth/login"): _PUBLIC,
    ("POST", "/api/v1/auth/refresh"): _PUBLIC,
    ("POST", "/api/v1/auth/password/forgot"): _PUBLIC,
    ("POST", "/api/v1/auth/password/reset"): _PUBLIC,
    ("POST", "/api/v1/auth/password/recover"): _PUBLIC,
    ("POST", "/api/v1/auth/invitations/accept"): _PUBLIC,
    ("GET", "/api/v1/auth/password-bloom"): _PUBLIC,
    ("GET", "/api/v1/registrations/availability"): _PUBLIC,
    ("POST", "/api/v1/registrations"): _PUBLIC,
    ("POST", "/api/v1/registrations/verify-email"): _PUBLIC,
    ("POST", "/api/v1/auth/logout"): _SIGNED_IN,
    ("GET", "/api/v1/auth/me"): _SIGNED_IN,
    ("POST", "/api/v1/auth/password/change"): _SIGNED_IN,
    ("POST", "/api/v1/auth/recovery-codes"): _SIGNED_IN,
    # --- the admin: SMEs, subjects, students, uploads (D159, D160, D162) ----------------------
    ("GET", "/api/v1/accounts"): _SMES,
    ("POST", "/api/v1/accounts"): _SMES,
    ("POST", "/api/v1/accounts/{user_id}/disable"): _SMES,
    ("POST", "/api/v1/accounts/{user_id}/enable"): _SMES,
    ("POST", "/api/v1/accounts/{user_id}/force-reset"): _SMES,
    ("POST", "/api/v1/accounts/{user_id}/unlock"): _SMES,
    ("GET", "/api/v1/accounts/{user_id}/subjects"): _SMES,
    ("POST", "/api/v1/accounts/{user_id}/subjects/{subject_id}"): _SMES,
    ("DELETE", "/api/v1/accounts/{user_id}/subjects/{subject_id}"): _SMES,
    ("GET", "/api/v1/subjects"): _needs(C.MANAGE_SUBJECTS, C.AUTHOR_CONTENT),
    ("POST", "/api/v1/subjects"): _SUBJECTS,
    ("PUT", "/api/v1/subjects/{subject_id}"): _SUBJECTS,
    ("POST", "/api/v1/subjects/{subject_id}/retire"): _SUBJECTS,
    ("POST", "/api/v1/roster/import"): _STUDENTS,
    ("GET", "/api/v1/students"): _STUDENTS,
    ("POST", "/api/v1/students"): _STUDENTS,
    ("PUT", "/api/v1/students/{student_id}"): _STUDENTS,
    ("GET", "/api/v1/units/papers"): _ASSIGN,
    ("GET", "/api/v1/units/smes"): _ASSIGN,
    ("POST", "/api/v1/units"): _ASSIGN,
    ("POST", "/api/v1/units/{unit_id}/booklets"): _UPLOAD,
    ("POST", "/api/v1/booklets/{booklet_id}/replace"): _UPLOAD,
    ("POST", "/api/v1/booklets/{booklet_id}/pages/{number}/use-anyway"): _UPLOAD,
    ("DELETE", "/api/v1/accounts/{user_id}"): _SMES,
    ("PUT", "/api/v1/accounts/{user_id}"): _SMES,
    ("POST", "/api/v1/accounts/{user_id}/subjects/{subject_id}/revoke"): _SMES,
    # --- moving work between SMEs (P27, D163) -------------------------------------------------
    ("POST", "/api/v1/units/{unit_id}/transfer"): _REDISTRIBUTE,
    ("GET", "/api/v1/units/{unit_id}/transfers"): _REDISTRIBUTE,
    ("POST", "/api/v1/delegation-requests/{request_id}/decline"): _REDISTRIBUTE,
    ("POST", "/api/v1/units/{unit_id}/delegation-requests"): _REQUEST,
    ("GET", "/api/v1/units/{unit_id}/delegates"): _REQUEST,
    ("POST", "/api/v1/delegation-requests/{request_id}/withdraw"): _REQUEST,
    ("GET", "/api/v1/delegation-requests"): _needs(C.REDISTRIBUTE_UNITS, C.REQUEST_REASSIGNMENT),
    # --- submit, return, freeze (P28, D164) ---------------------------------------------------
    ("POST", "/api/v1/units/{unit_id}/submit"): _needs(C.SUBMIT_UNITS),
    ("POST", "/api/v1/units/{unit_id}/return"): _needs(C.RETURN_UNITS),
    ("POST", "/api/v1/units/{unit_id}/freeze"): _FREEZE,
    ("GET", "/api/v1/units/{unit_id}/frozen-record"): _FREEZE,
    # --- the Governor's review: marks and sheet PDFs of submitted and frozen units (P40) -----
    ("GET", "/api/v1/units/{unit_id}/marks"): _needs(C.VIEW_MARKS),
    ("GET", "/api/v1/units/{unit_id}/booklets/{booklet_id}/sheets/{version}/pdf"): _needs(
        C.VIEW_MARKS
    ),
    # --- the admin's dashboard, progress report and health box: counts, never marks (P29) ----
    ("GET", "/api/v1/overview"): _OVERVIEW,
    ("GET", "/api/v1/overview/progress"): _OVERVIEW,
    ("GET", "/api/v1/overview/system"): _OVERVIEW,
    # --- the SME's own figures (P31, D216) ------------------------------------------------------
    ("GET", "/api/v1/me/assignments/summary"): _needs(C.VIEW_OWN_WORK),
    ("GET", "/api/v1/me/reports"): _needs(C.VIEW_OWN_WORK),
    # --- the Governor's dashboard: figures from frozen records (P39, D248-D250) ----------------
    ("GET", "/api/v1/governor/summary"): _needs(C.VIEW_MARKS),
    # --- the Governor's analytics, pass percentage and SME workload (P41, D265-D268) ----------
    ("GET", "/api/v1/analytics/options"): _needs(C.VIEW_MARKS),
    ("GET", "/api/v1/analytics/groups"): _needs(C.VIEW_MARKS),
    ("GET", "/api/v1/analytics/trend"): _needs(C.VIEW_MARKS),
    ("GET", "/api/v1/analytics/papers/{blueprint_id}/questions"): _needs(C.VIEW_MARKS),
    ("GET", "/api/v1/analytics/agreement"): _needs(C.VIEW_MARKS),
    ("GET", "/api/v1/college/pass-percent"): _needs(C.VIEW_MARKS),
    ("PUT", "/api/v1/college/pass-percent"): _needs(C.SET_PASS_PERCENT),
    ("GET", "/api/v1/governor/workload"): _needs(C.VIEW_WORKLOAD),
    # --- the Governor's audit log browser (P42, D254) -----------------------------------------
    ("GET", "/api/v1/audit-events"): _needs(C.VIEW_AUDIT),
    ("GET", "/api/v1/audit-events/options"): _needs(C.VIEW_AUDIT),
    # --- report requests: the Governor asks, the admin answers, both read (P43, D255) ------
    ("GET", "/api/v1/report-requests"): _needs(C.REQUEST_REPORTS, C.HANDLE_REPORT_REQUESTS),
    ("GET", "/api/v1/report-requests/{report_request_id}"): _needs(
        C.REQUEST_REPORTS, C.HANDLE_REPORT_REQUESTS
    ),
    ("POST", "/api/v1/report-requests"): _needs(C.REQUEST_REPORTS),
    ("POST", "/api/v1/report-requests/{report_request_id}/withdraw"): _needs(C.REQUEST_REPORTS),
    ("POST", "/api/v1/report-requests/{report_request_id}/initiate"): _needs(
        C.HANDLE_REPORT_REQUESTS
    ),
    ("POST", "/api/v1/report-requests/{report_request_id}/decline"): _needs(
        C.HANDLE_REPORT_REQUESTS
    ),
    # --- notifications: every persona's bell (P37, P39, D248); the SME's search (D228) ---------
    ("GET", "/api/v1/notifications"): _needs(C.RECEIVE_NOTICES),
    ("GET", "/api/v1/notifications/unread-count"): _needs(C.RECEIVE_NOTICES),
    ("POST", "/api/v1/notifications/read-all"): _needs(C.RECEIVE_NOTICES),
    ("POST", "/api/v1/notifications/{notification_id}/read"): _needs(C.RECEIVE_NOTICES),
    ("GET", "/api/v1/search"): _needs(C.VIEW_OWN_WORK),
    # --- progress: admin and SME, no marks for the admin (D167) -------------------------------
    ("GET", "/api/v1/booklets"): _PROGRESS,
    ("GET", "/api/v1/booklets/{booklet_id}"): _PROGRESS,
    ("GET", "/api/v1/units"): _needs(C.VIEW_PROGRESS, C.FREEZE_UNITS),
    ("GET", "/api/v1/units/{unit_id}"): _PROGRESS,
    # A flagged page's cleaned image: the SME, and the admin while it waits for a retake (P26).
    ("GET", "/api/v1/booklets/{booklet_id}/pages/{number}/image"): _needs(
        C.EVALUATE, C.UPLOAD_BOOKLETS
    ),
    # --- the SME's content (D165, D178) -------------------------------------------------------
    ("POST", "/api/v1/blueprints/validate"): _AUTHOR,
    ("GET", "/api/v1/blueprints"): _AUTHOR,
    ("POST", "/api/v1/blueprints"): _AUTHOR,
    ("GET", "/api/v1/blueprints/{blueprint_id}"): _AUTHOR,
    ("PUT", "/api/v1/blueprints/{blueprint_id}"): _AUTHOR,
    ("GET", "/api/v1/blueprints/{blueprint_id}/versions"): _AUTHOR,
    ("GET", "/api/v1/blueprints/{blueprint_id}/deletion"): _AUTHOR,
    ("DELETE", "/api/v1/blueprints/{blueprint_id}"): _AUTHOR,
    ("GET", "/api/v1/schemas"): _AUTHOR,
    ("POST", "/api/v1/blueprints/{blueprint_id}/clone"): _AUTHOR,
    ("POST", "/api/v1/blueprints/{blueprint_id}/paper"): _AUTHOR,
    ("GET", "/api/v1/blueprints/{blueprint_id}/versions/{version}/paper.pdf"): _AUTHOR,
    ("GET", "/api/v1/papers"): _AUTHOR,
    ("POST", "/api/v1/papers"): _AUTHOR,
    ("GET", "/api/v1/questions/{question_id}/deletion"): _AUTHOR,
    ("GET", "/api/v1/questions/{question_id}/usage"): _AUTHOR,
    ("DELETE", "/api/v1/questions/{question_id}"): _AUTHOR,
    ("GET", "/api/v1/questions"): _AUTHOR,
    ("POST", "/api/v1/questions"): _AUTHOR,
    ("GET", "/api/v1/question-topics"): _AUTHOR,
    ("GET", "/api/v1/questions/{question_id}"): _AUTHOR,
    ("PUT", "/api/v1/questions/{question_id}"): _AUTHOR,
    ("PUT", "/api/v1/questions/{question_id}/rubric"): _AUTHOR,
    ("POST", "/api/v1/questions/{question_id}/reference-answers"): _AUTHOR,
    ("PUT", "/api/v1/questions/{question_id}/reference-answers/{answer_id}"): _AUTHOR,
    ("DELETE", "/api/v1/questions/{question_id}/reference-answers/{answer_id}"): _AUTHOR,
    ("PUT", "/api/v1/questions/{question_id}/glossary"): _AUTHOR,
    ("POST", "/api/v1/questions/{question_id}/key-files"): _AUTHOR,
    ("GET", "/api/v1/questions/{question_id}/key-files/{file_id}/content"): _AUTHOR,
    ("POST", "/api/v1/questions/{question_id}/diagrams"): _AUTHOR,
    ("GET", "/api/v1/questions/{question_id}/diagrams/{diagram_id}/content"): _AUTHOR,
    ("GET", "/api/v1/questions/{question_id}/diagrams/{diagram_id}/graph"): _AUTHOR,
    ("POST", "/api/v1/questions/{question_id}/diagrams/{diagram_id}/graph/edits"): _AUTHOR,
    ("POST", "/api/v1/questions/{question_id}/diagrams/{diagram_id}/recognize"): _AUTHOR,
    # --- the SME's evaluation: pages, text, marks, reviews, sheets (never the admin, D167) ----
    ("DELETE", "/api/v1/booklets/{booklet_id}"): _EVALUATE,
    ("GET", "/api/v1/booklets/{booklet_id}/pages/{number}/text"): _EVALUATE,
    ("GET", "/api/v1/booklets/{booklet_id}/diagrams"): _EVALUATE,
    ("POST", "/api/v1/booklets/{booklet_id}/diagrams/{diagram_id}/edits"): _EVALUATE,
    ("GET", "/api/v1/booklets/{booklet_id}/answers/{answer_id}/diagram-comparisons"): _EVALUATE,
    ("GET", "/api/v1/booklets/{booklet_id}/result-sheets/{version}/pdf"): _EVALUATE,
    ("POST", "/api/v1/booklets/{booklet_id}/lock"): _EVALUATE,
    ("DELETE", "/api/v1/booklets/{booklet_id}/lock"): _EVALUATE,
    ("GET", "/api/v1/booklets/{booklet_id}/review"): _EVALUATE,
    ("GET", "/api/v1/booklets/{booklet_id}/result-sheets"): _EVALUATE,
    ("POST", "/api/v1/booklets/{booklet_id}/answers/{answer_id}/approve"): _EVALUATE,
    ("POST", "/api/v1/booklets/{booklet_id}/answers/{answer_id}/skip"): _EVALUATE,
    ("POST", "/api/v1/booklets/{booklet_id}/answers/{answer_id}/reopen"): _EVALUATE,
    ("POST", "/api/v1/booklets/{booklet_id}/answers/{answer_id}/withdraw"): _EVALUATE,
    ("POST", "/api/v1/booklets/{booklet_id}/approve"): _EVALUATE,
    ("POST", "/api/v1/booklets/{booklet_id}/regions/{region_id}"): _EVALUATE,
    ("GET", "/api/v1/booklets/{booklet_id}/segments"): _EVALUATE,
    ("POST", "/api/v1/booklets/{booklet_id}/segments/merge"): _EVALUATE,
    ("POST", "/api/v1/booklets/{booklet_id}/segments/split"): _EVALUATE,
    ("POST", "/api/v1/booklets/{booklet_id}/segments/reassign"): _EVALUATE,
    ("POST", "/api/v1/booklets/{booklet_id}/segments/move-boundary"): _EVALUATE,
    ("POST", "/api/v1/booklets/{booklet_id}/segments/resegment"): _EVALUATE,
}

MARKS_AND_TEXT = frozenset(
    op
    for op, access in ACCESS.items()
    if access == _EVALUATE or (op[0] == "GET" and access == _AUTHOR)
)
"""What D167 keeps from the admin: marks, answer text, reviews, sheets, and the keys."""

# Bodies of the operations the cross-college sweep calls "own" (it never needs one there).
_ROSTER = "name,usn,class/section\nPersona Student,PERSONA001,X\n"
_OWN_BODIES: Mapping[tuple[str, str], Callable[[World], dict[str, Any]]] = {
    ("POST", "/api/v1/accounts"): lambda w: {
        "json": {"display_name": "Persona SME", "email": "persona.sme@demo-com.example.test"}
    },
    ("PUT", "/api/v1/accounts/{user_id}"): lambda w: {
        "json": {"display_name": "Persona SME", "employee_id": "P-1", "department": "Persona"}
    },
    ("POST", "/api/v1/subjects"): lambda w: {"json": {"code": "PERSONA", "name": "Persona"}},
    ("POST", "/api/v1/roster/import"): lambda w: {
        "content": _ROSTER,
        "headers": {"Content-Type": "text/csv"},
    },
    ("POST", "/api/v1/students"): lambda w: {
        "json": {"name": "Persona Student", "usn": "PERSONA002", "class_section": "X"}
    },
    ("PUT", "/api/v1/students/{student_id}"): lambda w: {
        "json": {"name": "Persona Student", "usn": "PERSONA003", "class_section": "X"}
    },
    ("POST", "/api/v1/blueprints/validate"): lambda w: {"json": w.blueprint_document},
    ("POST", "/api/v1/blueprints"): lambda w: {"json": w.blueprint_document},
    ("POST", "/api/v1/papers"): lambda w: {
        "json": {"title": "Persona paper", "subject_id": w.ids["subject_id"]}
    },
    ("POST", "/api/v1/questions"): lambda w: {
        "json": {
            "subject_id": w.ids["subject_id"],
            "code": "PERSONA-Q1",
            "text": "A synthetic question.",
            "max_marks": 2,
            "difficulty": "easy",
        }
    },
    ("POST", "/api/v1/units"): lambda w: {
        "json": {
            "paper_id": w.ids["blueprint_id"],
            "year": "Persona",
            "owner_id": w.ids["user_id"],
            "due_date": "2030-01-01",
        }
    },
    ("POST", "/api/v1/units/{unit_id}/submit"): lambda w: {"json": {"unmarked": []}},
    ("POST", "/api/v1/units/{unit_id}/return"): lambda w: {"json": {"note": "Persona"}},
    ("POST", "/api/v1/units/{unit_id}/freeze"): lambda w: {"json": {}},
    ("GET", "/api/v1/analytics/groups"): lambda w: {"params": {"by": "subject"}},
    ("GET", "/api/v1/analytics/trend"): lambda w: {"params": {"subject_id": w.ids["subject_id"]}},
    ("PUT", "/api/v1/college/pass-percent"): lambda w: {"json": {"pass_percent": 40}},
    ("POST", "/api/v1/report-requests"): lambda w: {"json": dict(REPORT_REQUEST)},
    ("POST", "/api/v1/units/{unit_id}/booklets"): lambda w: {
        # Named by no roll number: the file is refused, the request is allowed (200).
        "files": [("files", ("persona.pdf", fake_pdf(1, "persona"), "application/pdf"))],
    },
}

LAST = (
    # The world's paper and question are in use (409), but they go last all the same.
    ("DELETE", "/api/v1/questions/{question_id}"),
    ("DELETE", "/api/v1/blueprints/{blueprint_id}"),
    ("DELETE", "/api/v1/accounts/{user_id}/subjects/{subject_id}"),
    ("POST", "/api/v1/subjects/{subject_id}/retire"),
    ("POST", "/api/v1/accounts/{user_id}/disable"),
    ("DELETE", "/api/v1/booklets/{booklet_id}"),
    ("DELETE", "/api/v1/accounts/{user_id}"),
)


def operations(openapi: Mapping[str, Any]) -> list[tuple[str, str]]:
    return [
        (method.upper(), path)
        for path, ops in openapi["paths"].items()
        for method in ops
        if method in ("get", "post", "put", "delete", "patch")
    ]


def unclassified(openapi: Mapping[str, Any]) -> list[tuple[str, str]]:
    return [op for op in operations(openapi) if op not in ACCESS]


def checked() -> list[tuple[str, str]]:
    """The operations that need a capability, removals last."""
    ops = [op for op, access in ACCESS.items() if isinstance(access, frozenset)]
    return sorted(ops, key=lambda op: LAST.index(op) + 1 if op in LAST else 0)


def call(world: World, headers: dict[str, str], method: str, path: str) -> Any:
    op = (method, path)
    builder = _OWN_BODIES.get(op)
    if builder is None:
        case = CASES.get(op)
        builder = case.request if case is not None and case.request is not None else None
    extra = builder(world) if builder else {}
    headers = headers | extra.pop("headers", {})
    target = path if "{" not in path else url(world, path)
    if not target.startswith(BASE):
        target = BASE + target
    return world.client.request(method, target, headers=headers, **extra)
