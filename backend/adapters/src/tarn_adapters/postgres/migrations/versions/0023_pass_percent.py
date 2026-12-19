"""P39: the college's pass percentage and the Governor dashboard's index (D250, D261).

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-03

- ``colleges.pass_percent``: one college-wide pass percentage, a whole number from 1 to 100,
  40 by default (D250, D259). Applied when figures are read: it changes no mark, sheet or
  frozen record. The Governor sets it on Analytics (P41); the app role already may UPDATE
  ``colleges`` (its own row, RLS).
- ``frozen_units_frozen_at``: the dashboard counts the units frozen in an academic year.
  ``frozen_booklets (college_id, unit_id)`` exists since 0016.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE colleges ADD COLUMN pass_percent smallint NOT NULL DEFAULT 40 "
        "CONSTRAINT colleges_pass_percent_range CHECK (pass_percent BETWEEN 1 AND 100)"
    )
    op.execute("CREATE INDEX frozen_units_frozen_at ON frozen_units (college_id, frozen_at)")


def downgrade() -> None:
    op.execute("DROP INDEX frozen_units_frozen_at")
    op.execute("ALTER TABLE colleges DROP COLUMN pass_percent")
