"""P42: the index behind the Governor's audit log browser (D254).

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-04

The browser reads a college's audit events newest first, 50 a page, continuing after the last
row's (time, id): keyset paging, so no row repeats or is skipped when several share a time.
This index lets it walk the log in that order. No table, column, policy or grant changes.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX audit_events_college_at_id ON audit_events (college_id, at DESC, id DESC)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX audit_events_college_at_id")
