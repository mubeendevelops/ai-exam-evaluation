"""P41: indexes for the Governor's analytics (D265).

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-04

No new table: analytics read the frozen records of 0016 only (D249). The filters and groups
reach frozen units by subject (and year) and frozen booklets by the paper version they pin
(question analysis). ``frozen_booklets (college_id, unit_id)`` and ``frozen_answers
(college_id, booklet_id)`` exist since 0016, ``frozen_units (college_id, frozen_at)`` since 0023.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX frozen_units_subject_year ON frozen_units (college_id, subject_id, year)"
    )
    op.execute(
        "CREATE INDEX frozen_booklets_paper_version "
        "ON frozen_booklets (college_id, paper_id, paper_version)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX frozen_booklets_paper_version")
    op.execute("DROP INDEX frozen_units_subject_year")
