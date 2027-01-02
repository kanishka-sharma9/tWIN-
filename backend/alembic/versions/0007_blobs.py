"""Store vault-scoped file bytes with the file transaction."""

import sqlalchemy as sa
from alembic import op

revision = "0007_blobs"
down_revision = "0006_file_browse_metadata"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "blobs",
        sa.Column("vault_id", sa.Uuid(), sa.ForeignKey("vaults.id"), primary_key=True),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("size_bytes >= 0", name="size_nonnegative"),
    )
    op.create_table(
        "blob_chunks",
        sa.Column("vault_id", sa.Uuid(), primary_key=True),
        sa.Column("blob_id", sa.Uuid(), primary_key=True),
        sa.Column("ordinal", sa.Integer(), primary_key=True),
        sa.Column("payload", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(
            ["vault_id", "blob_id"], ["blobs.vault_id", "blobs.id"], ondelete="CASCADE"
        ),
        sa.CheckConstraint("ordinal >= 0", name="ordinal_nonnegative"),
        sa.CheckConstraint(
            "octet_length(payload) BETWEEN 1 AND 1048576", name="chunk_size"
        ),
    )
    op.add_column("files", sa.Column("blob_id", sa.Uuid()))
    op.create_unique_constraint("uq_files_blob", "files", ["vault_id", "blob_id"])
    op.create_foreign_key(
        "fk_files_blob",
        "files",
        "blobs",
        ["vault_id", "blob_id"],
        ["vault_id", "id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    # Only for disposable databases. Repair deployed storage with forward migrations.
    op.drop_column("files", "blob_id")
    op.drop_table("blob_chunks")
    op.drop_table("blobs")
