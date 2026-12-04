"""The Governor's analytics (Stage H, P41; D249, D250, D265-D267).

Marks come **only** from frozen records (D249): final, unchanged by later edits and alive after
the paper or its questions are deleted (D203). Figures per subject, paper and year, a trend of
one subject or exam code across years, the question analysis of one frozen paper version and
the AI-SME agreement per subject (never per SME). The pass percentage is the college's
(``colleges.pass_percent``, default 40) and is applied when figures are read: setting it
changes no mark, sheet or frozen record (D250).

The store counts and sums (SQL aggregates on PostgreSQL); this service checks the capability
(``view_marks``, never the admin's, D167; ``set_pass_percent`` to change it), sorts and puts
the slots in paper order."""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from tarn_core.domain.analytics import (
    AgreementCounts,
    AnalyticsFilter,
    AnalyticsOptions,
    FrozenPaper,
    GroupBy,
    GroupCounts,
    SlotCounts,
    check_pass_percent,
    slot_order,
)
from tarn_core.domain.audit import AuditAction
from tarn_core.domain.personas import Capability
from tarn_core.errors import InvariantError, NotFoundError
from tarn_core.ids import BlueprintId, CollegeId, SubjectId, UserId
from tarn_core.ports.repositories import AnalyticsRepository, CollegeRepository, UserRepository
from tarn_core.services._support import Runtime
from tarn_core.services.access import require


@dataclass(frozen=True, slots=True, kw_only=True)
class Groups:
    by: GroupBy
    where: AnalyticsFilter
    pass_percent: int
    rows: tuple[GroupCounts, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class QuestionAnalysis:
    paper: FrozenPaper
    versions: tuple[int, ...]
    """Every frozen version of the paper, newest first."""
    slots: tuple[SlotCounts, ...]
    """In paper order; slots the document does not name come last, by label."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Agreement:
    where: AnalyticsFilter
    rows: tuple[AgreementCounts, ...]


def _casefold(text: str) -> str:
    return text.casefold()


def _sorted(by: GroupBy, rows: Sequence[GroupCounts]) -> tuple[GroupCounts, ...]:
    if by is GroupBy.SUBJECT:
        return tuple(sorted(rows, key=lambda r: (_casefold(r.label), r.key)))
    if by is GroupBy.PAPER:
        return tuple(sorted(rows, key=lambda r: (_casefold(r.code), _casefold(r.label), r.key)))
    return tuple(sorted(rows, key=lambda r: r.key))


class AnalyticsService:
    def __init__(
        self,
        *,
        analytics: AnalyticsRepository,
        colleges: CollegeRepository,
        users: UserRepository,
        runtime: Runtime,
    ) -> None:
        self._analytics = analytics
        self._colleges = colleges
        self._users = users
        self._rt = runtime

    def _require(self, college_id: CollegeId, actor_id: UserId, what: Capability) -> None:
        require(self._users.get(college_id, actor_id), what)

    def options(self, college_id: CollegeId, actor_id: UserId) -> AnalyticsOptions:
        self._require(college_id, actor_id, Capability.VIEW_MARKS)
        found = self._analytics.options(college_id)
        return AnalyticsOptions(
            years=tuple(sorted(set(found.years))),
            subjects=tuple(
                sorted(found.subjects, key=lambda s: (_casefold(s.name), str(s.subject_id)))
            ),
            exam_codes=tuple(sorted(set(found.exam_codes), key=lambda c: (_casefold(c), c))),
        )

    def groups(
        self, college_id: CollegeId, actor_id: UserId, by: GroupBy, where: AnalyticsFilter
    ) -> Groups:
        """Per subject (by name), paper (by exam code) or year (by its text)."""
        self._require(college_id, actor_id, Capability.VIEW_MARKS)
        pass_percent = self._colleges.get(college_id).pass_percent
        rows = self._analytics.groups(college_id, by, where, pass_percent)
        return Groups(by=by, where=where, pass_percent=pass_percent, rows=_sorted(by, rows))

    def trend(
        self,
        college_id: CollegeId,
        actor_id: UserId,
        *,
        subject_id: SubjectId | None = None,
        exam_code: str = "",
    ) -> Groups:
        """One subject or one exam code across years (exactly one of them), oldest year text
        first."""
        if (subject_id is None) == (not exam_code.strip()):
            raise InvariantError("name a subject or an exam code for the trend, not both")
        where = AnalyticsFilter(subject_id=subject_id, exam_code=exam_code.strip())
        return self.groups(college_id, actor_id, GroupBy.YEAR, where)

    def questions(
        self,
        college_id: CollegeId,
        actor_id: UserId,
        paper_id: BlueprintId,
        version: int | None = None,
    ) -> QuestionAnalysis:
        """One frozen version of a paper (the newest frozen one by default). A paper or version
        no frozen booklet of the college pins is not found (another college's too)."""
        self._require(college_id, actor_id, Capability.VIEW_MARKS)
        versions = list(self._analytics.paper_versions(college_id, paper_id))
        if not versions:
            raise NotFoundError(f"paper {paper_id}")
        paper = (
            versions[0]
            if version is None
            else next((v for v in versions if v.version == version), None)
        )
        if paper is None:
            raise NotFoundError(f"paper {paper_id} version {version}")
        order = {label: i for i, label in enumerate(slot_order(paper.document))}
        slots = sorted(
            self._analytics.question_counts(college_id, paper_id, paper.version),
            key=lambda s: (order.get(s.label, len(order)), s.label),
        )
        return QuestionAnalysis(
            paper=paper, versions=tuple(v.version for v in versions), slots=tuple(slots)
        )

    def agreement(
        self, college_id: CollegeId, actor_id: UserId, where: AnalyticsFilter
    ) -> Agreement:
        """Per subject, by name; never per SME (D249)."""
        self._require(college_id, actor_id, Capability.VIEW_MARKS)
        rows = self._analytics.agreement(college_id, where)
        return Agreement(
            where=where,
            rows=tuple(sorted(rows, key=lambda r: (_casefold(r.subject_name), str(r.subject_id)))),
        )

    def pass_percent(self, college_id: CollegeId, actor_id: UserId) -> int:
        self._require(college_id, actor_id, Capability.VIEW_MARKS)
        return self._colleges.get(college_id).pass_percent

    def set_pass_percent(self, college_id: CollegeId, actor_id: UserId, value: int) -> int:
        """The Governor's setting (D250, D267): a whole number from 1 to 100. Unchanged writes
        and audits nothing; a change is audited with before and after."""
        self._require(college_id, actor_id, Capability.SET_PASS_PERCENT)
        check_pass_percent(value)
        college = self._colleges.get(college_id)
        if college.pass_percent == value:
            return value
        self._colleges.save(replace(college, pass_percent=value))
        self._rt.record(
            college_id,
            actor_id,
            AuditAction.COLLEGE_PASS_PERCENT_SET,
            before={"pass_percent": college.pass_percent},
            after={"pass_percent": value},
        )
        return value


__all__ = ["Agreement", "AnalyticsService", "Groups", "QuestionAnalysis"]
