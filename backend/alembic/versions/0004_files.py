"""File identity and the live name/alter invariant (E03-S02)."""

import sqlalchemy as sa
from alembic import op

revision = "0004_files"
down_revision = "0003_refresh_tokens"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Allow the file FK to enforce that its folder belongs to its vault.
    op.create_unique_constraint("uq_folders_vault_id_id", "folders", ["vault_id", "id"])
    op.create_table(
        "files",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("vault_id", sa.UUID(), nullable=False),
        sa.Column("folder_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("alter", sa.Text(), nullable=False),
        sa.Column("name_key", sa.Text(), nullable=False),
        sa.Column("alter_key", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_files"),
        sa.ForeignKeyConstraint(
            ["vault_id"], ["vaults.id"], name="fk_files_vault_id_vaults"
        ),
        sa.ForeignKeyConstraint(
            ["vault_id", "folder_id"],
            ["folders.vault_id", "folders.id"],
            name="fk_files_vault_id_folders",
        ),
    )
    op.create_index(
        "uq_files_live_pair",
        "files",
        ["vault_id", "name_key", "alter_key"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("files")
    op.drop_constraint("uq_folders_vault_id_id", "folders", type_="unique")
