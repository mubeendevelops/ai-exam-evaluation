"""The Governor's audit log browser (Stage H, P42; D254).

Newest first, 50 a page, kept by action group, actor, unit code and UTC dates. The log shows who
did what, when and to which unit or content item, never an event's before/after (D210): the
store returns ``AuditRow``, which has no field for them. The capability is ``view_audit``, the
Governor's alone (D248). Reading the log is not itself audited."""

from dataclasses import dataclass

from tarn_core.domain.audit_view import (
    GROUP_LABELS,
    PAGE_SIZE,
    ActorKind,
    AuditCursor,
    AuditFilter,
    AuditGroup,
    AuditRow,
)
from tarn_core.domain.personas import Capability
from tarn_core.domain.tenancy import Role
from tarn_core.ids import CollegeId, UserId
from tarn_core.ports.repositories import AuditLog, UserRepository
from tarn_core.services.access import require


@dataclass(frozen=True, slots=True, kw_only=True)
class AuditPage:
    rows: tuple[AuditRow, ...]
    next: AuditCursor | None
    """Where the next page starts; None when this is the last."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ActorOption:
    key: str
    """A user's id, ``system`` or ``operator``: what the actor filter takes."""
    name: str
    role: Role | None


@dataclass(frozen=True, slots=True, kw_only=True)
class AuditOptions:
    groups: tuple[tuple[AuditGroup, str], ...]
    actors: tuple[ActorOption, ...]


class AuditLogService:
    def __init__(self, *, audit_log: AuditLog, users: UserRepository) -> None:
        self._log = audit_log
        self._users = users

    def _require(self, college_id: CollegeId, actor_id: UserId) -> None:
        require(self._users.get(college_id, actor_id), Capability.VIEW_AUDIT)

    def options(self, college_id: CollegeId, actor_id: UserId) -> AuditOptions:
        """The groups, and every account of the college (removed ones too: their history
        stays) by name, then the system and the Tarn operator."""
        self._require(college_id, actor_id)
        people = sorted(
            self._users.list(college_id), key=lambda u: (u.display_name.casefold(), str(u.id))
        )
        return AuditOptions(
            groups=tuple((g, GROUP_LABELS[g]) for g in AuditGroup),
            actors=(
                *(ActorOption(key=str(u.id), name=u.display_name, role=u.role) for u in people),
                ActorOption(key=ActorKind.SYSTEM.value, name="System", role=None),
                ActorOption(key=ActorKind.OPERATOR.value, name="Tarn operator", role=None),
            ),
        )

    def page(
        self,
        college_id: CollegeId,
        actor_id: UserId,
        where: AuditFilter,
        before: AuditCursor | None = None,
    ) -> AuditPage:
        self._require(college_id, actor_id)
        # One row more than a page says whether there is a next page.
        rows = tuple(self._log.page(college_id, where, before=before, limit=PAGE_SIZE + 1))
        shown = rows[:PAGE_SIZE]
        more = len(rows) > PAGE_SIZE
        last = shown[-1] if more else None
        return AuditPage(
            rows=shown, next=AuditCursor(at=last.at, id=last.id) if last is not None else None
        )
