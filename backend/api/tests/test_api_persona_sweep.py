"""P24: every published operation, called by the admin, an SME and the Governor of the demo
commerce college with its own ids. The table of what each needs is ``tarn_api.persona_sweep``;
it must agree with the core's capability table and leave nothing out."""

from collections.abc import Iterator
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from tarn_adapters.config import Settings
from tarn_adapters.stages import LocalStageRunner
from tarn_adapters.testing import scripted_stages
from tarn_api import persona_sweep
from tarn_api.app import create_app
from tarn_api.persona_sweep import ACCESS, MARKS_AND_TEXT, PERSONAS, checked, unclassified
from tarn_api.security import ROLE_REFUSED
from tarn_api.tenancy_sweep import (
    A_INSTITUTION,
    World,
    add_report_request,
    build_world,
    login,
)
from tarn_api.testing import MemoryBackends
from tarn_core.domain.personas import CAPABILITIES, Capability
from tarn_core.domain.tenancy import Role
from tarn_core.ids import BookletId, CollegeId
from tarn_core.seed import DEV_PASSWORD
from tarn_core.testing.auth_world import AuthWorld
from tarn_core.testing.seed_world import seed_in_memory

GOVERNOR = "governor@demo-com.example.test"


@pytest.fixture(scope="module")
def sweep() -> Iterator[tuple[World, dict[str, dict[str, str]]]]:
    backends = MemoryBackends()
    mem = backends.mem
    seed_in_memory(mem)
    tenant = mem.identity.find_tenant(A_INSTITUTION)
    assert tenant is not None
    world = AuthWorld(mem)
    world.accounts.invite_governor(
        tenant.college_id, display_name="Demo Governor", email=GOVERNOR, operator="sweep"
    )
    world.auth.accept_invite(tenant.college_id, mem.mailer.last_token(GOVERNOR), DEV_PASSWORD)
    app = create_app(
        Settings(_env_file=None, device="cpu", rate_limits_enabled=False), backends=backends
    )

    def process() -> None:
        runner = LocalStageRunner(scripted_stages(mem.blobs), mem)
        assert runner.run(CollegeId(UUID(int=0)), BookletId(UUID(int=0))) == []

    with TestClient(app) as client:
        w = build_world(client, process)
        personas = {
            "admin": w.a_admin,
            "sme": w.a,
            "governor": login(client, A_INSTITUTION, GOVERNOR),
        }
        add_report_request(w, personas["governor"])
        yield w, personas


def test_every_published_operation_is_classified(
    sweep: tuple[World, dict[str, dict[str, str]]],
) -> None:
    world, _ = sweep
    assert unclassified(world.client.get("/openapi.json").json()) == []


def test_the_sweep_table_is_the_core_capability_table() -> None:
    """Every capability is checked by some route, and each persona's routes are exactly the
    ones its capabilities open."""
    used = {c for access in ACCESS.values() if isinstance(access, frozenset) for c in access}
    assert used == set(Capability)
    assert set(CAPABILITIES) == set(Role)
    assert CAPABILITIES[Role.GOVERNOR] == frozenset(  # P28, P39 (D248)
        {
            Capability.FREEZE_UNITS,
            Capability.RETURN_UNITS,
            Capability.VIEW_MARKS,
            Capability.RECEIVE_NOTICES,
            Capability.VIEW_WORKLOAD,  # P41 (D258)
            Capability.SET_PASS_PERCENT,  # P41 (D250, D267)
            Capability.VIEW_AUDIT,  # P42 (D254)
            Capability.REQUEST_REPORTS,  # P43 (D255)
        }
    )


def test_only_the_governor_opens_a_marks_route() -> None:
    """D167, D248: every route guarded by ``view_marks`` is the Governor's alone (the admin and
    the SME are refused). Mutation-checked in P39: giving the admin ``view_marks`` fails this
    test and ``test_the_admin_never_sees_marks``."""
    marks = [
        op for op, a in ACCESS.items() if isinstance(a, frozenset) and Capability.VIEW_MARKS in a
    ]
    assert ("GET", "/api/v1/governor/summary") in marks
    for op in marks:
        access = ACCESS[op]
        assert isinstance(access, frozenset)
        assert {r for r in Role if access & CAPABILITIES[r]} == {Role.GOVERNOR}, op


def test_the_admin_is_refused_every_marks_text_review_and_sheet_route() -> None:
    admin = CAPABILITIES[Role.ADMIN]
    for op in MARKS_AND_TEXT:
        access = ACCESS[op]
        assert isinstance(access, frozenset) and not access & admin, op
    names = {path for _, path in MARKS_AND_TEXT}
    for needed in ("/review", "/result-sheets", "/pages/{number}/text"):
        assert any(needed in path for path in names), needed


@pytest.mark.parametrize("persona", PERSONAS)
def test_every_persona_signs_in_and_reads_itself(
    sweep: tuple[World, dict[str, dict[str, str]]], persona: str
) -> None:
    world, personas = sweep
    me = world.client.get("/api/v1/auth/me", headers=personas[persona])
    assert me.status_code == 200
    role = Role(me.json()["user"]["role"])
    assert role.value == persona
    assert sorted(me.json()["capabilities"]) == sorted(c.value for c in CAPABILITIES[role])


@pytest.mark.parametrize(("method", "path"), checked(), ids=lambda v: str(v))
def test_each_persona_is_allowed_or_refused_as_the_table_says(
    sweep: tuple[World, dict[str, dict[str, str]]], method: str, path: str
) -> None:
    world, personas = sweep
    access = ACCESS[(method, path)]
    assert isinstance(access, frozenset)
    for persona in PERSONAS:
        allowed = bool(access & CAPABILITIES[Role(persona)])
        response = persona_sweep.call(world, personas[persona], method, path)
        if allowed:
            assert response.status_code not in (401, 403), (persona, method, path, response.text)
        else:
            assert response.status_code == 403, (persona, method, path, response.text)
            assert response.json() == {"detail": ROLE_REFUSED}


STAGE_G = (
    # P31, P36: the SME's figures and reports
    ("GET", "/api/v1/me/assignments/summary"),
    ("GET", "/api/v1/me/reports"),
    # P32: delegation suggestion
    ("GET", "/api/v1/units/{unit_id}/delegates"),
    # P33: schemas, clone, generate
    ("GET", "/api/v1/schemas"),
    ("POST", "/api/v1/blueprints/{blueprint_id}/clone"),
    ("POST", "/api/v1/blueprints/{blueprint_id}/paper"),
    # P34: papers and the paper PDF
    ("GET", "/api/v1/papers"),
    ("POST", "/api/v1/papers"),
    ("GET", "/api/v1/blueprints/{blueprint_id}/versions/{version}/paper.pdf"),
    # P35: the used-in warning
    ("GET", "/api/v1/questions/{question_id}/usage"),
    # P36: profile fields
    ("PUT", "/api/v1/accounts/{user_id}"),
    # P37: notifications and search
    ("GET", "/api/v1/notifications"),
    ("GET", "/api/v1/notifications/unread-count"),
    ("POST", "/api/v1/notifications/read-all"),
    ("POST", "/api/v1/notifications/{notification_id}/read"),
    ("GET", "/api/v1/search"),
)
"""Every operation Stage G (P31-P37) published, by name (P38 item 1)."""


def test_the_stage_g_operations_are_swept(
    sweep: tuple[World, dict[str, dict[str, str]]],
) -> None:
    """Each is published, needs a capability (none is public or merely signed-in), is called
    by every persona in ``checked()`` and is classified by the cross-college sweep too. The
    SME's own views (``view_own_work``) are refused to the admin and the Governor; the
    content routes to the admin; the profile edit to the SME and the Governor. Since P39 the
    bell is every persona's (``receive_notices``, D248)."""
    from tarn_api.tenancy_sweep import CASES

    world, _ = sweep
    published = set(persona_sweep.operations(world.client.get("/openapi.json").json()))
    swept = set(checked())
    for op in STAGE_G:
        assert op in published and op in swept and op in CASES, op
        access = ACCESS[op]
        assert isinstance(access, frozenset), op
        allowed = {r for r in Role if access & CAPABILITIES[r]}
        if op[0] == "PUT":
            expected = {Role.ADMIN}
        elif "/notifications" in op[1]:
            expected = set(Role)
        else:
            expected = {Role.SME}
        assert allowed == expected, (op, allowed)


_G, _A = Role.GOVERNOR, Role.ADMIN
STAGE_H: dict[tuple[str, str], set[Role]] = {
    # P39: the dashboard
    ("GET", "/api/v1/governor/summary"): {_G},
    # P40: the review, the sheet PDFs, the send-back (the admin's return, now the Governor's too)
    ("GET", "/api/v1/units/{unit_id}/marks"): {_G},
    ("GET", "/api/v1/units/{unit_id}/booklets/{booklet_id}/sheets/{version}/pdf"): {_G},
    ("POST", "/api/v1/units/{unit_id}/return"): {_A, _G},
    # P41: analytics, pass percentage, SME workload
    ("GET", "/api/v1/analytics/options"): {_G},
    ("GET", "/api/v1/analytics/groups"): {_G},
    ("GET", "/api/v1/analytics/trend"): {_G},
    ("GET", "/api/v1/analytics/papers/{blueprint_id}/questions"): {_G},
    ("GET", "/api/v1/analytics/agreement"): {_G},
    ("GET", "/api/v1/college/pass-percent"): {_G},
    ("PUT", "/api/v1/college/pass-percent"): {_G},
    ("GET", "/api/v1/governor/workload"): {_G},
    # P42: the audit log browser
    ("GET", "/api/v1/audit-events"): {_G},
    ("GET", "/api/v1/audit-events/options"): {_G},
    # P43: report requests (both read; the Governor asks and withdraws, the admin answers)
    ("GET", "/api/v1/report-requests"): {_A, _G},
    ("GET", "/api/v1/report-requests/{report_request_id}"): {_A, _G},
    ("POST", "/api/v1/report-requests"): {_G},
    ("POST", "/api/v1/report-requests/{report_request_id}/withdraw"): {_G},
    ("POST", "/api/v1/report-requests/{report_request_id}/initiate"): {_A},
    ("POST", "/api/v1/report-requests/{report_request_id}/decline"): {_A},
}
"""Every operation Stage H (P39-P43) published or opened to a new persona, with exactly the
personas allowed (P44 item 1)."""


def test_the_stage_h_operations_are_swept(
    sweep: tuple[World, dict[str, dict[str, str]]],
) -> None:
    """Each is published, needs a capability, is called by every persona in ``checked()`` and
    is classified by the cross-college sweep; the personas allowed are exactly those named.
    No marks route is ever the admin's or an SME's (D167, D248)."""
    from tarn_api.tenancy_sweep import CASES

    world, _ = sweep
    published = set(persona_sweep.operations(world.client.get("/openapi.json").json()))
    swept = set(checked())
    for op, expected in STAGE_H.items():
        assert op in published and op in swept and op in CASES, op
        access = ACCESS[op]
        assert isinstance(access, frozenset), op
        allowed = {r for r in Role if access & CAPABILITIES[r]}
        assert allowed == expected, (op, allowed)
        if Capability.VIEW_MARKS in access:
            assert allowed == {Role.GOVERNOR}, op
    # Nothing published since P39 escaped this list: every operation that needs a Stage H
    # capability is named here.
    stage_h_capabilities = {
        Capability.VIEW_MARKS,
        Capability.VIEW_WORKLOAD,
        Capability.VIEW_AUDIT,
        Capability.SET_PASS_PERCENT,
        Capability.REQUEST_REPORTS,
        Capability.HANDLE_REPORT_REQUESTS,
    }
    needing = {
        op
        for op, access in ACCESS.items()
        if isinstance(access, frozenset) and access & stage_h_capabilities
    }
    assert needing <= set(STAGE_H), needing - set(STAGE_H)
