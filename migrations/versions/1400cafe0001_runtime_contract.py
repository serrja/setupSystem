"""Archive approval identities when adopting the fourth SDK contract."""

import hashlib

import sqlalchemy as sa
from alembic import op

revision = "1400cafe0001"
down_revision = "1200cafe0003"


def upgrade() -> None:
    op.add_column("confirmations", sa.Column("approval_sha256", sa.Text()))
    op.create_table(
        "imported_ledgers",
        sa.Column("source_path", sa.Text(), primary_key=True, nullable=False),
        sa.Column("backup_path", sa.Text(), nullable=False),
        sa.Column("source_sha256", sa.Text(), nullable=False),
    )
    op.create_table(
        "archived_evidence",
        sa.Column("operation", sa.Text(), sa.ForeignKey("operations.id"), nullable=False),
        sa.Column("document", sa.Text(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("operation", "document"),
    )
    op.create_table(
        "unpublished_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("operation", sa.Text(), sa.ForeignKey("operations.id"), nullable=False),
        sa.Column("step_key", sa.Text(), nullable=False),
        sa.Column("receipt", sa.Text()),
        sa.Column("readback", sa.Text(), nullable=False),
    )
    connection = op.get_bind()
    for statement in (
        "SELECT operation, 'snapshot', CAST(snapshot AS BLOB) FROM confirmations",
        "SELECT operation, 'recovery', CAST(recovery AS BLOB) FROM confirmations "
        "WHERE recovery IS NOT NULL",
        "SELECT operation, 'approved_resources', CAST(historical_resources AS BLOB) "
        "FROM confirmations WHERE historical_resources IS NOT NULL",
        "SELECT operation, 'reconciliation', CAST(reconciliation AS BLOB) FROM confirmations "
        "WHERE reconciliation IS NOT NULL",
        "SELECT operation, 'step/' || step_key, CAST(receipt AS BLOB) FROM operation_steps "
        "WHERE receipt IS NOT NULL",
    ):
        for operation, document, data in connection.exec_driver_sql(statement):
            connection.exec_driver_sql(
                "INSERT INTO archived_evidence VALUES (?, ?, ?)",
                (operation, document, hashlib.sha256(data).hexdigest()),
            )
    connection.exec_driver_sql("UPDATE operations SET historical=1")


def downgrade() -> None:
    raise ValueError("Restore the database backup made before upgrading the worker contract")
