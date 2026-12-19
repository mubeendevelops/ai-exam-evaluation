"""``AnalyticsRepository`` on PostgreSQL (P39, P41; D249, D261, D265, D266): the Governor's
figures from frozen records only, one aggregate query each (``count(*) FILTER``, ``sum``,
``width_bucket``, an exact median over ``row_number()``), never booklets loaded and counted in
Python. A booklet's exam code and title come from the frozen paper snapshot, so a paper deleted
after the freeze still counts (D203). College row-level security applies like everywhere
(the explicit ``college_id`` conditions are the second line). The pass rule is the core's
(``analytics.passes``: ``total * 100 >= pass_percent * max``, exact numerics)."""

from collections.abc import Sequence
from datetime import UTC, date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Connection,
    Subquery,
    Text,
    and_,
    case,
    cast,
    column,
    func,
    literal,
    or_,
    select,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, aggregate_order_by, distinct_on

from tarn_adapters.postgres import metadata as m
from tarn_core.domain.analytics import (
    BANDS,
    AgreementCounts,
    AnalyticsFilter,
    AnalyticsOptions,
    FrozenPaper,
    GroupBy,
    GroupCounts,
    SlotCounts,
    SubjectOption,
    YearMarks,
    check_pass_percent,
)
from tarn_core.domain.assignments import AcademicYear
from tarn_core.domain.unit import FrozenOutcome
from tarn_core.ids import BlueprintId, CollegeId, SubjectId


def _start_of(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=UTC)


class PgAnalyticsRepository:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def year_marks(self, college_id: CollegeId, year: AcademicYear, pass_percent: int) -> YearMarks:
        check_pass_percent(pass_percent)
        fu, fb = m.frozen_units, m.frozen_booklets
        # UTC dates (O160): a unit frozen at 00:30 IST on 1 July belongs to the year before.
        in_year = and_(
            fu.c.college_id == college_id,
            fu.c.frozen_at >= _start_of(year.start),
            fu.c.frozen_at < _start_of(year.end),
        )
        units = self._conn.execute(select(func.count()).select_from(fu).where(in_year)).scalar_one()
        marked = and_(
            fb.c.outcome == FrozenOutcome.APPROVED.value,
            fb.c.total.is_not(None),
            fb.c.max_marks > 0,
        )
        row = self._conn.execute(
            select(
                func.count().filter(marked).label("marked"),
                func.count().filter(fb.c.outcome == FrozenOutcome.UNMARKED.value).label("unmarked"),
                func.coalesce(func.sum(fb.c.total * 100 / fb.c.max_marks).filter(marked), 0).label(
                    "percent_sum"
                ),
                func.count()
                .filter(and_(marked, fb.c.total * 100 >= pass_percent * fb.c.max_marks))
                .label("passed"),
            )
            .select_from(
                fb.join(fu, and_(fu.c.college_id == fb.c.college_id, fu.c.unit_id == fb.c.unit_id))
            )
            .where(in_year, fb.c.college_id == college_id)
        ).one()
        return YearMarks(
            frozen_units=units,
            marked=row.marked,
            unmarked=row.unmarked,
            percent_sum=Decimal(row.percent_sum),
            passed=row.passed,
        )

    # --- P41: groups, trends, question analysis, agreement (D265, D266) ------------------------

    def _base(self, college_id: CollegeId) -> Subquery:
        """One row per frozen booklet of the college: its unit's subject and year, the paper
        version's exam code and title (from the frozen snapshot, which outlives the paper),
        whether it is marked and its percent."""
        fu, fb = m.frozen_units, m.frozen_booklets
        marked = and_(
            fb.c.outcome == FrozenOutcome.APPROVED.value,
            fb.c.total.is_not(None),
            fb.c.max_marks > 0,
        )
        return (
            select(
                fu.c.unit_id,
                fu.c.subject_id,
                fu.c.subject_name,
                fu.c.subject_code,
                fu.c.year,
                fu.c.frozen_at,
                fb.c.booklet_id,
                fb.c.paper_id,
                fb.c.paper_version,
                fb.c.outcome,
                fb.c.total,
                fb.c.max_marks,
                marked.label("marked"),
                case((marked, fb.c.total * 100 / fb.c.max_marks), else_=None).label("pct"),
                func.coalesce(_snapshot_field("exam_code"), "").label("exam_code"),
                func.coalesce(_snapshot_field("title"), "").label("title"),
                cast(fu.c.unit_id, Text).label("unit_text"),
            )
            .select_from(
                fb.join(fu, and_(fu.c.college_id == fb.c.college_id, fu.c.unit_id == fb.c.unit_id))
            )
            .where(fb.c.college_id == college_id)
            .subquery("base")
        )

    def _rows(self, college_id: CollegeId, where: AnalyticsFilter) -> Subquery:
        base = self._base(college_id)
        conditions: list[ColumnElement[bool]] = []
        if where.year.strip():
            conditions.append(func.lower(func.trim(base.c.year)) == where.year.strip().lower())
        if where.subject_id is not None:
            conditions.append(base.c.subject_id == where.subject_id)
        if where.exam_code.strip():
            conditions.append(
                func.lower(func.trim(base.c.exam_code)) == where.exam_code.strip().lower()
            )
        return select(base).where(*conditions).subquery("rows")

    def options(self, college_id: CollegeId) -> AnalyticsOptions:
        base = self._base(college_id)
        years = self._conn.execute(select(base.c.year).distinct()).scalars().all()
        codes = (
            self._conn.execute(select(base.c.exam_code).where(base.c.exam_code != "").distinct())
            .scalars()
            .all()
        )
        subjects = self._conn.execute(
            select(base.c.subject_id, base.c.subject_name, base.c.subject_code)
            .ext(distinct_on(base.c.subject_id))
            .order_by(base.c.subject_id, base.c.frozen_at.desc(), base.c.unit_text.desc())
        ).all()
        return AnalyticsOptions(
            years=tuple(years),
            subjects=tuple(
                SubjectOption(
                    subject_id=SubjectId(r.subject_id), name=r.subject_name, code=r.subject_code
                )
                for r in subjects
            ),
            exam_codes=tuple(codes),
        )

    def groups(
        self, college_id: CollegeId, by: GroupBy, where: AnalyticsFilter, pass_percent: int
    ) -> Sequence[GroupCounts]:
        check_pass_percent(pass_percent)
        rows = self._rows(college_id, where)
        key: ColumnElement[str] = {
            GroupBy.SUBJECT: cast(rows.c.subject_id, Text),
            GroupBy.PAPER: cast(rows.c.paper_id, Text),
            GroupBy.YEAR: rows.c.year,
        }[by]
        keyed = select(rows, key.label("key")).subquery("keyed")
        newest = (keyed.c.frozen_at.desc(), keyed.c.unit_text.desc())
        label, code = {
            GroupBy.SUBJECT: (
                _latest(keyed.c.subject_name, newest),
                _latest(keyed.c.subject_code, newest),
            ),
            GroupBy.PAPER: (_latest(keyed.c.title, newest), _latest(keyed.c.exam_code, newest)),
            GroupBy.YEAR: (keyed.c.key, literal("")),
        }[by]
        # The band of a percent, 0-9: ``width_bucket`` gives 1-10 inside [0, 100), 11 at 100
        # and 0 below 0; clamped like ``analytics.band`` (100 % in the last band).
        band = (
            func.least(func.greatest(func.width_bucket(keyed.c.pct, 0, 100, BANDS), 1), BANDS) - 1
        )
        passed = and_(keyed.c.marked, keyed.c.total * 100 >= pass_percent * keyed.c.max_marks)
        figures = (
            select(
                keyed.c.key,
                label.label("label"),
                code.label("code"),
                func.count().label("booklets"),
                func.count().filter(keyed.c.marked).label("marked"),
                func.count()
                .filter(keyed.c.outcome == FrozenOutcome.UNMARKED.value)
                .label("unmarked"),
                func.coalesce(func.sum(keyed.c.pct), 0).label("percent_sum"),
                func.min(keyed.c.pct).label("lowest"),
                func.max(keyed.c.pct).label("highest"),
                func.count().filter(passed).label("passed"),
                *(
                    func.count().filter(and_(keyed.c.marked, band == i)).label(f"band_{i}")
                    for i in range(BANDS)
                ),
            )
            .group_by(keyed.c.key)
            .subquery("figures")
        )
        median = _median(keyed)
        found = self._conn.execute(
            select(figures, median.c.median).select_from(
                figures.outerjoin(median, median.c.key == figures.c.key)
            )
        )
        return [
            GroupCounts(
                key=r.key,
                label=r.label,
                code=r.code,
                booklets=r.booklets,
                marked=r.marked,
                unmarked=r.unmarked,
                percent_sum=Decimal(r.percent_sum),
                median=r.median,
                lowest=r.lowest,
                highest=r.highest,
                passed=r.passed,
                bands=tuple(int(getattr(r, f"band_{i}")) for i in range(BANDS)),
            )
            for r in found
        ]

    def paper_versions(self, college_id: CollegeId, paper_id: BlueprintId) -> Sequence[FrozenPaper]:
        fu, fb = m.frozen_units, m.frozen_booklets
        found = self._conn.execute(
            select(fb.c.paper_version, _snapshot_field(None).label("snapshot"))
            .select_from(
                fb.join(fu, and_(fu.c.college_id == fb.c.college_id, fu.c.unit_id == fb.c.unit_id))
            )
            .where(fb.c.college_id == college_id, fb.c.paper_id == paper_id)
            .ext(distinct_on(fb.c.paper_version))
            .order_by(
                fb.c.paper_version.desc(), fu.c.frozen_at.desc(), cast(fu.c.unit_id, Text).desc()
            )
        )
        out = []
        for r in found:
            snap = r.snapshot if isinstance(r.snapshot, dict) else {}
            document = snap.get("document")
            out.append(
                FrozenPaper(
                    paper_id=paper_id,
                    version=r.paper_version,
                    title=str(snap.get("title") or ""),
                    exam_code=str(snap.get("exam_code") or ""),
                    document=document if isinstance(document, dict) else {},
                )
            )
        return out

    def question_counts(
        self, college_id: CollegeId, paper_id: BlueprintId, version: int
    ) -> Sequence[SlotCounts]:
        base = self._base(college_id)
        fa = m.frozen_answers
        newest = (base.c.frozen_at.desc(), base.c.unit_text.desc())
        compared = fa.c.ai_mark.is_not(None)
        found = self._conn.execute(
            select(
                fa.c.slot_label,
                _latest(fa.c.question_code, newest).label("question_code"),
                func.max(fa.c.max_marks).label("max_marks"),
                func.count().label("answers"),
                func.sum(fa.c.sme_mark * 100 / fa.c.max_marks).label("percent_sum"),
                func.count().filter(fa.c.sme_mark == 0).label("zeros"),
                func.count().filter(compared).label("compared"),
                func.count().filter(and_(compared, fa.c.ai_mark != fa.c.sme_mark)).label("changed"),
            )
            .select_from(
                fa.join(
                    base,
                    and_(fa.c.college_id == college_id, fa.c.booklet_id == base.c.booklet_id),
                )
            )
            .where(
                fa.c.college_id == college_id,
                base.c.paper_id == paper_id,
                base.c.paper_version == version,
                base.c.marked,
                fa.c.sme_mark.is_not(None),
                fa.c.max_marks > 0,
            )
            .group_by(fa.c.slot_label)
        )
        return [
            SlotCounts(
                label=r.slot_label,
                question_code=r.question_code,
                max_marks=Decimal(r.max_marks),
                answers=r.answers,
                percent_sum=Decimal(r.percent_sum),
                zeros=r.zeros,
                compared=r.compared,
                changed=r.changed,
            )
            for r in found
        ]

    def agreement(self, college_id: CollegeId, where: AnalyticsFilter) -> Sequence[AgreementCounts]:
        rows = self._rows(college_id, where)
        fa = m.frozen_answers
        newest = (rows.c.frozen_at.desc(), rows.c.unit_text.desc())
        found = self._conn.execute(
            select(
                rows.c.subject_id,
                _latest(rows.c.subject_name, newest).label("subject_name"),
                _latest(rows.c.subject_code, newest).label("subject_code"),
                func.count().label("compared"),
                func.sum(func.abs(fa.c.ai_mark - fa.c.sme_mark) * 100 / fa.c.max_marks).label(
                    "gap_sum"
                ),
                func.count().filter(fa.c.ai_mark != fa.c.sme_mark).label("changed"),
            )
            .select_from(
                fa.join(
                    rows,
                    and_(fa.c.college_id == college_id, fa.c.booklet_id == rows.c.booklet_id),
                )
            )
            .where(
                fa.c.college_id == college_id,
                rows.c.marked,
                fa.c.ai_mark.is_not(None),
                fa.c.sme_mark.is_not(None),
                fa.c.max_marks > 0,
            )
            .group_by(rows.c.subject_id)
        )
        return [
            AgreementCounts(
                subject_id=SubjectId(r.subject_id),
                subject_name=r.subject_name,
                subject_code=r.subject_code,
                compared=r.compared,
                gap_sum=Decimal(r.gap_sum),
                changed=r.changed,
            )
            for r in found
        ]


def _snapshot_field(name: str | None) -> Any:
    """The frozen snapshot of the booklet's paper version (``frozen_units.papers``, matched by
    paper id and version), or one text field of it: a correlated subquery over
    ``jsonb_array_elements``."""
    fu, fb = m.frozen_units, m.frozen_booklets
    snap = func.jsonb_array_elements(fu.c.papers).table_valued(column("value", JSONB)).alias("snap")
    value = snap.c.value if name is None else snap.c.value[name].astext
    return (
        select(value)
        .where(
            snap.c.value["paper_id"].astext == cast(fb.c.paper_id, Text),
            snap.c.value["version"].as_integer() == fb.c.paper_version,
        )
        .limit(1)
        .scalar_subquery()
    )


def _latest(value: ColumnElement[Any], newest: tuple[Any, ...]) -> ColumnElement[Any]:
    """The value of the most recently frozen row of the group (ties by unit id)."""
    return func.array_agg(aggregate_order_by(value, *newest), type_=ARRAY(Text))[1]


def _median(keyed: Subquery) -> Subquery:
    """The exact median of the marked percents per key (D266): the mean of the middle row or
    rows, numbered with ``row_number()`` (``percentile_cont`` would work in floating point)."""
    ranked = (
        select(
            keyed.c.key,
            keyed.c.pct,
            func.row_number().over(partition_by=keyed.c.key, order_by=keyed.c.pct).label("rn"),
            func.count().over(partition_by=keyed.c.key).label("n"),
        )
        .where(keyed.c.marked)
        .subquery("ranked")
    )
    middle = or_(
        ranked.c.rn == func.div(ranked.c.n + 1, 2), ranked.c.rn == func.div(ranked.c.n + 2, 2)
    )
    return (
        select(ranked.c.key, func.avg(ranked.c.pct).label("median"))
        .where(middle)
        .group_by(ranked.c.key)
        .subquery("median")
    )
