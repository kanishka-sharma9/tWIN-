"""Add file metadata required by folder browsing (E04-S04)."""

import sqlalchemy as sa
from alembic import op

revision = "0006_file_browse_metadata"
down_revision = "0005_folders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("files", sa.Column("content_type", sa.Text(), nullable=True))
    op.add_column("files", sa.Column("size_bytes", sa.BigInteger(), nullable=True))
    op.add_column(
        "files",
        sa.Column(
            "modified_at",
            sa.DateTime(timezone=True),
            nullable=True,
            server_default=sa.func.now(),
        ),
    )
    op.execute("UPDATE files SET modified_at = created_at")
    op.alter_column("files", "modified_at", nullable=False)
    op.create_check_constraint(
        "size_nonnegative", "files", "size_bytes IS NULL OR size_bytes >= 0"
    )


def downgrade() -> None:
    op.drop_constraint("size_nonnegative", "files", type_="check")
    op.drop_column("files", "modified_at")
    op.drop_column("files", "size_bytes")
    op.drop_column("files", "content_type")
