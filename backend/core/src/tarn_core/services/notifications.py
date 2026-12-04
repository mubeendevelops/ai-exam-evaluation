"""Notifications (P37, D227, D241; the admin's and the Governor's since P43, D256).

``Notices`` writes a notice in the caller's transaction, so a notice exists exactly when its
event committed: a unit assigned to you (created or transferred to you), transferred away,
returned (with the admin's note), your reassignment request done or declined; since P43 a unit
submitted (to the Governor and the admin), frozen (to the admin and the unit's SME), a report
requested (to the admin), initiated or declined (to the Governor). One notice per person per
event; the admin's and the Governor's go to **active** accounts only (``active_with_role``),
and the caller emails exactly the people it notified (D260). ``NotificationService`` is each
person's inbox: list, unread count, mark read. Payloads carry codes, dates and ids only
(``tarn_core.domain.notifications``)."""

from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC

from tarn_core.domain.notifications import (
    PAGE_MAX,
    Notification,
    NotificationKind,
    NotificationPage,
)
from tarn_core.domain.personas import Capability
from tarn_core.domain.report_request import ReportRequest
from tarn_core.domain.tenancy import Role, User
from tarn_core.domain.unit import DelegationRequest, Unit
from tarn_core.errors import InvariantError
from tarn_core.ids import CollegeId, NotificationId, UserId
from tarn_core.ports.repositories import NotificationRepository, UserRepository
from tarn_core.services._support import Runtime
from tarn_core.services.access import require


def active_with_role(
    users: UserRepository, college_id: CollegeId, roles: Iterable[Role]
) -> list[User]:
    """The college's active accounts of ``roles`` (the shared admin login, the Governor), by
    name: a suspended or removed account gets no notice and no email."""
    wanted = frozenset(roles)
    return sorted(
        (u for u in users.list(college_id) if u.active and u.role in wanted),
        key=lambda u: (u.display_name.casefold(), str(u.id)),
    )


class Notices:
    """The writer the unit and report services share."""

    def __init__(self, repository: NotificationRepository, runtime: Runtime) -> None:
        self._repo = repository
        self._rt = runtime

    def _add(
        self,
        unit: Unit,
        user_id: UserId,
        kind: NotificationKind,
        extra: Mapping[str, str] | None = None,
    ) -> None:
        now = self._rt.clock.now()
        day = now.astimezone(UTC).date()
        self._repo.add(
            unit.college_id,
            Notification(
                id=self._rt.new_id(NotificationId),
                college_id=unit.college_id,
                user_id=user_id,
                kind=kind,
                unit_id=unit.id,
                day=day,
                created_at=now,
                payload={"unit_code": unit.code, **(extra or {})},
            ),
        )

    def assigned(self, unit: Unit) -> None:
        """``unit.owner_id`` has just received the unit (created for them or moved to them)."""
        self._add(
            unit, unit.owner_id, NotificationKind.ASSIGNED, {"due_date": unit.due_date.isoformat()}
        )

    def moved_away(self, unit: Unit, former: UserId, request: DelegationRequest | None) -> None:
        """The unit left ``former``: ``request_done`` when it closed their own request, else
        ``transferred_away``."""
        if request is not None and request.requested_by == former:
            self._add(unit, former, NotificationKind.REQUEST_DONE, {"request_id": str(request.id)})
        else:
            self._add(unit, former, NotificationKind.TRANSFERRED_AWAY)

    def returned(self, unit: Unit, note: str, *, by: Role = Role.ADMIN) -> None:
        """``by``: who sent it back, the admin or the Governor (D252)."""
        self._add(unit, unit.owner_id, NotificationKind.RETURNED, {"note": note, "by": by.value})

    def unit_submitted(self, unit: Unit, to: Sequence[User]) -> None:
        """To the Governor and the admin (``to``: ``active_with_role``)."""
        for user in to:
            self._add(unit, user.id, NotificationKind.UNIT_SUBMITTED)

    def unit_frozen(self, unit: Unit, to: Sequence[User]) -> None:
        """To the admin and the unit's SME, when active."""
        for user in to:
            self._add(unit, user.id, NotificationKind.UNIT_FROZEN)

    def report(self, request: ReportRequest, kind: NotificationKind, to: Sequence[User]) -> None:
        """A report request's notice (``REPORT_KINDS``): its id and purpose code only."""
        now = self._rt.clock.now()
        for user in to:
            self._repo.add(
                request.college_id,
                Notification(
                    id=self._rt.new_id(NotificationId),
                    college_id=request.college_id,
                    user_id=user.id,
                    kind=kind,
                    unit_id=None,
                    report_request_id=request.id,
                    day=now.astimezone(UTC).date(),
                    created_at=now,
                    payload={"purpose": request.purpose.value},
                ),
            )

    def declined(self, unit: Unit, request: DelegationRequest) -> None:
        """No note: the SME reads it in their request list."""
        self._add(
            unit,
            request.requested_by,
            NotificationKind.REQUEST_DECLINED,
            {"request_id": str(request.id)},
        )


class NotificationService:
    """One's own notices (``receive_notices``, every persona): never another user's."""

    def __init__(
        self, *, notifications: NotificationRepository, users: UserRepository, runtime: Runtime
    ) -> None:
        self._repo = notifications
        self._users = users
        self._rt = runtime

    def _me(self, college_id: CollegeId, actor_id: UserId) -> UserId:
        return require(self._users.get(college_id, actor_id), Capability.RECEIVE_NOTICES).id

    def page(
        self, college_id: CollegeId, actor_id: UserId, *, limit: int = 20, offset: int = 0
    ) -> NotificationPage:
        if not 1 <= limit <= PAGE_MAX or offset < 0:
            raise InvariantError(f"limit is 1 to {PAGE_MAX}, offset not negative")
        return self._repo.page(
            college_id, self._me(college_id, actor_id), limit=limit, offset=offset
        )

    def unread(self, college_id: CollegeId, actor_id: UserId) -> int:
        return self._repo.unread(college_id, self._me(college_id, actor_id))

    def mark_read(
        self, college_id: CollegeId, actor_id: UserId, notification_id: NotificationId
    ) -> Notification:
        return self._repo.mark_read(
            college_id, self._me(college_id, actor_id), notification_id, self._rt.clock.now()
        )

    def mark_all_read(self, college_id: CollegeId, actor_id: UserId) -> int:
        return self._repo.mark_all_read(
            college_id, self._me(college_id, actor_id), self._rt.clock.now()
        )


__all__ = ["Notices", "NotificationService", "active_with_role"]
