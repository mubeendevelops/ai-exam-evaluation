"""``AuditLog`` on PostgreSQL (Stage H, P42; D254): the Governor's page of the college's audit
events, newest first by (time, id), keyset paged on the ``(college_id, at DESC, id DESC)``
index of migration 0025.

``before`` and ``after`` are **never selected**. Two small things are picked out of them inside
the query, and only as ids: a unit's id (``unit_id``) and, for content events, the item's kind
and id; the codes shown come from the unit and content tables. College row-level security
applies like everywhere (the explicit ``college_id`` conditions are the second line)."""

from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Connection,
    Table,
    Text,
    and_,
    case,
    cast,
    func,
    not_,
    select,
    tuple_,
)
from sqlalchemy.dialects.postgresql import distinct_on

from tarn_adapters.postgres import metadata as m
from tarn_core.domain.audit import AuditAction
from tarn_core.domain.audit_view import (
    CONTENT_ACTIONS,
    OPERATOR_ACTIONS,
    QUESTION_PART_KINDS,
    ActorKind,
    AuditCursor,
    AuditFilter,
    AuditRow,
    actions_of,
    actor_kind,
)
from tarn_core.domain.common import ContentKind
from tarn_core.domain.tenancy import Role
from tarn_core.ids import AuditEventId, CollegeId, UserId

_PART_TABLES: Mapping[ContentKind, Table] = {
    ContentKind.REFERENCE_ANSWER: m.reference_answers,
    ContentKind.RUBRIC_CRITERION: m.rubric_criteria,
    ContentKind.GLOSSARY: m.glossaries,
    ContentKind.REFERENCE_DIAGRAM: m.reference_diagrams,
    ContentKind.KEY_FILE: m.key_files,
}


def _values(actions: frozenset[AuditAction]) -> list[str]:
    return sorted(a.value for a in actions)


def _target(row: Any) -> tuple[ContentKind, UUID] | None:
    """The content item a row's event names (kind and id text out of its JSON), if both are
    well formed."""
    try:
        if row.content_kind and row.content_id:
            return ContentKind(row.content_kind), UUID(row.content_id)
    except ValueError:
        pass
    return None


class PgAuditLog:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def page(
        self,
        college_id: CollegeId,
        where: AuditFilter,
        *,
        before: AuditCursor | None,
        limit: int,
    ) -> Sequence[AuditRow]:
        a, u, b, n = m.audit_events, m.users, m.booklets, m.units
        # An event's unit: its own unit id, else its booklet's unit. Compared as text: the id
        # comes out of JSON and is never cast.
        unit_text = func.coalesce(
            a.c.after["unit_id"].astext, a.c.before["unit_id"].astext, cast(b.c.unit_id, Text)
        )
        is_content = a.c.action.in_(_values(CONTENT_ACTIONS))
        stmt = (
            select(
                a.c.id,
                a.c.at,
                a.c.action,
                a.c.actor_id,
                u.c.display_name,
                u.c.role,
                n.c.code.label("unit_code"),
                case(
                    (is_content, func.coalesce(a.c.after["kind"].astext, a.c.before["kind"].astext))
                ).label("content_kind"),
                case(
                    (is_content, func.coalesce(a.c.after["id"].astext, a.c.before["id"].astext))
                ).label("content_id"),
            )
            .select_from(
                a.outerjoin(u, and_(u.c.college_id == college_id, u.c.id == a.c.actor_id))
                .outerjoin(b, and_(b.c.college_id == college_id, b.c.id == a.c.booklet_id))
                .outerjoin(n, and_(n.c.college_id == college_id, cast(n.c.id, Text) == unit_text))
            )
            .where(a.c.college_id == college_id, *self._conditions(where))
        )
        if before is not None:
            stmt = stmt.where(tuple_(a.c.at, a.c.id) < tuple_(before.at, before.id))
        rows = self._conn.execute(stmt.order_by(a.c.at.desc(), a.c.id.desc()).limit(limit)).all()
        codes = self._content_codes(college_id, rows)
        return [
            AuditRow(
                id=AuditEventId(r.id),
                at=r.at,
                action=AuditAction(r.action),
                actor_kind=actor_kind(r.actor_id, AuditAction(r.action)),
                actor_id=UserId(r.actor_id) if r.actor_id is not None else None,
                actor_name=r.display_name,
                actor_role=Role(r.role) if r.role is not None else None,
                unit_code=r.unit_code,
                content_code=codes.get(_target(r)),
            )
            for r in rows
        ]

    @staticmethod
    def _conditions(where: AuditFilter) -> list[ColumnElement[bool]]:
        a, n = m.audit_events, m.units
        found: list[ColumnElement[bool]] = []
        if where.group is not None:
            found.append(a.c.action.in_(_values(actions_of(where.group))))
        actor = where.actor
        if actor is not None:
            if actor.kind is ActorKind.USER:
                found.append(a.c.actor_id == actor.user_id)
            else:
                operator = a.c.action.in_(_values(OPERATOR_ACTIONS))
                found.append(a.c.actor_id.is_(None))
                found.append(operator if actor.kind is ActorKind.OPERATOR else not_(operator))
        if where.unit_code:
            found.append(func.lower(n.c.code) == where.unit_code.casefold())
        if where.starts_at is not None:
            found.append(a.c.at >= where.starts_at)
        if where.ends_before is not None:
            found.append(a.c.at < where.ends_before)
        return found

    def _latest(
        self, college_id: CollegeId, table: Table, ids: set[UUID], key: str, column: str
    ) -> dict[UUID, Any]:
        """``column`` of the newest version of each of ``ids`` (``key`` is the id column)."""
        if not ids:
            return {}
        id_col, version = table.c[key], table.c.version
        rows = self._conn.execute(
            select(id_col, table.c[column])
            .where(table.c.college_id == college_id, id_col.in_(ids))
            .ext(distinct_on(id_col))
            .order_by(id_col, version.desc())
        )
        return {r[0]: r[1] for r in rows}

    def _content_codes(
        self, college_id: CollegeId, rows: Sequence[Any]
    ) -> dict[tuple[ContentKind, UUID] | None, str | None]:
        """The code of each content item the page names: a subject's, a question's, a paper's
        exam code (None when it has none) or, for a part of a question, the question's.
        Deleted items have none."""
        wanted: dict[ContentKind, set[UUID]] = {}
        for r in rows:
            target = _target(r)
            if target is not None:
                wanted.setdefault(target[0], set()).add(target[1])
        questions = set(wanted.get(ContentKind.QUESTION, set()))
        part_questions: dict[ContentKind, dict[UUID, UUID]] = {}
        for kind in QUESTION_PART_KINDS:
            found = self._latest(
                college_id, _PART_TABLES[kind], wanted.get(kind, set()), "id", "question_id"
            )
            part_questions[kind] = found
            questions.update(found.values())
        question_codes = self._latest(
            college_id, m.question_versions, questions, "question_id", "code"
        )
        subject_codes = self._latest(
            college_id, m.subjects, wanted.get(ContentKind.SUBJECT, set()), "id", "code"
        )
        paper_codes = self._latest(
            college_id,
            m.exam_blueprints,
            wanted.get(ContentKind.BLUEPRINT, set()),
            "id",
            "exam_code",
        )
        out: dict[tuple[ContentKind, UUID] | None, str | None] = {}
        for kind, ids in wanted.items():
            for item in ids:
                if kind is ContentKind.SUBJECT:
                    code = subject_codes.get(item)
                elif kind is ContentKind.QUESTION:
                    code = question_codes.get(item)
                elif kind is ContentKind.BLUEPRINT:
                    code = paper_codes.get(item) or None
                elif kind in QUESTION_PART_KINDS:
                    question = part_questions[kind].get(item)
                    code = question_codes.get(question) if question is not None else None
                else:
                    code = None
                out[(kind, item)] = code
        return out
