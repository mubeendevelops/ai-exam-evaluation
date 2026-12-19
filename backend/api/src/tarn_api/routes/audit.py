"""The Governor's audit log browser (Stage H, P42): ``GET /api/v1/audit-events``.

Who did what, when and to which unit or content item, newest first, 50 a page (keyset paging),
kept by action group, actor, unit code and UTC dates. Never an event's before/after (D210,
D254): the response model has no field for them. ``view_audit`` is the Governor's alone."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from tarn_api.backends import unit_of_work
from tarn_api.schemas import (
    AuditActorOptionOut,
    AuditEventOut,
    AuditEventsOut,
    AuditGroupOut,
    AuditOptionsOut,
    ErrorOut,
)
from tarn_api.security import BackendsDep, PrincipalDep, current_user
from tarn_core.domain.audit_view import (
    CODE_MAX,
    AuditCursor,
    AuditFilter,
    AuditGroup,
    parse_actor,
)
from tarn_core.domain.personas import Capability

router = APIRouter(
    prefix="/api/v1",
    tags=["audit"],
    responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}, 422: {"model": ErrorOut}},
)


@router.get(
    "/audit-events/options",
    response_model=AuditOptionsOut,
    summary="What the audit log filters can choose",
    description="The action groups, and every account of the college plus the system and the "
    "Tarn operator, as the actor filter takes them.",
)
def options(who: PrincipalDep, backends: BackendsDep) -> AuditOptionsOut:
    with unit_of_work(backends, who.college_id) as unit:
        current_user(unit, who, Capability.VIEW_AUDIT)
        found = unit.audit_log.options(who.college_id, who.user_id)
    return AuditOptionsOut(
        groups=[AuditGroupOut(key=g.value, label=label) for g, label in found.groups],
        actors=[
            AuditActorOptionOut(
                key=a.key, name=a.name, role=None if a.role is None else a.role.value
            )
            for a in found.actors
        ],
    )


@router.get(
    "/audit-events",
    response_model=AuditEventsOut,
    summary="The college's audit log",
    description="Newest first, 50 a page. Each event: time, action in the screen's words, the "
    "actor (name and role, or the system or a Tarn operator), the unit's code and, for content "
    "events, the question's, paper's or subject's code. Never before/after, booklets, "
    "students, roll numbers, marks or notes. Continue with `next` as `before`.",
)
def events(
    who: PrincipalDep,
    backends: BackendsDep,
    group: Annotated[AuditGroup | None, Query(description="One action group.")] = None,
    actor: Annotated[
        str | None,
        Query(max_length=40, description="A user's id, `system` or `operator`."),
    ] = None,
    unit_code: Annotated[
        str | None, Query(max_length=CODE_MAX, description="A unit's code, ignoring case.")
    ] = None,
    from_: Annotated[
        date | None, Query(alias="from", description="First day included (UTC).")
    ] = None,
    to: Annotated[date | None, Query(description="Last day included (UTC).")] = None,
    before: Annotated[
        str | None,
        Query(max_length=80, description="The previous page's `next`."),
    ] = None,
) -> AuditEventsOut:
    where = AuditFilter(
        group=group,
        actor=parse_actor(actor) if actor else None,
        unit_code=(unit_code or "").strip(),
        from_date=from_,
        to_date=to,
    )
    cursor = AuditCursor.decode(before) if before else None
    with unit_of_work(backends, who.college_id) as unit:
        current_user(unit, who, Capability.VIEW_AUDIT)
        page = unit.audit_log.page(who.college_id, who.user_id, where, cursor)
    return AuditEventsOut(
        events=[
            AuditEventOut(
                id=r.id,
                at=r.at,
                action=r.action.value,
                label=r.words,
                group=r.group.value,
                actor_kind=r.actor_kind.value,
                actor_id=r.actor_id,
                actor_name=r.actor_name,
                actor_role=None if r.actor_role is None else r.actor_role.value,
                unit_code=r.unit_code,
                content_code=r.content_code,
            )
            for r in page.rows
        ],
        next=None if page.next is None else page.next.encode(),
    )
