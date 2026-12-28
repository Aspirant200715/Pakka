"""allow purge on deleted transactions

Revision ID: 7ee422346d67
Revises: 025e078df383
Create Date: 2026-12-29 01:53:16.942049
"""

from collections.abc import Sequence

from alembic import op

revision: str = "7ee422346d67"
down_revision: str | None = "025e078df383"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


FROZEN_V2 = """
CREATE OR REPLACE FUNCTION quote_versions_frozen() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    -- Deletion may purge terms of a deleted transaction; the digest stays as a non-personal tombstone.
    IF EXISTS (SELECT 1 FROM transactions t WHERE t.id = OLD.tx_id AND t.deleted_at IS NOT NULL)
       AND NEW.sha256 = OLD.sha256 AND NEW.version_no = OLD.version_no AND NEW.tx_id = OLD.tx_id THEN
        RETURN NEW;
    END IF;
    IF NEW.canonical_json IS DISTINCT FROM OLD.canonical_json
       OR NEW.sha256 IS DISTINCT FROM OLD.sha256
       OR NEW.serializer_version IS DISTINCT FROM OLD.serializer_version
       OR NEW.annotations IS DISTINCT FROM OLD.annotations
       OR NEW.version_no IS DISTINCT FROM OLD.version_no
       OR NEW.tx_id IS DISTINCT FROM OLD.tx_id
       OR NEW.parent_id IS DISTINCT FROM OLD.parent_id
       OR NEW.created_by IS DISTINCT FROM OLD.created_by THEN
        RAISE EXCEPTION 'quote version terms are frozen' USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$$
"""

APPEND_ONLY_V2 = """
CREATE OR REPLACE FUNCTION audit_events_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    -- The only permitted change: clearing free-text metadata of a deleted transaction.
    IF TG_OP = 'UPDATE'
       AND EXISTS (SELECT 1 FROM transactions t WHERE t.id = OLD.tx_id AND t.deleted_at IS NOT NULL)
       AND NEW.metadata = '{}'::jsonb AND NEW.event_type = OLD.event_type AND NEW.tx_id = OLD.tx_id
       AND NEW.created_at = OLD.created_at AND NEW.event_key IS NOT DISTINCT FROM OLD.event_key THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'audit_events is append-only' USING ERRCODE = 'restrict_violation';
END;
$$
"""

FROZEN_V1 = FROZEN_V2.replace(
    """    IF EXISTS (SELECT 1 FROM transactions t WHERE t.id = OLD.tx_id AND t.deleted_at IS NOT NULL)
       AND NEW.sha256 = OLD.sha256 AND NEW.version_no = OLD.version_no AND NEW.tx_id = OLD.tx_id THEN
        RETURN NEW;
    END IF;
""",
    "",
).replace(
    "    -- Deletion may purge terms of a deleted transaction; the digest stays as a non-personal tombstone.\n",
    "",
)

APPEND_ONLY_V1 = """
CREATE OR REPLACE FUNCTION audit_events_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_events is append-only' USING ERRCODE = 'restrict_violation';
END;
$$
"""


def upgrade() -> None:
    op.execute(FROZEN_V2)
    op.execute(APPEND_ONLY_V2)


def downgrade() -> None:
    op.execute(FROZEN_V1)
    op.execute(APPEND_ONLY_V1)
