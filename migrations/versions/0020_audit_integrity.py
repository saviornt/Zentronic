"""Add tamper-evident hash chaining and append-only enforcement to audit events."""

import hashlib
import json
from collections.abc import Mapping
from datetime import datetime
from typing import cast

import sqlalchemy as sa
from alembic import op

revision = "0020_audit_integrity"
down_revision = "0019_subject_grant_created_at"
branch_labels = None
depends_on = None

_GENESIS_HASH = "0" * 64


def _event_hash(row: Mapping[str, object], previous_hash: str) -> str:
    """Calculate the canonical digest used by the runtime audit writer."""
    payload = {
        "id": str(row["id"]),
        "organization_id": str(row["organization_id"]) if row["organization_id"] else None,
        "principal_id": str(row["principal_id"]) if row["principal_id"] else None,
        "action": row["action"],
        "outcome": row["outcome"],
        "request_id": row["request_id"],
        "detail": row["detail"],
        "created_at": cast(datetime, row["created_at"]).isoformat(),
        "previous_hash": previous_hash,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def upgrade() -> None:
    """Backfill existing audit history, then enforce a linked append-only chain."""
    op.add_column(
        "security_audit_events",
        sa.Column("previous_hash", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "security_audit_events",
        sa.Column("event_hash", sa.String(length=64), nullable=True),
    )

    connection = op.get_bind()
    rows = connection.execute(
        sa.text(
            """
            SELECT id, organization_id, principal_id, action, outcome,
                   request_id, detail, created_at
            FROM security_audit_events
            ORDER BY created_at ASC, id ASC
            """
        )
    ).mappings()

    previous_hash = _GENESIS_HASH
    for row in rows:
        digest = _event_hash(row, previous_hash)
        connection.execute(
            sa.text(
                """
                UPDATE security_audit_events
                SET previous_hash = :previous_hash, event_hash = :event_hash
                WHERE id = :event_id
                """
            ),
            {
                "previous_hash": previous_hash,
                "event_hash": digest,
                "event_id": row["id"],
            },
        )
        previous_hash = digest

    op.alter_column("security_audit_events", "previous_hash", nullable=False)
    op.alter_column("security_audit_events", "event_hash", nullable=False)
    op.create_index(
        "uq_security_audit_events_event_hash",
        "security_audit_events",
        ["event_hash"],
        unique=True,
    )
    op.create_check_constraint(
        "ck_security_audit_events_hash_length",
        "security_audit_events",
        "length(previous_hash) = 64 AND length(event_hash) = 64",
    )
    op.execute(
        """
        CREATE FUNCTION reject_security_audit_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'security_audit_events is append-only'
                USING ERRCODE = '55000';
            RETURN NULL;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_security_audit_events_no_mutation
        BEFORE UPDATE OR DELETE ON security_audit_events
        FOR EACH ROW EXECUTE FUNCTION reject_security_audit_mutation()
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_security_audit_events_no_truncate
        BEFORE TRUNCATE ON security_audit_events
        FOR EACH STATEMENT EXECUTE FUNCTION reject_security_audit_mutation()
        """
    )


def downgrade() -> None:
    """Remove audit mutation guards and hash metadata."""
    op.execute("DROP TRIGGER trg_security_audit_events_no_truncate ON security_audit_events")
    op.execute("DROP TRIGGER trg_security_audit_events_no_mutation ON security_audit_events")
    op.execute("DROP FUNCTION reject_security_audit_mutation()")
    op.drop_constraint(
        "ck_security_audit_events_hash_length",
        "security_audit_events",
        type_="check",
    )
    op.drop_index(
        "uq_security_audit_events_event_hash",
        table_name="security_audit_events",
    )
    op.drop_column("security_audit_events", "event_hash")
    op.drop_column("security_audit_events", "previous_hash")
