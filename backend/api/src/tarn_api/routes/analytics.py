"""The Governor's analytics (Stage H, P41): ``/api/v1/analytics`` and the college's pass
percentage, ``/api/v1/college/pass-percent``. Marks from frozen records only (D249); figures per
subject, paper and year, trends across years, question analysis, AI-SME agreement per subject
(never per SME). ``view_marks`` is never the admin's (D167, D248); setting the pass percentage
needs ``set_pass_percent`` (D267)."""

from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query

from tarn_api.backends import unit_of_work
from tarn_api.schemas import (
    AgreementListOut,
    AgreementOut,
    AnalyticsFilterOut,
    AnalyticsOptionsOut,
    AnalyticsSubjectOut,
    ErrorOut,
    GroupOut,
    GroupsOut,
    PassPercentIn,
    PassPercentOut,
    QuestionAnalysisOut,
    SlotOut,
)
from tarn_api.security import BackendsDep, PrincipalDep, current_user
from tarn_core.domain.analytics import (
    DEFAULT_PASS_PERCENT,
    EXAM_CODE_MAX,
    YEAR_MAX,
    AnalyticsFilter,
    GroupBy,
    GroupCounts,
)
from tarn_core.domain.personas import Capability
from tarn_core.ids import BlueprintId, SubjectId
from tarn_core.services.analytics import Groups

router = APIRouter(
    prefix="/api/v1",
    tags=["analytics"],
    responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}, 422: {"model": ErrorOut}},
)

YearQuery = Annotated[
    str | None, Query(max_length=YEAR_MAX, description="The unit's year, ignoring case.")
]
SubjectQuery = Annotated[UUID | None, Query(description="One subject.")]
ExamCodeQuery = Annotated[
    str | None,
    Query(max_length=EXAM_CODE_MAX, description="The exam code of the paper, ignoring case."),
]


def _figure(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def _filter(year: str | None, subject_id: UUID | None, exam_code: str | None) -> AnalyticsFilter:
    return AnalyticsFilter(
        year=(year or "").strip(),
        subject_id=None if subject_id is None else SubjectId(subject_id),
        exam_code=(exam_code or "").strip(),
    )


def _filter_out(where: AnalyticsFilter) -> AnalyticsFilterOut:
    return AnalyticsFilterOut(
        year=where.year or None, subject_id=where.subject_id, exam_code=where.exam_code or None
    )


def _group(g: GroupCounts) -> GroupOut:
    return GroupOut(
        key=g.key,
        label=g.label,
        code=g.code,
        booklets=g.booklets,
        marked=g.marked,
        unmarked=g.unmarked,
        mean_percent=_figure(g.mean_percent),
        median_percent=_figure(g.median_percent),
        lowest_percent=_figure(g.lowest_percent),
        highest_percent=_figure(g.highest_percent),
        passed=g.passed,
        pass_rate=_figure(g.pass_rate),
        distribution=list(g.bands),
        small_group=g.small_group,
    )


def _groups(found: Groups) -> GroupsOut:
    return GroupsOut(
        by=found.by.value,
        filter=_filter_out(found.where),
        pass_percent=found.pass_percent,
        groups=[_group(g) for g in found.rows],
    )


@router.get(
    "/analytics/options",
    response_model=AnalyticsOptionsOut,
    summary="What the analytics filters can choose",
    description="The years, subjects and exam codes found in the college's frozen records.",
)
def options(who: PrincipalDep, backends: BackendsDep) -> AnalyticsOptionsOut:
    with unit_of_work(backends, who.college_id) as unit:
        current_user(unit, who, Capability.VIEW_MARKS)
        found = unit.analytics.options(who.college_id, who.user_id)
    return AnalyticsOptionsOut(
        years=list(found.years),
        subjects=[
            AnalyticsSubjectOut(id=s.subject_id, name=s.name, code=s.code) for s in found.subjects
        ],
        exam_codes=list(found.exam_codes),
    )


@router.get(
    "/analytics/groups",
    response_model=GroupsOut,
    summary="Figures per subject, paper or year",
    description="Frozen booklets only (D249): booklets, marked, unmarked, mean, median, lowest, "
    "highest, pass rate at the college's pass percentage and a 10-point distribution, per "
    "subject (by name), paper (by exam code) or year; filters combine. Fewer than 5 marked "
    "booklets: small group.",
)
def groups(
    who: PrincipalDep,
    backends: BackendsDep,
    by: Literal["subject", "paper", "year"],
    year: YearQuery = None,
    subject_id: SubjectQuery = None,
    exam_code: ExamCodeQuery = None,
) -> GroupsOut:
    where = _filter(year, subject_id, exam_code)
    with unit_of_work(backends, who.college_id) as unit:
        current_user(unit, who, Capability.VIEW_MARKS)
        found = unit.analytics.groups(who.college_id, who.user_id, GroupBy(by), where)
    return _groups(found)


@router.get(
    "/analytics/trend",
    response_model=GroupsOut,
    summary="One subject or exam code across years",
    description="The year figures of one subject or one exam code (exactly one of them; 422 "
    "otherwise), years in text order.",
)
def trend(
    who: PrincipalDep,
    backends: BackendsDep,
    subject_id: SubjectQuery = None,
    exam_code: ExamCodeQuery = None,
) -> GroupsOut:
    with unit_of_work(backends, who.college_id) as unit:
        current_user(unit, who, Capability.VIEW_MARKS)
        found = unit.analytics.trend(
            who.college_id,
            who.user_id,
            subject_id=None if subject_id is None else SubjectId(subject_id),
            exam_code=exam_code or "",
        )
    return _groups(found)


@router.get(
    "/analytics/papers/{blueprint_id}/questions",
    response_model=QuestionAnalysisOut,
    responses={404: {"model": ErrorOut}},
    summary="Question analysis of a frozen paper version",
    description="Per answer slot, in paper order: answers, mean percent, share of zeros, share "
    "changed by the SME. The newest frozen version unless `version` names another. A paper "
    "deleted after the freeze still answers; one no frozen booklet pins is 404.",
)
def questions(
    who: PrincipalDep,
    backends: BackendsDep,
    blueprint_id: UUID,
    version: Annotated[int | None, Query(ge=1)] = None,
) -> QuestionAnalysisOut:
    with unit_of_work(backends, who.college_id) as unit:
        current_user(unit, who, Capability.VIEW_MARKS)
        found = unit.analytics.questions(
            who.college_id, who.user_id, BlueprintId(blueprint_id), version
        )
    return QuestionAnalysisOut(
        paper_id=found.paper.paper_id,
        version=found.paper.version,
        versions=list(found.versions),
        title=found.paper.title,
        exam_code=found.paper.exam_code,
        slots=[
            SlotOut(
                label=s.label,
                question_code=s.question_code,
                max_marks=float(s.max_marks),
                answers=s.answers,
                mean_percent=_figure(s.mean_percent),
                zero_share=_figure(s.zero_share),
                compared=s.compared,
                changed_share=_figure(s.changed_share),
                small_group=s.small_group,
            )
            for s in found.slots
        ],
    )


@router.get(
    "/analytics/agreement",
    response_model=AgreementListOut,
    summary="AI-SME agreement per subject",
    description="Over the answers of frozen marked booklets that had both marks: the mean "
    "|AI - SME| as a percent of max and the share the SME changed. Per subject only, never per "
    "SME (D249).",
)
def agreement(
    who: PrincipalDep,
    backends: BackendsDep,
    year: YearQuery = None,
    subject_id: SubjectQuery = None,
    exam_code: ExamCodeQuery = None,
) -> AgreementListOut:
    where = _filter(year, subject_id, exam_code)
    with unit_of_work(backends, who.college_id) as unit:
        current_user(unit, who, Capability.VIEW_MARKS)
        found = unit.analytics.agreement(who.college_id, who.user_id, where)
    return AgreementListOut(
        filter=_filter_out(found.where),
        subjects=[
            AgreementOut(
                subject_id=r.subject_id,
                subject_name=r.subject_name,
                subject_code=r.subject_code,
                compared=r.compared,
                mean_gap_percent=_figure(r.mean_gap),
                changed_share=_figure(r.changed_share),
                small_group=r.small_group,
            )
            for r in found.rows
        ],
    )


def _pass_percent(value: int) -> PassPercentOut:
    return PassPercentOut(pass_percent=value, default=DEFAULT_PASS_PERCENT)


@router.get(
    "/college/pass-percent",
    response_model=PassPercentOut,
    summary="The college's pass percentage",
)
def get_pass_percent(who: PrincipalDep, backends: BackendsDep) -> PassPercentOut:
    with unit_of_work(backends, who.college_id) as unit:
        current_user(unit, who, Capability.VIEW_MARKS)
        return _pass_percent(unit.analytics.pass_percent(who.college_id, who.user_id))


@router.put(
    "/college/pass-percent",
    response_model=PassPercentOut,
    summary="Set the college's pass percentage",
    description="A whole number from 1 to 100 (D250). Changes the figures read afterwards, "
    "never a mark, sheet or frozen record; audited with before and after.",
)
def put_pass_percent(
    body: PassPercentIn, who: PrincipalDep, backends: BackendsDep
) -> PassPercentOut:
    with unit_of_work(backends, who.college_id) as unit:
        current_user(unit, who, Capability.SET_PASS_PERCENT)
        value = unit.analytics.set_pass_percent(who.college_id, who.user_id, body.pass_percent)
    return _pass_percent(value)
