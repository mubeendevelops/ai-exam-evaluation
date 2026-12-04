"""The Governor's audit browser (P42) computed in plain Python over the in-memory audit sink and
the other in-memory repositories. The PostgreSQL adapter does it in SQL; ``audit_log_contract``
runs one scenario against both."""

from collections.abc import Mapping, Sequence
from uuid import UUID

from tarn_core.domain.audit import AuditEvent
from tarn_core.domain.audit_view import (
    CONTENT_ACTIONS,
    QUESTION_PART_KINDS,
    ActorFilter,
    ActorKind,
    AuditCursor,
    AuditFilter,
    AuditRow,
    actions_of,
    actor_kind,
)
from tarn_core.domain.blueprint import ExamBlueprint
from tarn_core.domain.common import ContentKind
from tarn_core.domain.content import (
    Glossary,
    KeyFile,
    Question,
    ReferenceAnswer,
    ReferenceDiagram,
    RubricCriterion,
    Subject,
)
from tarn_core.domain.tenancy import User
from tarn_core.errors import NotFoundError
from tarn_core.ids import CollegeId, UnitId, UserId
from tarn_core.ports.repositories import ContentItem
from tarn_core.testing.memory_repositories import (
    MemoryBookletRepository,
    MemoryContentRepository,
    MemoryUnitRepository,
    MemoryUserRepository,
)
from tarn_core.testing.memory_runtime import MemoryAuditSink

_PARTS: Mapping[ContentKind, type[ContentItem]] = {
    ContentKind.REFERENCE_ANSWER: ReferenceAnswer,
    ContentKind.RUBRIC_CRITERION: RubricCriterion,
    ContentKind.GLOSSARY: Glossary,
    ContentKind.REFERENCE_DIAGRAM: ReferenceDiagram,
    ContentKind.KEY_FILE: KeyFile,
}


def _text(value: object, key: str) -> str | None:
    found = value.get(key) if isinstance(value, dict) else None
    return found if isinstance(found, str) else None


def _uuid(text: str | None) -> UUID | None:
    try:
        return UUID(text) if text else None
    except ValueError:
        return None


class MemoryAuditLog:
    def __init__(
        self,
        *,
        audit: MemoryAuditSink,
        users: MemoryUserRepository,
        units: MemoryUnitRepository,
        booklets: MemoryBookletRepository,
        content: MemoryContentRepository,
    ) -> None:
        self._audit = audit
        self._users = users
        self._units = units
        self._booklets = booklets
        self._content = content

    def page(
        self,
        college_id: CollegeId,
        where: AuditFilter,
        *,
        before: AuditCursor | None,
        limit: int,
    ) -> Sequence[AuditRow]:
        users = {u.id: u for u in self._users.list(college_id)}
        codes = {u.id: u.code for u in self._units.list(college_id)}
        starts, ends = where.starts_at, where.ends_before
        allowed = actions_of(where.group) if where.group else None
        found: list[tuple[AuditEvent, str | None]] = []
        for event in self._audit.events:
            if event.college_id != college_id:
                continue
            if allowed is not None and event.action not in allowed:
                continue
            if where.actor is not None and not self._by(event, where.actor):
                continue
            if (starts and event.at < starts) or (ends and event.at >= ends):
                continue
            if before is not None and (event.at, event.id) >= (before.at, before.id):
                continue
            unit_code = self._unit_code(college_id, event, codes)
            if where.unit_code and (unit_code or "").casefold() != where.unit_code.casefold():
                continue
            found.append((event, unit_code))
        found.sort(key=lambda pair: (pair[0].at, pair[0].id), reverse=True)
        return [self._row(college_id, e, users, code) for e, code in found[:limit]]

    @staticmethod
    def _by(event: AuditEvent, actor: ActorFilter) -> bool:
        if actor.kind is ActorKind.USER:
            return event.actor_id == actor.user_id
        return actor_kind(event.actor_id, event.action) is actor.kind

    def _row(
        self,
        college_id: CollegeId,
        event: AuditEvent,
        users: Mapping[UserId, User],
        unit_code: str | None,
    ) -> AuditRow:
        actor = users.get(event.actor_id) if event.actor_id is not None else None
        return AuditRow(
            id=event.id,
            at=event.at,
            action=event.action,
            actor_kind=actor_kind(event.actor_id, event.action),
            actor_id=event.actor_id,
            actor_name=actor.display_name if actor else None,
            actor_role=actor.role if actor else None,
            unit_code=unit_code,
            content_code=self._content_code(college_id, event),
        )

    def _unit_code(
        self, college_id: CollegeId, event: AuditEvent, codes: Mapping[UnitId, str]
    ) -> str | None:
        named = _uuid(_text(event.after, "unit_id") or _text(event.before, "unit_id"))
        unit_id = UnitId(named) if named else None
        if unit_id is None and event.booklet_id is not None:
            try:
                unit_id = self._booklets.get(college_id, event.booklet_id).unit_id
            except NotFoundError:
                unit_id = None
        return codes.get(unit_id) if unit_id is not None else None

    def _content_code(self, college_id: CollegeId, event: AuditEvent) -> str | None:
        if event.action not in CONTENT_ACTIONS:
            return None
        kind_name = _text(event.after, "kind") or _text(event.before, "kind")
        item_id = _uuid(_text(event.after, "id") or _text(event.before, "id"))
        if kind_name is None or item_id is None:
            return None
        try:
            kind = ContentKind(kind_name)
            if kind is ContentKind.SUBJECT:
                return self._content.get(college_id, Subject, item_id).code
            if kind is ContentKind.QUESTION:
                return self._content.get(college_id, Question, item_id).code
            if kind is ContentKind.BLUEPRINT:
                return self._content.get(college_id, ExamBlueprint, item_id).exam_code or None
            if kind in QUESTION_PART_KINDS:
                part = self._content.get(college_id, _PARTS[kind], item_id)
                question_id = getattr(part, "question_id", None)
                if isinstance(question_id, UUID):
                    return self._content.get(college_id, Question, question_id).code
        except (ValueError, NotFoundError):
            return None
        return None
