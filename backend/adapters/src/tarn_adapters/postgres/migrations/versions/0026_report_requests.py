"""P43: report requests and notices for the Governor and the admin (D255, D256, D260).

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-04

- ``report_requests`` (college data): the Governor asks the admin for a report (title,
  purpose, scope, period, needed by, note); the admin marks it ``initiated`` (passed to a name,
  optional role) or ``declined`` (a note); the Governor may ``withdraw`` it while it is
  ``requested``. CHECKs tie each state to its fields; composite foreign keys to the users;
  college RLS forced. The app role may SELECT and INSERT, and UPDATE only the columns that
  answer a request (state, passed-to, decline note, closed by/at, version); never DELETE.
- ``notifications``: five more kinds (``unit_submitted``, ``unit_frozen``,
  ``report_requested``, ``report_initiated``, ``report_declined``); a notice is about a unit or,
  for the report kinds, a report request (``report_request_id``, composite foreign key), never
  both.

The downgrade is for development: it drops the new notices and the table.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "tarn_app"
_CURRENT = "tarn_current_college()"
OLD_KINDS = (
    "assigned",
    "transferred_away",
    "returned",
    "request_done",
    "request_declined",
    "due_soon",
    "overdue",
)
REPORT_KINDS = ("report_requested", "report_initiated", "report_declined")
KINDS = (*OLD_KINDS, "unit_submitted", "unit_frozen", *REPORT_KINDS)


def _text(column: str, most: int, *, nullable: bool = False) -> str:
    check = f"{column} = btrim({column}) AND length({column}) BETWEEN 1 AND {most}"
    if nullable:
        return f"CHECK ({column} IS NULL OR ({check}))"
    return f"CHECK ({check})"


def _in(values: Sequence[str]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def upgrade() -> None:
    for statement in (
        f"""
        CREATE TABLE report_requests (
            college_id uuid NOT NULL REFERENCES colleges (id),
            id uuid NOT NULL,
            title text NOT NULL {_text("title", 120)},
            purpose text NOT NULL
                CHECK (purpose IN ('naac', 'nirf', 'university', 'other')),
            scope text NOT NULL {_text("scope", 500)},
            period_from date NOT NULL,
            period_to date NOT NULL,
            needed_by date,
            note text NOT NULL DEFAULT ''
                CHECK (note = btrim(note) AND length(note) <= 500),
            requested_by uuid NOT NULL,
            requested_at timestamptz NOT NULL,
            state text NOT NULL DEFAULT 'requested'
                CHECK (state IN ('requested', 'initiated', 'declined', 'withdrawn')),
            passed_to_name text {_text("passed_to_name", 120, nullable=True)},
            passed_to_role text {_text("passed_to_role", 120, nullable=True)},
            decline_note text {_text("decline_note", 500, nullable=True)},
            closed_by uuid,
            closed_at timestamptz,
            version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
            seq bigint GENERATED ALWAYS AS IDENTITY,
            PRIMARY KEY (college_id, id),
            UNIQUE (id),
            CHECK (period_from <= period_to),
            CHECK ((state = 'requested') = (closed_by IS NULL AND closed_at IS NULL)),
            CHECK (closed_at IS NULL OR closed_at >= requested_at),
            CHECK ((state = 'initiated') = (passed_to_name IS NOT NULL)),
            CHECK (passed_to_role IS NULL OR state = 'initiated'),
            CHECK ((state = 'declined') = (decline_note IS NOT NULL)),
            CHECK ((state = 'requested') = (version = 1)),
            FOREIGN KEY (college_id, requested_by) REFERENCES users (college_id, id),
            FOREIGN KEY (college_id, closed_by) REFERENCES users (college_id, id)
        )
        """,
        "CREATE INDEX report_requests_by_state ON report_requests "
        "(college_id, state, requested_at DESC)",
        "ALTER TABLE report_requests ENABLE ROW LEVEL SECURITY",
        "ALTER TABLE report_requests FORCE ROW LEVEL SECURITY",
        f"CREATE POLICY college_isolation ON report_requests "
        f"USING (college_id = {_CURRENT}) WITH CHECK (college_id = {_CURRENT})",
        f"GRANT SELECT, INSERT ON report_requests TO {APP_ROLE}",
        "GRANT UPDATE (state, passed_to_name, passed_to_role, decline_note, closed_by, "
        f"closed_at, version) ON report_requests TO {APP_ROLE}",
        # Notices: the new kinds, and a notice about a report request instead of a unit.
        "ALTER TABLE notifications DROP CONSTRAINT notifications_kind_check",
        f"ALTER TABLE notifications ADD CONSTRAINT notifications_kind_check "
        f"CHECK (kind IN ({_in(KINDS)}))",
        "ALTER TABLE notifications ALTER COLUMN unit_id DROP NOT NULL",
        "ALTER TABLE notifications ADD COLUMN report_request_id uuid",
        "ALTER TABLE notifications ADD CONSTRAINT notifications_report_request_fkey "
        "FOREIGN KEY (college_id, report_request_id) REFERENCES report_requests (college_id, id)",
        f"ALTER TABLE notifications ADD CONSTRAINT notifications_about_one "
        f"CHECK ((kind IN ({_in(REPORT_KINDS)})) = (report_request_id IS NOT NULL) "
        f"AND (kind IN ({_in(REPORT_KINDS)})) = (unit_id IS NULL))",
    ):
        op.execute(statement)


def downgrade() -> None:
    for statement in (
        f"DELETE FROM notifications WHERE kind NOT IN ({_in(OLD_KINDS)})",
        "ALTER TABLE notifications DROP CONSTRAINT notifications_about_one",
        "ALTER TABLE notifications DROP CONSTRAINT notifications_report_request_fkey",
        "ALTER TABLE notifications DROP COLUMN report_request_id",
        "ALTER TABLE notifications ALTER COLUMN unit_id SET NOT NULL",
        "ALTER TABLE notifications DROP CONSTRAINT notifications_kind_check",
        f"ALTER TABLE notifications ADD CONSTRAINT notifications_kind_check "
        f"CHECK (kind IN ({_in(OLD_KINDS)}))",
        "DROP TABLE report_requests",
    ):
        op.execute(statement)
