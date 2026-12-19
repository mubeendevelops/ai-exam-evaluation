"""PostgreSQL implementations of the repository ports (``tarn_core.ports.repositories``).

Every repository works on the connection of one ``PostgresSession``: one transaction in which
``app.college_id`` is set, so row-level security scopes every statement to that college.
Queries also filter by the ``college_id`` argument, so asking for another college returns
nothing (``NotFoundError`` / empty list) and writing another college's row is refused
(``TenantViolationError``), exactly like the in-memory adapters.

Each write runs in a savepoint: a refused write raises a domain error and leaves the
session's transaction usable."""

from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, NoReturn
from uuid import UUID, uuid4

from sqlalchemy import (
    Connection,
    Date,
    Row,
    Select,
    Table,
    and_,
    cast,
    delete,
    exists,
    func,
    or_,
    select,
)
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.exc import DBAPIError

from tarn_adapters.postgres import codec
from tarn_adapters.postgres import metadata as m
from tarn_core.domain.blueprint import (
    BlueprintKind,
    BlueprintPage,
    BlueprintQuery,
    BlueprintSummary,
    ExamBlueprint,
)
from tarn_core.domain.booklet import (
    WAITING_STATUSES,
    Answer,
    AnswerStatus,
    Booklet,
    BookletStatus,
    LineReading,
    Page,
    Region,
    RegionKind,
    RetakeReason,
    Segment,
    SegmentFlag,
    SegmentSource,
)
from tarn_core.domain.common import (
    BlobKey,
    ContentKind,
    ContentRef,
    EngineRef,
)
from tarn_core.domain.content import (
    ContentMeta,
    CriterionType,
    Difficulty,
    Glossary,
    KeyFile,
    Question,
    ReferenceAnswer,
    ReferenceDiagram,
    RubricCriterion,
    Subject,
)
from tarn_core.domain.diagram import DiagramKind, RecognitionState, StudentDiagram
from tarn_core.domain.ocr import ContentClass, ReadingScore
from tarn_core.domain.review import (
    Amendment,
    AmendmentOutcome,
    BookletLock,
    RegionEdit,
    ResultSheet,
    Review,
)
from tarn_core.domain.scoring import AnswerFlag, AnswerScore, CriterionScore, SentenceVector
from tarn_core.domain.search import StudentHit
from tarn_core.domain.student_list import AnswerTally, UnitRowQuery, UnitRows, statuses_of
from tarn_core.domain.tenancy import College, Role, Student, SubjectGrant, User
from tarn_core.domain.unit import (
    DelegationRequest,
    FrozenAnswer,
    FrozenBooklet,
    FrozenOutcome,
    FrozenSheet,
    FrozenUnit,
    RequestState,
    Unit,
    UnitState,
    UnitSubmission,
    UnitTransfer,
    UnmarkedBooklet,
    UnmarkedReason,
)
from tarn_core.errors import (
    AlreadyExistsError,
    DomainError,
    IllegalTransitionError,
    InvariantError,
    NotFoundError,
    StaleWriteError,
    TenantViolationError,
)
from tarn_core.ids import (
    AmendmentId,
    AnswerId,
    AnswerScoreId,
    BlueprintId,
    BookletId,
    CollegeId,
    CriterionId,
    DelegationRequestId,
    GlossaryId,
    KeyFileId,
    PageId,
    QuestionId,
    ReferenceAnswerId,
    ReferenceDiagramId,
    RegionEditId,
    RegionId,
    ResultSheetId,
    ReviewId,
    SegmentId,
    StudentDiagramId,
    StudentId,
    SubjectId,
    UnitId,
    UnitSubmissionId,
    UnitTransferId,
    UserId,
)
from tarn_core.ports.repositories import ContentItem, QuestionPage, QuestionPart, QuestionQuery

# SQLSTATEs translated into domain errors.
INSUFFICIENT_PRIVILEGE = "42501"  # RLS refusal or missing grant
FOREIGN_KEY_VIOLATION = "23503"
NO_DATA_FOUND = "P0002"
RESTRICT_VIOLATION = "23001"
INVARIANT_STATES = frozenset({"23505", "23514", "23502", "22P02"})  # unique, check, not null


def translate(exc: DBAPIError, what: str, refused: type[DomainError]) -> NoReturn:
    """Raise the domain error for a database error. Messages never repeat the database's
    text, which can contain row values (student data)."""
    state = getattr(exc.orig, "sqlstate", None)
    if state == INSUFFICIENT_PRIVILEGE:
        raise refused(f"{what}: refused by the database") from exc
    if state == FOREIGN_KEY_VIOLATION:
        raise NotFoundError(f"{what}: refers to a row that does not exist") from exc
    if state in INVARIANT_STATES:
        raise InvariantError(f"{what}: violates a database constraint ({state})") from exc
    raise exc


@contextmanager
def writing(
    conn: Connection, what: str, refused: type[DomainError] = TenantViolationError
) -> Iterator[None]:
    try:
        with conn.begin_nested():
            yield
    except DBAPIError as exc:
        translate(exc, what, refused)


def _check_tenant(college_id: CollegeId, row_college: CollegeId, what: str) -> None:
    if row_college != college_id:
        raise TenantViolationError(f"{what} of another college written through {college_id}")


def _upsert(conn: Connection, table: Table, values: Mapping[str, object]) -> None:
    """Insert, or update every column except the key and ``college_id``. Updating a row that
    belongs to another college fails row-level security."""
    stmt = insert(table).values(**values)
    updates = {k: stmt.excluded[k] for k in values if k not in {"id", "college_id"}}
    conn.execute(stmt.on_conflict_do_update(index_elements=["id"], set_=updates))


def _like_escape(value: str) -> str:
    """A LIKE pattern that matches ``value`` literally (escape character ``\\``)."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _one(row: Row[Any] | None, what: str) -> Row[Any]:
    if row is None:
        raise NotFoundError(what)
    return row


# --- college content (D165) -------------------------------------------------------------------


def _meta_values(meta: ContentMeta) -> dict[str, object]:
    return {"version": meta.version, "created_by": meta.created_by, "college_id": meta.college_id}


def _meta(row: Row[Any]) -> ContentMeta:
    return ContentMeta(
        version=row.version,
        college_id=CollegeId(row.college_id),
        created_by=UserId(row.created_by),
    )


@dataclass(frozen=True, slots=True)
class _Kind:
    """How one kind of versioned content (other than questions) maps onto its table."""

    table: Table
    encode: Callable[[Any], dict[str, object]]
    decode: Callable[[Row[Any]], ContentItem]


def _subject_values(s: Subject) -> dict[str, object]:
    return {"id": s.id, "code": s.code, "name": s.name, "retired": s.retired}


def _subject(r: Row[Any]) -> Subject:
    return Subject(id=SubjectId(r.id), meta=_meta(r), code=r.code, name=r.name, retired=r.retired)


def _answer_key_values(a: ReferenceAnswer) -> dict[str, object]:
    return {
        "id": a.id,
        "question_id": a.question_id,
        "text": a.text,
        "synthetic": a.synthetic,
        "guidance_only": a.guidance_only,
        "retired": a.retired,
    }


def _answer_key(r: Row[Any]) -> ReferenceAnswer:
    return ReferenceAnswer(
        id=ReferenceAnswerId(r.id),
        meta=_meta(r),
        question_id=QuestionId(r.question_id),
        text=r.text,
        synthetic=r.synthetic,
        guidance_only=r.guidance_only,
        retired=r.retired,
    )


def _criterion_values(c: RubricCriterion) -> dict[str, object]:
    return {
        "id": c.id,
        "question_id": c.question_id,
        "label": c.label,
        "type": c.type.value,
        "weight": c.weight,
        "params": codec.params_to_json(c.params),
        "retired": c.retired,
    }


def _criterion(r: Row[Any]) -> RubricCriterion:
    kind = CriterionType(r.type)
    return RubricCriterion(
        id=CriterionId(r.id),
        meta=_meta(r),
        question_id=QuestionId(r.question_id),
        label=r.label,
        type=kind,
        weight=r.weight,
        params=codec.params_from_json(kind, r.params),
        retired=r.retired,
    )


def _glossary_values(g: Glossary) -> dict[str, object]:
    return {
        "id": g.id,
        "question_id": g.question_id,
        "teacher_terms": list(g.teacher_terms),
        "reference_labels": list(g.reference_labels),
        "off_target_terms": list(g.off_target_terms),
    }


def _glossary(r: Row[Any]) -> Glossary:
    return Glossary(
        id=GlossaryId(r.id),
        meta=_meta(r),
        question_id=QuestionId(r.question_id),
        teacher_terms=tuple(r.teacher_terms),
        reference_labels=tuple(r.reference_labels),
        off_target_terms=tuple(r.off_target_terms),
    )


def _diagram_values(d: ReferenceDiagram) -> dict[str, object]:
    return {
        "id": d.id,
        "question_id": d.question_id,
        "png_key": d.png.value,
        "graph": codec.graph_to_json(d.graph),
        "kind": d.kind.value,
        "recognition": d.recognition.value,
    }


def _diagram(r: Row[Any]) -> ReferenceDiagram:
    return ReferenceDiagram(
        id=ReferenceDiagramId(r.id),
        meta=_meta(r),
        question_id=QuestionId(r.question_id),
        png=BlobKey(r.png_key),
        graph=codec.graph_from_json(r.graph),
        kind=DiagramKind(r.kind),
        recognition=RecognitionState(r.recognition),
    )


def _key_file_values(f: KeyFile) -> dict[str, object]:
    return {
        "id": f.id,
        "question_id": f.question_id,
        "name": f.name,
        "media_type": f.media_type,
        "size_bytes": f.size_bytes,
        "sha256": f.sha256,
        "blob_key": f.blob.value,
        "keywords": list(f.keywords),
        "no_student_data_confirmed": f.no_student_data_confirmed,
    }


def _key_file(r: Row[Any]) -> KeyFile:
    return KeyFile(
        id=KeyFileId(r.id),
        meta=_meta(r),
        question_id=QuestionId(r.question_id),
        name=r.name,
        media_type=r.media_type,
        size_bytes=r.size_bytes,
        sha256=r.sha256,
        blob=BlobKey(r.blob_key),
        keywords=tuple(r.keywords),
        no_student_data_confirmed=r.no_student_data_confirmed,
    )


def _blueprint_values(b: ExamBlueprint) -> dict[str, object]:
    return {
        "id": b.id,
        "subject_id": b.subject_id,
        "title": b.title,
        "course_code": b.course_code,
        "exam_code": b.exam_code,
        "duration_minutes": b.duration_minutes,
        "total_marks": b.total_marks,
        "mark_step": b.mark_step,
        "sections": codec.sections_to_json(b.sections),
        "kind": b.kind.value,
        "target_batch": b.target_batch,
        "weightage_note": b.weightage_note,
        "description": b.description,
        "descriptor": b.descriptor,
        "from_schema": b.from_schema,
        # the service stamps the save time; the column's default covers callers that do not
        **({} if b.saved_at is None else {"created_at": b.saved_at}),
    }


def _blueprint(r: Row[Any]) -> ExamBlueprint:
    return ExamBlueprint(
        id=BlueprintId(r.id),
        meta=_meta(r),
        subject_id=SubjectId(r.subject_id),
        title=r.title,
        course_code=r.course_code,
        exam_code=r.exam_code,
        duration_minutes=r.duration_minutes,
        total_marks=r.total_marks,
        mark_step=r.mark_step,
        sections=codec.sections_from_json(r.sections),
        kind=BlueprintKind(r.kind),
        target_batch=r.target_batch,
        weightage_note=r.weightage_note,
        description=r.description,
        descriptor=r.descriptor,
        from_schema=None if r.from_schema is None else BlueprintId(r.from_schema),
        saved_at=r.created_at,
    )


_KINDS: dict[type, _Kind] = {
    Subject: _Kind(m.subjects, _subject_values, _subject),
    ReferenceAnswer: _Kind(m.reference_answers, _answer_key_values, _answer_key),
    RubricCriterion: _Kind(m.rubric_criteria, _criterion_values, _criterion),
    Glossary: _Kind(m.glossaries, _glossary_values, _glossary),
    ReferenceDiagram: _Kind(m.reference_diagrams, _diagram_values, _diagram),
    KeyFile: _Kind(m.key_files, _key_file_values, _key_file),
    ExamBlueprint: _Kind(m.exam_blueprints, _blueprint_values, _blueprint),
}

_QUESTION_FROM = m.question_versions.join(
    m.questions, m.questions.c.id == m.question_versions.c.question_id
)
_QUESTION_COLUMNS = (
    m.question_versions,
    m.questions.c.subject_id,
)


def _question(r: Row[Any]) -> Question:
    return Question(
        id=QuestionId(r.question_id),
        meta=_meta(r),
        subject_id=SubjectId(r.subject_id),
        code=r.code,
        text=r.text,
        max_marks=r.max_marks,
        difficulty=Difficulty(r.difficulty),
        category=r.category,
    )


class PgContentRepository:
    """A college's versioned content (D165). Every query names the college as well as
    row-level security filtering on it, so another college's item is never found
    (``NotFoundError``) and never written (``TenantViolationError``)."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def _query(self, college_id: CollegeId, kind: type) -> tuple[Select[Any], Any, Any]:
        """Rows of ``kind`` in the college, its version column and its decoder."""
        if kind is Question:
            qv = m.question_versions
            stmt = select(*_QUESTION_COLUMNS).select_from(_QUESTION_FROM)
            return stmt.where(qv.c.college_id == college_id), qv.c.version, _question
        spec = _KINDS[kind]
        stmt = select(spec.table).where(spec.table.c.college_id == college_id)
        return stmt, spec.table.c.version, spec.decode

    @staticmethod
    def _key(kind: type) -> Any:
        return m.question_versions.c.question_id if kind is Question else _KINDS[kind].table.c.id

    def get[T: ContentItem](
        self, college_id: CollegeId, kind: type[T], item_id: UUID, version: int | None = None
    ) -> T:
        stmt, vcol, decode = self._query(college_id, kind)
        stmt = stmt.where(self._key(kind) == item_id)
        stmt = stmt.where(vcol == version) if version is not None else stmt
        row = self._conn.execute(stmt.order_by(vcol.desc()).limit(1)).first()
        item = decode(_one(row, f"{kind.__name__} {item_id} v{version}"))
        if not isinstance(item, kind):  # cannot happen: decoded from its own table
            raise NotFoundError(f"{kind.__name__} {item_id}")
        return item

    def versions[T: ContentItem](
        self, college_id: CollegeId, kind: type[T], item_id: UUID
    ) -> Sequence[T]:
        stmt, vcol, decode = self._query(college_id, kind)
        rows = self._conn.execute(stmt.where(self._key(kind) == item_id).order_by(vcol))
        return [i for i in (decode(r) for r in rows) if isinstance(i, kind)]

    def latest[T: ContentItem](self, college_id: CollegeId, kind: type[T]) -> Sequence[T]:
        stmt, vcol, decode = self._query(college_id, kind)
        key = self._key(kind)
        rows = self._conn.execute(stmt.ext(distinct_on(key)).order_by(key, vcol.desc()))
        return [i for i in (decode(r) for r in rows) if isinstance(i, kind)]

    def for_question[T: QuestionPart](
        self, college_id: CollegeId, kind: type[T], question_id: QuestionId
    ) -> Sequence[T]:
        spec = _KINDS[kind]
        rows = self._conn.execute(
            select(spec.table)
            .where(spec.table.c.college_id == college_id, spec.table.c.question_id == question_id)
            .order_by(spec.table.c.seq)
        )
        latest: dict[UUID, Row[Any]] = {}
        for row in rows:  # oldest first: a later version replaces, first appearance keeps order
            latest[row.id] = row
        items = [spec.decode(r) for r in latest.values()]
        return [i for i in items if isinstance(i, kind) and not getattr(i, "retired", False)]

    @staticmethod
    def _newest_questions(college_id: CollegeId) -> Any:
        qv = m.question_versions
        newest_q = (
            select(qv.c.question_id, func.max(qv.c.version).label("v"))
            .where(qv.c.college_id == college_id)
            .group_by(qv.c.question_id)
            .subquery()
        )
        return _QUESTION_FROM.join(
            newest_q, and_(qv.c.question_id == newest_q.c.question_id, qv.c.version == newest_q.c.v)
        )

    def search_questions(
        self, college_id: CollegeId, query: QuestionQuery, *, limit: int, offset: int = 0
    ) -> QuestionPage:
        qv, q = m.question_versions, m.questions
        source = self._newest_questions(college_id)
        conditions = [qv.c.college_id == college_id]
        if query.subject_id is not None:
            conditions.append(q.c.subject_id == query.subject_id)
        if query.subject_ids is not None:
            conditions.append(q.c.subject_id.in_(sorted(query.subject_ids)))
        if query.difficulty is not None:
            conditions.append(qv.c.difficulty == query.difficulty.value)
        if query.topic:
            conditions.append(func.lower(qv.c.category) == query.topic.casefold())
        if query.code:
            conditions.append(
                func.lower(qv.c.code) == query.code.casefold()
                if query.exact_code
                else qv.c.code.icontains(query.code, autoescape=True)
            )
        if query.keyword:
            ra, ra2 = m.reference_answers, m.reference_answers.alias("newer")
            live_answer = exists().where(
                ra.c.college_id == college_id,
                ra.c.question_id == q.c.id,
                ra.c.text.icontains(query.keyword, autoescape=True),
                ~ra.c.retired,
                ~exists().where(ra2.c.id == ra.c.id, ra2.c.version > ra.c.version),
            )
            conditions.append(
                or_(
                    qv.c.text.icontains(query.keyword, autoescape=True),
                    qv.c.code.icontains(query.keyword, autoescape=True),
                    qv.c.category.icontains(query.keyword, autoescape=True),
                    live_answer,
                )
            )
        total = self._conn.execute(
            select(func.count()).select_from(source).where(*conditions)
        ).scalar_one()
        rows = self._conn.execute(
            select(*_QUESTION_COLUMNS)
            .select_from(source)
            .where(*conditions)
            .order_by(func.lower(qv.c.code), qv.c.question_id)
            .limit(limit)
            .offset(offset)
        )
        return QuestionPage(items=tuple(_question(r) for r in rows), total=total)

    def topics(
        self,
        college_id: CollegeId,
        subject_id: SubjectId | None = None,
        *,
        subject_ids: frozenset[SubjectId] | None = None,
    ) -> Sequence[str]:
        qv, q = m.question_versions, m.questions
        stmt = (
            select(qv.c.category)
            .select_from(self._newest_questions(college_id))
            .where(qv.c.college_id == college_id, func.btrim(qv.c.category) != "")
        )
        if subject_id is not None:
            stmt = stmt.where(q.c.subject_id == subject_id)
        if subject_ids is not None:
            stmt = stmt.where(q.c.subject_id.in_(sorted(subject_ids)))
        found: dict[str, str] = {}
        for (category,) in self._conn.execute(stmt):
            found.setdefault(category.casefold(), category)
        return sorted(found.values(), key=str.casefold)

    def key_counts(
        self, college_id: CollegeId, question_ids: Sequence[QuestionId]
    ) -> Mapping[QuestionId, int]:
        counts: dict[QuestionId, int] = dict.fromkeys(question_ids, 0)
        if not question_ids:
            return counts
        for table in (m.reference_answers, m.key_files):
            newest = (
                select(table.c.id, func.max(table.c.version).label("v"))
                .where(table.c.college_id == college_id, table.c.question_id.in_(question_ids))
                .group_by(table.c.id)
                .subquery()
            )
            live = [table.c.question_id, func.count().label("n")]
            stmt = select(*live).select_from(
                table.join(newest, and_(table.c.id == newest.c.id, table.c.version == newest.c.v))
            )
            if table is m.reference_answers:
                stmt = stmt.where(~table.c.retired)
            for question_id, n in self._conn.execute(stmt.group_by(table.c.question_id)):
                counts[QuestionId(question_id)] += n
        return counts

    def save(self, college_id: CollegeId, item: ContentItem) -> None:
        what = f"{type(item).__name__} {item.id} v{item.meta.version}"
        _check_tenant(college_id, item.meta.college_id, what)
        with writing(self._conn, what):
            if isinstance(item, Question):
                if item.meta.version == 1:  # the identity row others reference by id (D30)
                    identity = _meta_values(item.meta)
                    del identity["version"]
                    self._conn.execute(
                        insert(m.questions).values(
                            id=item.id, subject_id=item.subject_id, **identity
                        )
                    )
                self._conn.execute(
                    insert(m.question_versions).values(
                        question_id=item.id,
                        code=item.code,
                        text=item.text,
                        max_marks=item.max_marks,
                        category=item.category,
                        difficulty=item.difficulty.value,
                        **_meta_values(item.meta),
                    )
                )
                return
            spec = _KINDS[type(item)]
            self._conn.execute(
                insert(spec.table).values(**spec.encode(item), **_meta_values(item.meta))
            )

    # --- deletion (P28, 0016): through the database functions that enforce D166 -------------

    def question_parts(
        self, college_id: CollegeId, question_id: QuestionId
    ) -> Sequence[QuestionPart]:
        out: list[QuestionPart] = []
        for kind in (ReferenceAnswer, RubricCriterion, Glossary, ReferenceDiagram, KeyFile):
            spec = _KINDS[kind]
            rows = self._conn.execute(
                select(spec.table)
                .where(
                    spec.table.c.college_id == college_id, spec.table.c.question_id == question_id
                )
                .order_by(spec.table.c.seq)
            )
            out.extend(i for i in (spec.decode(r) for r in rows) if isinstance(i, kind))
        return out

    def delete_question(self, college_id: CollegeId, question_id: QuestionId) -> int:
        return self._delete("tarn_delete_question", question_id, f"question {question_id}")

    # --- blueprint lists (P33): newest versions, read without their sections ---------------

    def _newest_blueprints(self, college_id: CollegeId) -> Any:
        b = m.exam_blueprints
        return (
            select(b)
            .where(b.c.college_id == college_id)
            .ext(distinct_on(b.c.id))
            .order_by(b.c.id, b.c.version.desc())
            .subquery("newest")
        )

    def _summary_select(self, college_id: CollegeId, query: BlueprintQuery) -> Select[Any] | None:
        """The newest version of each matching blueprint as summary columns; None when the
        query cannot match (no subject in reach)."""
        newest = self._newest_blueprints(college_id)
        papers = self._newest_blueprints(college_id).alias("papers")
        b = m.exam_blueprints
        used_in = (
            select(func.count())
            .select_from(papers)
            .where(papers.c.kind == BlueprintKind.PAPER.value, papers.c.from_schema == newest.c.id)
            .scalar_subquery()
        )
        first_saved = (
            select(func.min(b.c.created_at))
            .where(b.c.college_id == college_id, b.c.id == newest.c.id)
            .scalar_subquery()
        )
        stmt = select(
            newest.c.id,
            newest.c.version,
            newest.c.kind,
            newest.c.subject_id,
            newest.c.title,
            newest.c.course_code,
            newest.c.exam_code,
            newest.c.target_batch,
            newest.c.weightage_note,
            newest.c.description,
            newest.c.descriptor,
            newest.c.from_schema,
            newest.c.total_marks,
            newest.c.duration_minutes,
            func.jsonb_array_length(newest.c.sections).label("section_count"),
            newest.c.created_at,
            first_saved.label("first_saved"),
            used_in.label("used_in"),
        )
        if query.kind is not None:
            stmt = stmt.where(newest.c.kind == query.kind.value)
        if query.subject_ids is not None:
            if not query.subject_ids:
                return None
            stmt = stmt.where(newest.c.subject_id.in_(sorted(query.subject_ids)))
        if query.title:
            stmt = stmt.where(newest.c.title.icontains(query.title, autoescape=True))
        if query.target_batch:
            stmt = stmt.where(func.lower(newest.c.target_batch) == query.target_batch.lower())
        if query.search:
            stmt = stmt.where(
                or_(
                    newest.c.title.icontains(query.search, autoescape=True),
                    newest.c.descriptor.icontains(query.search, autoescape=True),
                    newest.c.exam_code.icontains(query.search, autoescape=True),
                )
            )
        if query.descriptor:
            stmt = stmt.where(func.lower(newest.c.descriptor) == query.descriptor.lower())
        if query.created_on is not None:
            stmt = stmt.where(cast(func.timezone("UTC", first_saved), Date) == query.created_on)
        return stmt

    @staticmethod
    def _summary(r: Row[Any]) -> BlueprintSummary:
        return BlueprintSummary(
            id=BlueprintId(r.id),
            version=r.version,
            kind=BlueprintKind(r.kind),
            subject_id=SubjectId(r.subject_id),
            title=r.title,
            course_code=r.course_code,
            exam_code=r.exam_code,
            target_batch=r.target_batch,
            weightage_note=r.weightage_note,
            description=r.description,
            descriptor=r.descriptor,
            from_schema=None if r.from_schema is None else BlueprintId(r.from_schema),
            total_marks=r.total_marks,
            section_count=r.section_count,
            saved_at=r.created_at,
            used_in=r.used_in,
            created_at=r.first_saved,
            duration_minutes=r.duration_minutes,
        )

    def blueprint_summaries(
        self, college_id: CollegeId, query: BlueprintQuery
    ) -> Sequence[BlueprintSummary]:
        stmt = self._summary_select(college_id, query)
        if stmt is None:
            return []
        return [self._summary(r) for r in self._conn.execute(stmt)]

    def blueprint_page(
        self, college_id: CollegeId, query: BlueprintQuery, *, limit: int, offset: int = 0
    ) -> BlueprintPage:
        stmt = self._summary_select(college_id, query)
        if stmt is None:
            return BlueprintPage(items=(), total=0)
        found = stmt.subquery("found")
        page = (
            select(found, func.count().over().label("matching"))
            .order_by(found.c.created_at.desc(), func.lower(found.c.title), found.c.id)
            .limit(limit)
            .offset(offset)
        )
        rows = list(self._conn.execute(page))
        if rows:
            total = int(rows[0].matching)
        else:  # past the last page: count on its own
            total = int(self._conn.execute(select(func.count()).select_from(found)).scalar_one())
        return BlueprintPage(items=tuple(self._summary(r) for r in rows), total=total)

    def target_batches(
        self,
        college_id: CollegeId,
        kind: BlueprintKind,
        *,
        subject_ids: frozenset[SubjectId] | None = None,
    ) -> Sequence[str]:
        return self._header_values(college_id, kind, "target_batch", subject_ids)

    def descriptors(
        self,
        college_id: CollegeId,
        kind: BlueprintKind,
        *,
        subject_ids: frozenset[SubjectId] | None = None,
    ) -> Sequence[str]:
        return self._header_values(college_id, kind, "descriptor", subject_ids)

    def hold_blueprint(
        self, college_id: CollegeId, blueprint_id: BlueprintId, *, exclusive: bool
    ) -> None:
        """A transaction-level advisory lock on the blueprint (F20, D245): exclusive for a
        new version, shared for a booklet pinning one. Released at commit or rollback. The
        key is a hash of the id, so two blueprints may rarely share it (they then wait for
        each other; nothing is wrong, only slower)."""
        key = func.hashtextextended(f"blueprint:{blueprint_id}", 0)
        lock = func.pg_advisory_xact_lock if exclusive else func.pg_advisory_xact_lock_shared
        self._conn.execute(select(lock(key)))

    def _header_values(
        self,
        college_id: CollegeId,
        kind: BlueprintKind,
        name: str,
        subject_ids: frozenset[SubjectId] | None,
    ) -> Sequence[str]:
        if subject_ids is not None and not subject_ids:
            return []
        newest = self._newest_blueprints(college_id)
        column = newest.c[name]
        stmt = select(column).where(newest.c.kind == kind.value, column != "")
        if subject_ids is not None:
            stmt = stmt.where(newest.c.subject_id.in_(sorted(subject_ids)))
        found = {str(r[0]) for r in self._conn.execute(stmt)}
        return sorted(found, key=lambda t: (t.lower(), t))

    def delete_blueprint(self, college_id: CollegeId, blueprint_id: BlueprintId) -> int:
        return self._delete("tarn_delete_paper", blueprint_id, f"blueprint {blueprint_id}")

    def _delete(self, function: str, item_id: UUID, what: str) -> int:
        try:
            with self._conn.begin_nested():
                stmt = select(getattr(func, function)(item_id))
                return int(self._conn.execute(stmt).scalar_one())
        except DBAPIError as exc:
            state = getattr(exc.orig, "sqlstate", None)
            if state == NO_DATA_FOUND:
                raise NotFoundError(what) from exc
            if state == RESTRICT_VIOLATION:
                raise IllegalTransitionError(f"{what}: still in use") from exc
            translate(exc, what, TenantViolationError)


# --- tenants ----------------------------------------------------------------------------------


class PgCollegeRepository:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def get(self, college_id: CollegeId) -> College:
        row = self._conn.execute(select(m.colleges).where(m.colleges.c.id == college_id)).first()
        r = _one(row, f"college {college_id}")
        return College(
            id=CollegeId(r.id),
            name=r.name,
            code=r.code,
            llm_scoring=r.llm_scoring,
            pass_percent=r.pass_percent,
        )

    def names(self, college_ids: Sequence[CollegeId]) -> Mapping[CollegeId, str]:
        if not college_ids:
            return {}
        rows = self._conn.execute(
            select(m.college_directory).where(m.college_directory.c.id.in_(college_ids))
        )
        return {CollegeId(r.id): r.name for r in rows}

    def save(self, college: College) -> None:
        with writing(self._conn, f"college {college.id}"):
            _upsert(
                self._conn,
                m.colleges,
                {
                    "id": college.id,
                    "name": college.name,
                    "code": college.code,
                    "llm_scoring": college.llm_scoring,
                    "pass_percent": college.pass_percent,
                },
            )
            _upsert(
                self._conn,
                m.college_directory,
                {"id": college.id, "name": college.name},
            )


def _user(r: Row[Any]) -> User:
    return User(
        id=UserId(r.id),
        college_id=CollegeId(r.college_id),
        display_name=r.display_name,
        email=r.email,
        role=Role(r.role),
        active=r.active,
        removed_at=r.removed_at,
        employee_id=r.employee_id,
        department=r.department,
    )


class PgUserRepository:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def get(self, college_id: CollegeId, user_id: UserId) -> User:
        t = m.users
        row = self._conn.execute(
            select(t).where(t.c.id == user_id, t.c.college_id == college_id)
        ).first()
        return _user(_one(row, f"user {user_id}"))

    def list(self, college_id: CollegeId) -> Sequence[User]:
        t = m.users
        rows = self._conn.execute(select(t).where(t.c.college_id == college_id).order_by(t.c.seq))
        return [_user(r) for r in rows]

    def save(self, college_id: CollegeId, user: User) -> None:
        _check_tenant(college_id, user.college_id, "user")
        with writing(self._conn, f"user {user.id}"):
            _upsert(
                self._conn,
                m.users,
                {
                    "id": user.id,
                    "college_id": user.college_id,
                    "display_name": user.display_name,
                    "email": user.email,
                    "role": user.role.value,
                    "active": user.active,
                    "removed_at": user.removed_at,
                    "employee_id": user.employee_id,
                    "department": user.department,
                },
            )


class PgEntitlementRepository:
    """``sme_subjects`` (0013): composite keys tie each grant to a user and a subject of the
    same college; RLS keeps the rows in the session's college."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def subjects_of(self, college_id: CollegeId, user_id: UserId) -> frozenset[SubjectId]:
        t = m.sme_subjects
        rows = self._conn.execute(
            select(t.c.subject_id).where(t.c.college_id == college_id, t.c.user_id == user_id)
        )
        return frozenset(SubjectId(r.subject_id) for r in rows)

    def grants(self, college_id: CollegeId) -> Sequence[SubjectGrant]:
        t = m.sme_subjects
        rows = self._conn.execute(select(t).where(t.c.college_id == college_id).order_by(t.c.seq))
        return [
            SubjectGrant(
                college_id=CollegeId(r.college_id),
                user_id=UserId(r.user_id),
                subject_id=SubjectId(r.subject_id),
                granted_by=None if r.granted_by is None else UserId(r.granted_by),
                granted_at=r.granted_at,
            )
            for r in rows
        ]

    def grant(self, college_id: CollegeId, grant: SubjectGrant) -> None:
        _check_tenant(college_id, grant.college_id, "subject grant")
        stmt = insert(m.sme_subjects).values(
            college_id=grant.college_id,
            user_id=grant.user_id,
            subject_id=grant.subject_id,
            granted_by=grant.granted_by,
            granted_at=grant.granted_at,
        )
        with writing(self._conn, f"subject grant {grant.subject_id}"):
            self._conn.execute(stmt.on_conflict_do_nothing())

    def revoke(self, college_id: CollegeId, user_id: UserId, subject_id: SubjectId) -> None:
        t = m.sme_subjects
        with writing(self._conn, f"subject grant {subject_id}"):
            self._conn.execute(
                delete(t).where(
                    t.c.college_id == college_id,
                    t.c.user_id == user_id,
                    t.c.subject_id == subject_id,
                )
            )


def _student(r: Row[Any]) -> Student:
    return Student(
        id=StudentId(r.id),
        college_id=CollegeId(r.college_id),
        name=r.name,
        usn=r.usn,
        class_section=r.class_section,
    )


class PgStudentRepository:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def get(self, college_id: CollegeId, student_id: StudentId) -> Student:
        t = m.students
        row = self._conn.execute(
            select(t).where(t.c.id == student_id, t.c.college_id == college_id)
        ).first()
        return _student(_one(row, f"student {student_id}"))

    def list(self, college_id: CollegeId) -> Sequence[Student]:
        t = m.students
        rows = self._conn.execute(select(t).where(t.c.college_id == college_id).order_by(t.c.seq))
        return [_student(r) for r in rows]

    def find_by_usn(self, college_id: CollegeId, usn: str) -> Student | None:
        t = m.students
        row = self._conn.execute(
            select(t).where(t.c.college_id == college_id, t.c.usn == usn)
        ).first()
        return None if row is None else _student(row)

    def search(self, college_id: CollegeId, query: str, limit: int) -> Sequence[Student]:
        t = m.students
        q = query.strip().lower()
        stmt = select(t).where(t.c.college_id == college_id)
        if q:
            usn_prefix = _like_escape("".join(q.split()).upper()) + "%"
            name_part = "%" + _like_escape(q) + "%"
            stmt = stmt.where(
                or_(
                    t.c.usn.like(usn_prefix, escape="\\"),
                    func.lower(t.c.name).like(name_part, escape="\\"),
                )
            )
        rows = self._conn.execute(stmt.order_by(func.lower(t.c.name), t.c.usn).limit(limit))
        return [_student(r) for r in rows]

    def save(self, college_id: CollegeId, student: Student) -> None:
        _check_tenant(college_id, student.college_id, "student")
        with writing(self._conn, f"student {student.id}"):
            _upsert(
                self._conn,
                m.students,
                {
                    "id": student.id,
                    "college_id": student.college_id,
                    "name": student.name,
                    "usn": student.usn,
                    "class_section": student.class_section,
                },
            )


# --- units of work (P26) -------------------------------------------------------------------------


def _unit(r: Row[Any]) -> Unit:
    return Unit(
        id=UnitId(r.id),
        college_id=CollegeId(r.college_id),
        code=r.code,
        paper_id=BlueprintId(r.paper_id),
        subject_id=SubjectId(r.subject_id),
        year=r.year,
        owner_id=UserId(r.owner_id),
        due_date=r.due_date,
        created_by=None if r.created_by is None else UserId(r.created_by),
        created_at=r.created_at,
        state=UnitState(r.state),
        version=r.version,
    )


class PgUnitRepository:
    """``units`` (0014): college RLS, composite keys to the paper, subject and users."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def get(self, college_id: CollegeId, unit_id: UnitId) -> Unit:
        t = m.units
        row = self._conn.execute(
            select(t).where(t.c.college_id == college_id, t.c.id == unit_id)
        ).first()
        return _unit(_one(row, f"unit {unit_id}"))

    def list(
        self,
        college_id: CollegeId,
        *,
        subject_id: SubjectId | None = None,
        owner_id: UserId | None = None,
        state: UnitState | None = None,
    ) -> Sequence[Unit]:
        t = m.units
        stmt = select(t).where(t.c.college_id == college_id)
        if subject_id is not None:
            stmt = stmt.where(t.c.subject_id == subject_id)
        if owner_id is not None:
            stmt = stmt.where(t.c.owner_id == owner_id)
        if state is not None:
            stmt = stmt.where(t.c.state == state.value)
        return [_unit(r) for r in self._conn.execute(stmt.order_by(t.c.seq))]

    def find(self, college_id: CollegeId, paper_id: BlueprintId, year: str) -> Unit | None:
        t = m.units
        row = self._conn.execute(
            select(t).where(
                t.c.college_id == college_id,
                t.c.paper_id == paper_id,
                func.lower(t.c.year) == year.lower(),
            )
        ).first()
        return None if row is None else _unit(row)

    def count(self, college_id: CollegeId) -> int:
        t = m.units
        stmt = select(func.count()).select_from(t).where(t.c.college_id == college_id)
        return int(self._conn.execute(stmt).scalar_one())

    def save(self, college_id: CollegeId, unit: Unit) -> None:
        _check_tenant(college_id, unit.college_id, "unit")
        t = m.units
        values = {
            "code": unit.code,
            "paper_id": unit.paper_id,
            "subject_id": unit.subject_id,
            "year": unit.year,
            "owner_id": unit.owner_id,
            "due_date": unit.due_date,
            "state": unit.state.value,
            "created_by": unit.created_by,
            "created_at": unit.created_at,
            "version": unit.version,
        }
        try:
            with self._conn.begin_nested():
                exists_now = self._conn.execute(
                    select(t.c.version)
                    .where(t.c.college_id == college_id, t.c.id == unit.id)
                    .with_for_update()
                ).first()
                if exists_now is None:
                    self._conn.execute(
                        insert(t).values(college_id=unit.college_id, id=unit.id, **values)
                    )
                elif unit.version != exists_now.version + 1:
                    raise StaleWriteError(f"unit {unit.code} was changed by someone else")
                else:
                    self._conn.execute(
                        t.update()
                        .where(t.c.college_id == college_id, t.c.id == unit.id)
                        .values(**values)
                    )
        except DBAPIError as exc:
            if getattr(exc.orig, "sqlstate", None) == "23505":
                raise AlreadyExistsError(
                    "a unit with this code, or for this paper and year, exists already"
                ) from exc
            translate(exc, f"unit {unit.id}", TenantViolationError)

    # --- transfers and the delegation inbox (P27, 0015) -------------------------------------

    def save_transfer(self, college_id: CollegeId, transfer: UnitTransfer) -> None:
        _check_tenant(college_id, transfer.college_id, "unit transfer")
        with writing(self._conn, f"unit transfer {transfer.id}"):
            self._conn.execute(
                insert(m.unit_transfers).values(
                    college_id=transfer.college_id,
                    id=transfer.id,
                    unit_id=transfer.unit_id,
                    from_owner=transfer.from_owner,
                    to_owner=transfer.to_owner,
                    reason=transfer.reason,
                    by_user=transfer.by,
                    at=transfer.at,
                    request_id=transfer.request_id,
                )
            )

    def transfers(self, college_id: CollegeId, unit_id: UnitId) -> Sequence[UnitTransfer]:
        t = m.unit_transfers
        rows = self._conn.execute(
            select(t).where(t.c.college_id == college_id, t.c.unit_id == unit_id).order_by(t.c.seq)
        )
        return [
            UnitTransfer(
                id=UnitTransferId(r.id),
                college_id=CollegeId(r.college_id),
                unit_id=UnitId(r.unit_id),
                from_owner=UserId(r.from_owner),
                to_owner=UserId(r.to_owner),
                reason=r.reason,
                by=UserId(r.by_user),
                at=r.at,
                request_id=None if r.request_id is None else DelegationRequestId(r.request_id),
            )
            for r in rows
        ]

    def get_request(
        self, college_id: CollegeId, request_id: DelegationRequestId
    ) -> DelegationRequest:
        t = m.delegation_requests
        row = self._conn.execute(
            select(t).where(t.c.college_id == college_id, t.c.id == request_id)
        ).first()
        return _request(_one(row, f"delegation request {request_id}"))

    def requests(
        self,
        college_id: CollegeId,
        *,
        requested_by: UserId | None = None,
        state: RequestState | None = None,
    ) -> Sequence[DelegationRequest]:
        t = m.delegation_requests
        stmt = select(t).where(t.c.college_id == college_id)
        if requested_by is not None:
            stmt = stmt.where(t.c.requested_by == requested_by)
        if state is not None:
            stmt = stmt.where(t.c.state == state.value)
        return [_request(r) for r in self._conn.execute(stmt.order_by(t.c.seq))]

    def pending_request(self, college_id: CollegeId, unit_id: UnitId) -> DelegationRequest | None:
        t = m.delegation_requests
        row = self._conn.execute(
            select(t).where(
                t.c.college_id == college_id,
                t.c.unit_id == unit_id,
                t.c.state == RequestState.PENDING.value,
            )
        ).first()
        return None if row is None else _request(row)

    def save_request(self, college_id: CollegeId, request: DelegationRequest) -> None:
        _check_tenant(college_id, request.college_id, "delegation request")
        t = m.delegation_requests
        closing = {
            "state": request.state.value,
            "closed_by": request.closed_by,
            "closed_at": request.closed_at,
            "note": request.note,
        }
        try:
            with self._conn.begin_nested():
                stored = self._conn.execute(
                    select(t.c.state)
                    .where(t.c.college_id == college_id, t.c.id == request.id)
                    .with_for_update()
                ).first()
                if stored is None:
                    self._conn.execute(
                        insert(t).values(
                            college_id=request.college_id,
                            id=request.id,
                            unit_id=request.unit_id,
                            requested_by=request.requested_by,
                            reason=request.reason,
                            requested_at=request.requested_at,
                            suggested_to=request.suggested_to,
                            **closing,
                        )
                    )
                elif stored.state != RequestState.PENDING.value:
                    raise StaleWriteError("the request is closed already")
                else:
                    self._conn.execute(
                        t.update()
                        .where(t.c.college_id == college_id, t.c.id == request.id)
                        .values(**closing)
                    )
        except DBAPIError as exc:
            if getattr(exc.orig, "sqlstate", None) == "23505":
                raise AlreadyExistsError("a request for this unit is waiting already") from exc
            translate(exc, f"delegation request {request.id}", TenantViolationError)

    # --- submission, return, freeze (P28, 0016) ---------------------------------------------

    def save_submission(self, college_id: CollegeId, submission: UnitSubmission) -> None:
        _check_tenant(college_id, submission.college_id, "unit submission")
        t, u = m.unit_submissions, m.unmarked_booklets
        what = f"unit submission {submission.id}"
        with writing(self._conn, what):
            stored = self._conn.execute(
                select(t.c.returned_at)
                .where(t.c.college_id == college_id, t.c.id == submission.id)
                .with_for_update()
            ).first()
            if stored is None:
                self._conn.execute(
                    insert(t).values(
                        college_id=submission.college_id,
                        id=submission.id,
                        unit_id=submission.unit_id,
                        submitted_by=submission.submitted_by,
                        submitted_at=submission.submitted_at,
                        returned_by=submission.returned_by,
                        returned_at=submission.returned_at,
                        return_note=submission.return_note,
                    )
                )
                for item in submission.unmarked:
                    self._conn.execute(
                        insert(u).values(
                            college_id=submission.college_id,
                            submission_id=submission.id,
                            booklet_id=item.booklet_id,
                            reason=item.reason.value,
                            note=item.note,
                        )
                    )
                return
            if stored.returned_at is not None:
                raise StaleWriteError("the submission was returned already")
            self._conn.execute(
                t.update()
                .where(t.c.college_id == college_id, t.c.id == submission.id)
                .values(
                    returned_by=submission.returned_by,
                    returned_at=submission.returned_at,
                    return_note=submission.return_note,
                )
            )

    def submissions(self, college_id: CollegeId, unit_id: UnitId) -> Sequence[UnitSubmission]:
        t, u = m.unit_submissions, m.unmarked_booklets
        rows = list(
            self._conn.execute(
                select(t)
                .where(t.c.college_id == college_id, t.c.unit_id == unit_id)
                .order_by(t.c.seq)
            )
        )
        if not rows:
            return []
        reasons: dict[UUID, list[UnmarkedBooklet]] = {}
        for r in self._conn.execute(
            select(u)
            .where(u.c.college_id == college_id, u.c.submission_id.in_([r.id for r in rows]))
            .order_by(u.c.booklet_id)
        ):
            reasons.setdefault(r.submission_id, []).append(
                UnmarkedBooklet(
                    booklet_id=BookletId(r.booklet_id),
                    reason=UnmarkedReason(r.reason),
                    note=r.note,
                )
            )
        return [
            UnitSubmission(
                id=UnitSubmissionId(r.id),
                college_id=CollegeId(r.college_id),
                unit_id=UnitId(r.unit_id),
                submitted_by=UserId(r.submitted_by),
                submitted_at=r.submitted_at,
                unmarked=tuple(reasons.get(r.id, ())),
                returned_by=None if r.returned_by is None else UserId(r.returned_by),
                returned_at=r.returned_at,
                return_note=r.return_note,
            )
            for r in rows
        ]

    def save_frozen(self, college_id: CollegeId, record: FrozenUnit) -> None:
        _check_tenant(college_id, record.college_id, "frozen unit")
        try:
            with self._conn.begin_nested():
                self._write_frozen(record)
        except DBAPIError as exc:
            if getattr(exc.orig, "sqlstate", None) == "23505":
                raise AlreadyExistsError("the unit was frozen already") from exc
            translate(exc, f"frozen unit {record.unit_id}", TenantViolationError)

    def _write_frozen(self, record: FrozenUnit) -> None:
        cid = record.college_id
        self._conn.execute(
            insert(m.frozen_units).values(
                college_id=cid,
                unit_id=record.unit_id,
                unit_code=record.unit_code,
                year=record.year,
                subject_id=record.subject_id,
                subject_code=record.subject_code,
                subject_name=record.subject_name,
                submission_id=record.submission_id,
                frozen_by=record.frozen_by,
                frozen_at=record.frozen_at,
                papers=[dict(p) for p in record.papers],
            )
        )
        for b in record.booklets:
            self._conn.execute(
                insert(m.frozen_booklets).values(
                    college_id=cid,
                    unit_id=record.unit_id,
                    booklet_id=b.booklet_id,
                    student_id=b.student_id,
                    paper_id=b.paper_id,
                    paper_version=b.paper_version,
                    outcome=b.outcome.value,
                    reason=None if b.reason is None else b.reason.value,
                    note=b.note,
                    total=b.total,
                    max_marks=b.max_marks,
                    sheets=[_sheet_json(s) for s in b.sheets],
                )
            )
            for a in b.answers:
                self._conn.execute(
                    insert(m.frozen_answers).values(
                        college_id=cid,
                        booklet_id=b.booklet_id,
                        answer_id=a.answer_id,
                        slot_label=a.slot_label,
                        question_id=a.question_id,
                        question_version=a.question_version,
                        question_code=a.question_code,
                        max_marks=a.max_marks,
                        ai_mark=a.ai_mark,
                        sme_mark=a.sme_mark,
                        reviewer=a.reviewer,
                        reviewed_at=a.reviewed_at,
                        counted=a.counted,
                    )
                )

    def frozen(self, college_id: CollegeId, unit_id: UnitId) -> FrozenUnit | None:
        fu, fb, fa = m.frozen_units, m.frozen_booklets, m.frozen_answers
        row = self._conn.execute(
            select(fu).where(fu.c.college_id == college_id, fu.c.unit_id == unit_id)
        ).first()
        if row is None:
            return None
        booklet_rows = list(
            self._conn.execute(
                select(fb)
                .where(fb.c.college_id == college_id, fb.c.unit_id == unit_id)
                .order_by(fb.c.seq)
            )
        )
        answers: dict[UUID, list[FrozenAnswer]] = {}
        if booklet_rows:
            for a in self._conn.execute(
                select(fa)
                .where(
                    fa.c.college_id == college_id,
                    fa.c.booklet_id.in_([b.booklet_id for b in booklet_rows]),
                )
                .order_by(fa.c.seq)
            ):
                answers.setdefault(a.booklet_id, []).append(
                    FrozenAnswer(
                        booklet_id=BookletId(a.booklet_id),
                        answer_id=AnswerId(a.answer_id),
                        slot_label=a.slot_label,
                        question_id=None if a.question_id is None else QuestionId(a.question_id),
                        question_version=a.question_version,
                        question_code=a.question_code,
                        max_marks=a.max_marks,
                        ai_mark=a.ai_mark,
                        sme_mark=a.sme_mark,
                        reviewer=None if a.reviewer is None else UserId(a.reviewer),
                        reviewed_at=a.reviewed_at,
                        counted=a.counted,
                    )
                )
        return FrozenUnit(
            college_id=CollegeId(row.college_id),
            unit_id=UnitId(row.unit_id),
            unit_code=row.unit_code,
            year=row.year,
            subject_id=SubjectId(row.subject_id),
            subject_code=row.subject_code,
            subject_name=row.subject_name,
            submission_id=UnitSubmissionId(row.submission_id),
            frozen_by=UserId(row.frozen_by),
            frozen_at=row.frozen_at,
            papers=tuple(row.papers),
            booklets=tuple(
                FrozenBooklet(
                    booklet_id=BookletId(b.booklet_id),
                    student_id=StudentId(b.student_id),
                    paper_id=BlueprintId(b.paper_id),
                    paper_version=b.paper_version,
                    outcome=FrozenOutcome(b.outcome),
                    reason=None if b.reason is None else UnmarkedReason(b.reason),
                    note=b.note,
                    total=b.total,
                    max_marks=b.max_marks,
                    sheets=tuple(_frozen_sheet(s) for s in b.sheets),
                    answers=tuple(answers.get(b.booklet_id, ())),
                )
                for b in booklet_rows
            ),
        )


def _sheet_json(s: FrozenSheet) -> dict[str, Any]:
    return {
        "version": s.version,
        "total": str(s.total),
        "max_marks": str(s.max_marks),
        "issued_by": str(s.issued_by),
        "issued_at": s.issued_at.isoformat(),
        "note": s.note,
        "pdf_key": s.pdf_key,
    }


def _frozen_sheet(j: Mapping[str, Any]) -> FrozenSheet:
    return FrozenSheet(
        version=int(j["version"]),
        total=Decimal(str(j["total"])),
        max_marks=Decimal(str(j["max_marks"])),
        issued_by=UserId(UUID(str(j["issued_by"]))),
        issued_at=datetime.fromisoformat(str(j["issued_at"])),
        note=str(j["note"]),
        pdf_key=None if j.get("pdf_key") is None else str(j["pdf_key"]),
    )


def _request(r: Row[Any]) -> DelegationRequest:
    return DelegationRequest(
        id=DelegationRequestId(r.id),
        college_id=CollegeId(r.college_id),
        unit_id=UnitId(r.unit_id),
        requested_by=UserId(r.requested_by),
        reason=r.reason,
        requested_at=r.requested_at,
        state=RequestState(r.state),
        closed_by=None if r.closed_by is None else UserId(r.closed_by),
        closed_at=r.closed_at,
        note=r.note,
        suggested_to=None if r.suggested_to is None else UserId(r.suggested_to),
    )


# --- booklets ---------------------------------------------------------------------------------


def _booklet(r: Row[Any]) -> Booklet:
    return Booklet(
        id=BookletId(r.id),
        college_id=CollegeId(r.college_id),
        student_id=StudentId(r.student_id),
        unit_id=UnitId(r.unit_id),
        blueprint=ContentRef(
            kind=ContentKind.BLUEPRINT, id=r.blueprint_id, version=r.blueprint_version
        ),
        file_sha256=r.file_sha256,
        uploaded_by=UserId(r.uploaded_by),
        uploaded_at=r.uploaded_at,
        status=BookletStatus(r.status),
        version=r.version,
        sources=codec.sources_from_json(r.sources),
        failure_reason=r.failure_reason,
    )


def _page(r: Row[Any]) -> Page:
    return Page(
        id=PageId(r.id),
        college_id=CollegeId(r.college_id),
        booklet_id=BookletId(r.booklet_id),
        index=r.page_index,
        image=BlobKey(r.image_key),
        width=r.width,
        height=r.height,
        original=None if r.original_key is None else BlobKey(r.original_key),
        cleaned=r.cleaned,
        metrics=None if r.metrics is None else codec.metrics_from_json(r.metrics),
        retake_reasons=tuple(RetakeReason(x) for x in r.retake_reasons),
        use_anyway=r.use_anyway,
        text_read=r.text_read,
        needs_text=r.needs_text,
        ocr_failures=tuple(r.ocr_failures),
        written_number=r.written_number,
        reading_order=r.reading_order,
    )


def _reading(r: Row[Any]) -> LineReading:
    return LineReading(
        engine=EngineRef(name=r.engine_name, version=r.engine_version),
        text=r.text,
        box=codec.box_from_list(r.box),
        confidence=r.confidence,
        char_confidences=None if r.char_confidences is None else tuple(r.char_confidences),
    )


def _reading_score(r: Row[Any]) -> ReadingScore | None:
    if r.score is None:
        return None
    return ReadingScore(
        calibrated=r.p_calibrated,
        agreement=r.agreement,
        lexicon=r.lexicon,
        weight=r.weight,
        score=r.score,
        competing=r.competing,
    )


def _region(r: Row[Any], readings: Sequence[Row[Any]]) -> Region:
    scores = [_reading_score(x) for x in readings]
    return Region(
        id=RegionId(r.id),
        college_id=CollegeId(r.college_id),
        page_id=PageId(r.page_id),
        kind=RegionKind(r.kind),
        box=codec.box_from_list(r.box),
        readings=tuple(_reading(x) for x in readings),
        chosen=r.chosen,
        teacher_text=r.teacher_text,
        content_class=None if r.content_class is None else ContentClass(r.content_class),
        scores=tuple(x for x in scores if x is not None) if all(scores) else (),
        line_score=r.line_score,
        flagged=r.flagged,
        calibrations=tuple(codec.ref_from_json(x) for x in r.calibrations),
        parent_id=None if r.parent_id is None else RegionId(r.parent_id),
        row=r.row_index,
        col=r.col_index,
        struck_out=r.struck_out,
    )


def _segment(r: Row[Any]) -> Segment:
    return Segment(
        id=SegmentId(r.id),
        college_id=CollegeId(r.college_id),
        booklet_id=BookletId(r.booklet_id),
        slot_label=r.slot_label,
        spans=codec.spans_from_json(r.spans),
        source=SegmentSource(r.source),
        match_score=r.match_score,
        region_ids=tuple(RegionId(x) for x in r.region_ids),
        flags=tuple(SegmentFlag(f) for f in r.flags),
        position=r.position,
        proposed_label=r.proposed_label,
    )


def _answer(r: Row[Any]) -> Answer:
    return Answer(
        id=AnswerId(r.id),
        college_id=CollegeId(r.college_id),
        booklet_id=BookletId(r.booklet_id),
        slot_label=r.slot_label,
        segment_ids=tuple(SegmentId(s) for s in r.segment_ids),
        status=AnswerStatus(r.status),
        version=r.version,
        rescore_pending=r.rescore_pending,
    )


def _student_diagram(r: Row[Any]) -> StudentDiagram:
    return StudentDiagram(
        id=StudentDiagramId(r.id),
        college_id=CollegeId(r.college_id),
        booklet_id=BookletId(r.booklet_id),
        segment_id=SegmentId(r.segment_id),
        box=codec.box_from_list(r.box),
        graph=codec.graph_from_json(r.graph),
        version=r.version,
        region_id=None if r.region_id is None else RegionId(r.region_id),
        kind=DiagramKind(r.kind),
    )


class PgBookletRepository:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def _rows(self, table: Table, college_id: CollegeId, **where: object) -> Sequence[Row[Any]]:
        stmt = select(table).where(table.c.college_id == college_id)
        for column, value in where.items():
            stmt = stmt.where(table.c[column] == value)
        return list(self._conn.execute(stmt.order_by(table.c.seq)))

    def get(self, college_id: CollegeId, booklet_id: BookletId) -> Booklet:
        rows = self._rows(m.booklets, college_id, id=booklet_id)
        return _booklet(_one(rows[0] if rows else None, f"booklet {booklet_id}"))

    def list(self, college_id: CollegeId) -> Sequence[Booklet]:
        return [_booklet(r) for r in self._rows(m.booklets, college_id)]

    def find_by_hash(self, college_id: CollegeId, file_sha256: str) -> Sequence[Booklet]:
        rows = self._rows(m.booklets, college_id, file_sha256=file_sha256)
        return [_booklet(r) for r in rows]

    def in_unit(self, college_id: CollegeId, unit_id: UnitId) -> Sequence[Booklet]:
        return [_booklet(r) for r in self._rows(m.booklets, college_id, unit_id=unit_id)]

    def find_students(
        self, college_id: CollegeId, unit_ids: frozenset[UnitId], text: str, *, limit: int
    ) -> Sequence[StudentHit]:
        needle = text.strip().lower()
        if not unit_ids or not needle:
            return []
        b, s = m.booklets, m.students
        joined = b.join(s, and_(s.c.college_id == b.c.college_id, s.c.id == b.c.student_id))
        stmt = (
            select(b.c.id, b.c.unit_id, s.c.name, s.c.usn)
            .select_from(joined)
            .where(
                b.c.college_id == college_id,
                b.c.unit_id.in_(sorted(unit_ids)),
                or_(
                    s.c.usn.like(_like_escape("".join(needle.split()).upper()) + "%", escape="\\"),
                    func.lower(s.c.name).like("%" + _like_escape(needle) + "%", escape="\\"),
                ),
            )
            .order_by(s.c.usn, b.c.id)
            .limit(limit)
        )
        return [
            StudentHit(
                booklet_id=BookletId(r.id), unit_id=UnitId(r.unit_id), name=r.name, usn=r.usn
            )
            for r in self._conn.execute(stmt)
        ]

    def unit_rows(self, college_id: CollegeId, unit_id: UnitId, query: UnitRowQuery) -> UnitRows:
        b, s = m.booklets, m.students
        where = [b.c.college_id == college_id, b.c.unit_id == unit_id]
        if query.rows:
            where.append(b.c.status.in_(sorted(x.value for x in statuses_of(query.rows))))
        if needle := query.needle:
            where.append(
                or_(
                    s.c.usn.like(_like_escape("".join(needle.split()).upper()) + "%", escape="\\"),
                    func.lower(s.c.name).like("%" + _like_escape(needle) + "%", escape="\\"),
                )
            )
        joined = b.join(s, and_(s.c.college_id == b.c.college_id, s.c.id == b.c.student_id))
        stmt = (
            select(b, func.count().over().label("matching"))
            .select_from(joined)
            .where(*where)
            .order_by(s.c.usn, b.c.id)
            .offset(query.offset)
        )
        if query.limit is not None:
            stmt = stmt.limit(query.limit)
        rows = list(self._conn.execute(stmt))
        if rows:
            matching = int(rows[0].matching)
        else:  # past the last page: the window has no row to count on
            counted = select(func.count()).select_from(joined).where(*where)
            matching = int(self._conn.execute(counted).scalar_one())
        booklets = [_booklet(r) for r in rows]
        return UnitRows(
            booklets=booklets,
            tallies=self._tallies(college_id, [x.id for x in booklets]),
            matching=matching,
        )

    def _tallies(
        self, college_id: CollegeId, booklet_ids: Sequence[BookletId]
    ) -> dict[BookletId, AnswerTally]:
        """One aggregate over the answers of every booklet on the page."""
        if not booklet_ids:
            return {}
        a = m.answers
        attempted = func.cardinality(a.c.segment_ids) > 0
        stmt = (
            select(
                a.c.booklet_id,
                func.count().filter(attempted).label("attempted"),
                func.count()
                .filter(and_(attempted, a.c.status == AnswerStatus.APPROVED.value))
                .label("approved"),
            )
            .where(a.c.college_id == college_id, a.c.booklet_id.in_(booklet_ids))
            .group_by(a.c.booklet_id)
        )
        found = {
            BookletId(r.booklet_id): AnswerTally(attempted=r.attempted, approved=r.approved)
            for r in self._conn.execute(stmt)
        }
        return {i: found.get(i, AnswerTally()) for i in booklet_ids}

    def pins_blueprint(self, college_id: CollegeId, blueprint_id: BlueprintId) -> bool:
        t = m.booklets
        stmt = select(
            exists().where(t.c.college_id == college_id, t.c.blueprint_id == blueprint_id)
        )
        return bool(self._conn.execute(stmt).scalar_one())

    def count_waiting(self, college_id: CollegeId, user_id: UserId) -> int:
        t = m.booklets
        waiting = [s.value for s in WAITING_STATUSES]
        stmt = (
            select(func.count())
            .select_from(t)
            .where(
                t.c.college_id == college_id, t.c.uploaded_by == user_id, t.c.status.in_(waiting)
            )
        )
        return int(self._conn.execute(stmt).scalar_one())

    def save(self, college_id: CollegeId, booklet: Booklet) -> None:
        _check_tenant(college_id, booklet.college_id, "booklet")
        with writing(self._conn, f"booklet {booklet.id}"):
            _upsert(
                self._conn,
                m.booklets,
                {
                    "id": booklet.id,
                    "college_id": booklet.college_id,
                    "student_id": booklet.student_id,
                    "unit_id": booklet.unit_id,
                    "blueprint_id": booklet.blueprint.id,
                    "blueprint_version": booklet.blueprint.version,
                    "file_sha256": booklet.file_sha256,
                    "uploaded_by": booklet.uploaded_by,
                    "uploaded_at": booklet.uploaded_at,
                    "status": booklet.status.value,
                    "version": booklet.version,
                    "sources": codec.sources_to_json(booklet.sources),
                    "failure_reason": booklet.failure_reason,
                },
            )

    def delete(self, college_id: CollegeId, booklet_id: BookletId) -> None:
        """Pages, regions, readings, segments, answers, diagrams, embeddings, scores, reviews
        and result sheets go with the booklet (foreign keys cascade)."""
        self.get(college_id, booklet_id)
        t = m.booklets
        with writing(self._conn, f"booklet {booklet_id}"):
            self._conn.execute(delete(t).where(t.c.id == booklet_id, t.c.college_id == college_id))

    def pages(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[Page]:
        pages = [_page(r) for r in self._rows(m.pages, college_id, booklet_id=booklet_id)]
        return sorted(pages, key=lambda p: p.index)

    def save_page(self, college_id: CollegeId, page: Page) -> None:
        _check_tenant(college_id, page.college_id, "page")
        with writing(self._conn, f"page {page.id}"):
            _upsert(
                self._conn,
                m.pages,
                {
                    "id": page.id,
                    "college_id": page.college_id,
                    "booklet_id": page.booklet_id,
                    "page_index": page.index,
                    "image_key": page.image.value,
                    "width": page.width,
                    "height": page.height,
                    "original_key": None if page.original is None else page.original.value,
                    "cleaned": page.cleaned,
                    "metrics": None
                    if page.metrics is None
                    else codec.metrics_to_json(page.metrics),
                    "retake_reasons": [r.value for r in page.retake_reasons],
                    "use_anyway": page.use_anyway,
                    "text_read": page.text_read,
                    "needs_text": page.needs_text,
                    "ocr_failures": list(page.ocr_failures),
                    "written_number": page.written_number,
                    "reading_order": page.reading_order,
                },
            )

    def regions(self, college_id: CollegeId, page_id: PageId) -> Sequence[Region]:
        rows = self._rows(m.regions, college_id, page_id=page_id)
        if not rows:
            return []
        lr = m.line_readings
        readings: dict[UUID, list[Row[Any]]] = {}
        for r in self._conn.execute(
            select(lr)
            .where(lr.c.college_id == college_id, lr.c.region_id.in_([r.id for r in rows]))
            .order_by(lr.c.region_id, lr.c.ordinal)
        ):
            readings.setdefault(r.region_id, []).append(r)
        return [_region(r, readings.get(r.id, [])) for r in rows]

    def save_region(self, college_id: CollegeId, region: Region) -> None:
        """All N engine readings are kept, in order, with their selector scores; re-saving
        replaces them."""
        _check_tenant(college_id, region.college_id, "region")
        with writing(self._conn, f"region {region.id}"):
            self._write_region(region)

    def replace_regions(
        self, college_id: CollegeId, page_id: PageId, regions: Sequence[Region]
    ) -> None:
        for region in regions:
            _check_tenant(college_id, region.college_id, "region")
            if region.page_id != page_id:
                raise InvariantError("every region must belong to the page being replaced")
        with writing(self._conn, f"regions of page {page_id}"):
            if not self._rows(m.pages, college_id, id=page_id):
                raise NotFoundError(f"page {page_id}")
            # Cells go with their table (FK cascade); readings with their region.
            self._conn.execute(
                delete(m.regions).where(
                    m.regions.c.college_id == college_id, m.regions.c.page_id == page_id
                )
            )
            for region in regions:
                self._write_region(region)

    def _write_region(self, region: Region) -> None:
        lr = m.line_readings
        _upsert(
            self._conn,
            m.regions,
            {
                "id": region.id,
                "college_id": region.college_id,
                "page_id": region.page_id,
                "kind": region.kind.value,
                "box": codec.box_to_list(region.box),
                "chosen": region.chosen,
                "teacher_text": region.teacher_text,
                "content_class": None
                if region.content_class is None
                else region.content_class.value,
                "line_score": region.line_score,
                "flagged": region.flagged,
                "calibrations": [codec.ref_to_json(ref) for ref in region.calibrations],
                "parent_id": region.parent_id,
                "row_index": region.row,
                "col_index": region.col,
                "struck_out": region.struck_out,
            },
        )
        self._conn.execute(
            delete(lr).where(lr.c.region_id == region.id, lr.c.college_id == region.college_id)
        )
        if not region.readings:
            return
        rows = []
        for n, reading in enumerate(region.readings):
            score = region.scores[n] if region.scores else None
            rows.append(
                {
                    "college_id": region.college_id,
                    "region_id": region.id,
                    "ordinal": n,
                    "engine_name": reading.engine.name,
                    "engine_version": reading.engine.version,
                    "text": reading.text,
                    "box": codec.box_to_list(reading.box),
                    "confidence": reading.confidence,
                    "char_confidences": None
                    if reading.char_confidences is None
                    else list(reading.char_confidences),
                    "p_calibrated": None if score is None else score.calibrated,
                    "agreement": None if score is None else score.agreement,
                    "lexicon": None if score is None else score.lexicon,
                    "weight": None if score is None else score.weight,
                    "score": None if score is None else score.score,
                    "competing": None if score is None else score.competing,
                }
            )
        self._conn.execute(insert(lr), rows)

    def segments(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[Segment]:
        rows = self._rows(m.segments, college_id, booklet_id=booklet_id)
        return sorted((_segment(r) for r in rows), key=lambda s: s.position)

    def save_segment(self, college_id: CollegeId, segment: Segment) -> None:
        _check_tenant(college_id, segment.college_id, "segment")
        with writing(self._conn, f"segment {segment.id}"):
            _upsert(
                self._conn,
                m.segments,
                {
                    "id": segment.id,
                    "college_id": segment.college_id,
                    "booklet_id": segment.booklet_id,
                    "slot_label": segment.slot_label,
                    "spans": codec.spans_to_json(segment.spans),
                    "source": segment.source.value,
                    "match_score": segment.match_score,
                    "region_ids": list(segment.region_ids),
                    "flags": [f.value for f in segment.flags],
                    "position": segment.position,
                    "proposed_label": segment.proposed_label,
                },
            )

    def delete_segment(self, college_id: CollegeId, segment_id: SegmentId) -> None:
        with writing(self._conn, f"segment {segment_id}"):
            self._conn.execute(
                delete(m.segments).where(
                    m.segments.c.college_id == college_id, m.segments.c.id == segment_id
                )
            )

    def answers(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[Answer]:
        return [_answer(r) for r in self._rows(m.answers, college_id, booklet_id=booklet_id)]

    def get_answer(self, college_id: CollegeId, answer_id: AnswerId) -> Answer:
        rows = self._rows(m.answers, college_id, id=answer_id)
        return _answer(_one(rows[0] if rows else None, f"answer {answer_id}"))

    def save_answer(self, college_id: CollegeId, answer: Answer) -> None:
        _check_tenant(college_id, answer.college_id, "answer")
        with writing(self._conn, f"answer {answer.id}"):
            _upsert(
                self._conn,
                m.answers,
                {
                    "id": answer.id,
                    "college_id": answer.college_id,
                    "booklet_id": answer.booklet_id,
                    "slot_label": answer.slot_label,
                    "segment_ids": list(answer.segment_ids),
                    "status": answer.status.value,
                    "version": answer.version,
                    "rescore_pending": answer.rescore_pending,
                },
            )

    def delete_answer(self, college_id: CollegeId, answer_id: AnswerId) -> None:
        with writing(self._conn, f"answer {answer_id}"):
            self._conn.execute(
                delete(m.answers).where(
                    m.answers.c.college_id == college_id, m.answers.c.id == answer_id
                )
            )

    def diagrams(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[StudentDiagram]:
        rows = self._rows(m.diagram_graphs, college_id, booklet_id=booklet_id)
        return [_student_diagram(r) for r in rows]

    def save_diagram(self, college_id: CollegeId, diagram: StudentDiagram) -> None:
        _check_tenant(college_id, diagram.college_id, "diagram")
        with writing(self._conn, f"diagram {diagram.id}"):
            _upsert(
                self._conn,
                m.diagram_graphs,
                {
                    "id": diagram.id,
                    "college_id": diagram.college_id,
                    "booklet_id": diagram.booklet_id,
                    "segment_id": diagram.segment_id,
                    "box": codec.box_to_list(diagram.box),
                    "graph": codec.graph_to_json(diagram.graph),
                    "version": diagram.version,
                    "region_id": diagram.region_id,
                    "kind": diagram.kind.value,
                },
            )

    # --- scores, reviews, result sheets -----------------------------------------------------------

    # --- the review (P15) ---------------------------------------------------------------

    def lock(self, college_id: CollegeId, booklet_id: BookletId) -> BookletLock | None:
        """Locks the booklet's row (``FOR UPDATE``) until the transaction ends: the writes to
        one booklet run one at a time."""
        b = m.booklets
        row = self._conn.execute(
            select(b.c.id)
            .where(b.c.college_id == college_id, b.c.id == booklet_id)
            .with_for_update()
        ).first()
        _one(row, f"booklet {booklet_id}")
        t = m.booklet_locks
        lock = self._conn.execute(
            select(t).where(t.c.college_id == college_id, t.c.booklet_id == booklet_id)
        ).first()
        if lock is None:
            return None
        return BookletLock(
            college_id=CollegeId(lock.college_id),
            booklet_id=BookletId(lock.booklet_id),
            holder=UserId(lock.holder),
            acquired_at=lock.acquired_at,
            expires_at=lock.expires_at,
        )

    def save_lock(self, college_id: CollegeId, lock: BookletLock) -> None:
        _check_tenant(college_id, lock.college_id, "booklet lock")
        t = m.booklet_locks
        with writing(self._conn, f"lock of booklet {lock.booklet_id}"):
            stmt = insert(t).values(
                college_id=lock.college_id,
                booklet_id=lock.booklet_id,
                holder=lock.holder,
                acquired_at=lock.acquired_at,
                expires_at=lock.expires_at,
            )
            self._conn.execute(
                stmt.on_conflict_do_update(
                    index_elements=["booklet_id"],
                    set_={
                        "holder": stmt.excluded.holder,
                        "acquired_at": stmt.excluded.acquired_at,
                        "expires_at": stmt.excluded.expires_at,
                    },
                )
            )

    def delete_lock(self, college_id: CollegeId, booklet_id: BookletId) -> None:
        t = m.booklet_locks
        with writing(self._conn, f"lock of booklet {booklet_id}"):
            self._conn.execute(
                delete(t).where(t.c.college_id == college_id, t.c.booklet_id == booklet_id)
            )

    def amendments(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[Amendment]:
        return [
            Amendment(
                id=AmendmentId(r.id),
                college_id=CollegeId(r.college_id),
                booklet_id=BookletId(r.booklet_id),
                answer_id=AnswerId(r.answer_id),
                base_review=ReviewId(r.base_review_id),
                opened_by=UserId(r.opened_by),
                opened_at=r.opened_at,
                reason=r.reason,
                closed_by=None if r.closed_by is None else UserId(r.closed_by),
                closed_at=r.closed_at,
                outcome=None if r.outcome is None else AmendmentOutcome(r.outcome),
                sheet_version=r.sheet_version,
            )
            for r in self._rows(m.amendments, college_id, booklet_id=booklet_id)
        ]

    def save_amendment(self, college_id: CollegeId, amendment: Amendment) -> None:
        _check_tenant(college_id, amendment.college_id, "amendment")
        with writing(self._conn, f"amendment {amendment.id}"):
            _upsert(
                self._conn,
                m.amendments,
                {
                    "id": amendment.id,
                    "college_id": amendment.college_id,
                    "booklet_id": amendment.booklet_id,
                    "answer_id": amendment.answer_id,
                    "base_review_id": amendment.base_review,
                    "opened_by": amendment.opened_by,
                    "opened_at": amendment.opened_at,
                    "reason": amendment.reason,
                    "closed_by": amendment.closed_by,
                    "closed_at": amendment.closed_at,
                    "outcome": None if amendment.outcome is None else amendment.outcome.value,
                    "sheet_version": amendment.sheet_version,
                },
            )

    def save_region_edit(self, college_id: CollegeId, edit: RegionEdit) -> None:
        _check_tenant(college_id, edit.college_id, "region edit")
        with writing(self._conn, f"region edit {edit.id}"):
            self._conn.execute(
                insert(m.region_edits).values(
                    id=edit.id,
                    college_id=edit.college_id,
                    booklet_id=edit.booklet_id,
                    region_id=edit.region_id,
                    actor_id=edit.actor,
                    at=edit.at,
                    before_text=edit.before_text,
                    after_text=edit.after_text,
                    before_struck_out=edit.before_struck_out,
                    after_struck_out=edit.after_struck_out,
                )
            )

    def region_edits(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[RegionEdit]:
        return [
            RegionEdit(
                id=RegionEditId(r.id),
                college_id=CollegeId(r.college_id),
                booklet_id=BookletId(r.booklet_id),
                region_id=RegionId(r.region_id),
                actor=UserId(r.actor_id),
                at=r.at,
                before_text=r.before_text,
                after_text=r.after_text,
                before_struck_out=r.before_struck_out,
                after_struck_out=r.after_struck_out,
            )
            for r in self._rows(m.region_edits, college_id, booklet_id=booklet_id)
        ]


class PgScoreRepository:
    """Insert-only history: the app role cannot UPDATE scores or reviews."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def save_score(self, college_id: CollegeId, score: AnswerScore) -> None:
        _check_tenant(college_id, score.college_id, "answer score")
        with writing(self._conn, f"answer score {score.id}"):
            self._conn.execute(
                insert(m.answer_scores).values(
                    id=score.id,
                    college_id=score.college_id,
                    answer_id=score.answer_id,
                    question_id=score.question.id,
                    question_version=score.question.version,
                    mark_step=score.mark_step,
                    mark=score.mark,
                    content_versions=codec.refs_to_json(score.content_versions),
                    created_at=score.created_at,
                    flags=[f.value for f in score.flags],
                    relevance=score.relevance,
                    embedder_name=None if score.embedder is None else score.embedder.name,
                    embedder_version=None if score.embedder is None else score.embedder.version,
                    reasons=list(score.reasons),
                    llm_usage=None
                    if score.llm_usage is None
                    else codec.usage_to_json(score.llm_usage),
                )
            )
            if not score.criterion_scores:
                return
            self._conn.execute(
                insert(m.criterion_scores),
                [
                    {
                        "college_id": score.college_id,
                        "answer_score_id": score.id,
                        "ordinal": n,
                        "criterion_id": c.criterion.id,
                        "criterion_version": c.criterion.version,
                        "weight": c.weight,
                        "credit": c.credit,
                        "scorer_name": c.scorer.name,
                        "scorer_version": c.scorer.version,
                        "evidence": c.evidence,
                        "flags": list(c.flags),
                        "similarity": c.similarity,
                        "reason": None if c.reason is None else codec.reason_to_json(c.reason),
                        "detail": c.detail,
                        "second_opinion": None
                        if c.second_opinion is None
                        else codec.second_opinion_to_json(c.second_opinion),
                    }
                    for n, c in enumerate(score.criterion_scores)
                ],
            )

    def scores(self, college_id: CollegeId, answer_id: AnswerId) -> Sequence[AnswerScore]:
        t, cs = m.answer_scores, m.criterion_scores
        rows = list(
            self._conn.execute(
                select(t)
                .where(t.c.college_id == college_id, t.c.answer_id == answer_id)
                .order_by(t.c.seq)
            )
        )
        if not rows:
            return []
        criteria: dict[UUID, list[CriterionScore]] = {}
        for c in self._conn.execute(
            select(cs)
            .where(cs.c.college_id == college_id, cs.c.answer_score_id.in_([r.id for r in rows]))
            .order_by(cs.c.answer_score_id, cs.c.ordinal)
        ):
            criteria.setdefault(c.answer_score_id, []).append(
                CriterionScore(
                    criterion=ContentRef(
                        kind=ContentKind.RUBRIC_CRITERION,
                        id=c.criterion_id,
                        version=c.criterion_version,
                    ),
                    weight=c.weight,
                    credit=c.credit,
                    scorer=EngineRef(name=c.scorer_name, version=c.scorer_version),
                    evidence=c.evidence,
                    flags=tuple(c.flags),
                    similarity=c.similarity,
                    reason=None if c.reason is None else codec.reason_from_json(c.reason),
                    detail=c.detail,
                    second_opinion=None
                    if c.second_opinion is None
                    else codec.second_opinion_from_json(c.second_opinion),
                )
            )
        return [
            AnswerScore(
                id=AnswerScoreId(r.id),
                college_id=CollegeId(r.college_id),
                answer_id=AnswerId(r.answer_id),
                question=ContentRef(
                    kind=ContentKind.QUESTION, id=r.question_id, version=r.question_version
                ),
                criterion_scores=tuple(criteria.get(r.id, ())),
                mark_step=r.mark_step,
                mark=r.mark,
                content_versions=codec.refs_from_json(r.content_versions),
                created_at=r.created_at,
                flags=tuple(AnswerFlag(f) for f in r.flags),
                relevance=r.relevance,
                embedder=None
                if r.embedder_name is None
                else EngineRef(name=r.embedder_name, version=r.embedder_version),
                reasons=tuple(r.reasons),
                llm_usage=None if r.llm_usage is None else codec.usage_from_json(r.llm_usage),
            )
            for r in rows
        ]

    def save_review(self, college_id: CollegeId, review: Review) -> None:
        _check_tenant(college_id, review.college_id, "review")
        with writing(self._conn, f"review {review.id}"):
            self._conn.execute(
                insert(m.reviews).values(
                    id=review.id,
                    college_id=review.college_id,
                    answer_id=review.answer_id,
                    answer_score_id=review.answer_score_id,
                    ai_mark=review.ai_mark,
                    teacher_mark=review.teacher_mark,
                    reviewer=review.reviewer,
                    reviewed_at=review.reviewed_at,
                    tags=list(review.tags),
                    remarks=review.remarks,
                )
            )

    def reviews(self, college_id: CollegeId, answer_id: AnswerId) -> Sequence[Review]:
        t = m.reviews
        rows = self._conn.execute(
            select(t)
            .where(t.c.college_id == college_id, t.c.answer_id == answer_id)
            .order_by(t.c.seq)
        )
        return [
            Review(
                id=ReviewId(r.id),
                college_id=CollegeId(r.college_id),
                answer_id=AnswerId(r.answer_id),
                answer_score_id=None
                if r.answer_score_id is None
                else AnswerScoreId(r.answer_score_id),
                ai_mark=r.ai_mark,
                teacher_mark=r.teacher_mark,
                reviewer=UserId(r.reviewer),
                reviewed_at=r.reviewed_at,
                tags=tuple(r.tags),
                remarks=r.remarks,
            )
            for r in rows
        ]

    def delete_for_answers(self, college_id: CollegeId, answer_ids: Sequence[AnswerId]) -> None:
        if not answer_ids:
            return
        ids = list(answer_ids)
        with writing(self._conn, "scores of deleted answers"):
            for t in (m.reviews, m.answer_scores, m.sentence_embeddings):
                self._conn.execute(  # criterion scores cascade
                    delete(t).where(t.c.college_id == college_id, t.c.answer_id.in_(ids))
                )

    def vectors(
        self, college_id: CollegeId, answer_id: AnswerId, embedder: EngineRef
    ) -> Sequence[SentenceVector]:
        t = m.sentence_embeddings
        rows = self._conn.execute(
            select(t.c.sentence_index, t.c.text_sha256, t.c.embedding)
            .where(
                t.c.college_id == college_id,
                t.c.answer_id == answer_id,
                t.c.embedder_name == embedder.name,
                t.c.embedder_version == embedder.version,
            )
            .order_by(t.c.sentence_index)
        )
        return [
            SentenceVector(
                index=r.sentence_index,
                text_sha256=r.text_sha256,
                vector=tuple(float(x) for x in r.embedding),
            )
            for r in rows
        ]

    def replace_vectors(
        self,
        college_id: CollegeId,
        answer_id: AnswerId,
        embedder: EngineRef,
        vectors: Sequence[SentenceVector],
    ) -> None:
        """Vectors of another dimension than the column's (the trigram fallback) are not kept:
        the table is a cache, and scoring works without it."""
        t = m.sentence_embeddings
        with writing(self._conn, f"sentence vectors of answer {answer_id}"):
            self._conn.execute(
                delete(t).where(
                    t.c.college_id == college_id,
                    t.c.answer_id == answer_id,
                    t.c.embedder_name == embedder.name,
                    t.c.embedder_version == embedder.version,
                )
            )
            kept = [v for v in vectors if len(v.vector) == m.SCORING_DIMENSION]
            if not kept or len(kept) != len(vectors):
                return
            self._conn.execute(
                insert(t),
                [
                    {
                        "id": uuid4(),
                        "college_id": college_id,
                        "answer_id": answer_id,
                        "sentence_index": v.index,
                        "embedder_name": embedder.name,
                        "embedder_version": embedder.version,
                        "embedding": list(v.vector),
                        "text_sha256": v.text_sha256,
                    }
                    for v in vectors
                ],
            )


class PgResultSheetRepository:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def save(self, college_id: CollegeId, sheet: ResultSheet) -> None:
        _check_tenant(college_id, sheet.college_id, "result sheet")
        t = m.result_sheets
        count = self._conn.execute(
            select(func.count())
            .select_from(t)
            .where(t.c.college_id == college_id, t.c.booklet_id == sheet.booklet_id)
        ).scalar_one()
        if sheet.version != count + 1:
            raise InvariantError(f"next result sheet version is {count + 1}, got {sheet.version}")
        with writing(self._conn, f"result sheet {sheet.id}"):
            self._conn.execute(
                insert(t).values(
                    id=sheet.id,
                    college_id=sheet.college_id,
                    booklet_id=sheet.booklet_id,
                    version=sheet.version,
                    lines=codec.lines_to_json(sheet.lines),
                    total=sheet.total,
                    max_marks=sheet.max_marks,
                    issued_by=sheet.issued_by,
                    issued_at=sheet.issued_at,
                    pdf_key=None if sheet.pdf is None else sheet.pdf.value,
                    note=sheet.note,
                )
            )

    def versions(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[ResultSheet]:
        t = m.result_sheets
        rows = self._conn.execute(
            select(t)
            .where(t.c.college_id == college_id, t.c.booklet_id == booklet_id)
            .order_by(t.c.version)
        )
        return [
            ResultSheet(
                id=ResultSheetId(r.id),
                college_id=CollegeId(r.college_id),
                booklet_id=BookletId(r.booklet_id),
                version=r.version,
                lines=codec.lines_from_json(r.lines),
                total=Decimal(r.total),
                max_marks=Decimal(r.max_marks),
                issued_by=UserId(r.issued_by),
                issued_at=r.issued_at,
                pdf=None if r.pdf_key is None else BlobKey(r.pdf_key),
                note=r.note,
            )
            for r in rows
        ]

    def delete_for_booklet(self, college_id: CollegeId, booklet_id: BookletId) -> None:
        t = m.result_sheets
        with writing(self._conn, f"result sheets of booklet {booklet_id}"):
            self._conn.execute(
                delete(t).where(t.c.college_id == college_id, t.c.booklet_id == booklet_id)
            )
