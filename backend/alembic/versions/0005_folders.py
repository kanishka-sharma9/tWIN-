"""Validate existing trees and enforce live sibling uniqueness (E04-S01)."""

from uuid import UUID

import sqlalchemy as sa
from alembic import op

from twin.domain.names import FolderName, InvalidFolderName

revision = "0005_folders"
down_revision = "0004_files"
branch_labels = None
depends_on = None


def _backfill() -> None:
    db = op.get_bind()
    parents: dict[UUID, UUID | None] = {}
    owners: dict[UUID, UUID] = {}
    siblings: dict[tuple[UUID, UUID, str], UUID] = {}
    updates = []
    missing = set(db.scalars(sa.text("SELECT id FROM vaults")))
    for folder, vault, parent, name in db.execute(
        sa.text("SELECT id, vault_id, parent_id, name FROM folders")
    ):
        try:
            key = FolderName(name).key
        except InvalidFolderName as error:
            raise ValueError(f"Invalid name for folder {folder}") from error
        owners[folder], parents[folder] = vault, parent
        if parent is None:
            missing.discard(vault)
        else:
            other = siblings.setdefault((vault, parent, key), folder)
            if other != folder:
                raise ValueError(f"Conflicting folders {folder} and {other}")
        updates.append({"id": folder, "key": key})

    # A validated prefix can be shared by many branches. Avoid recursion on deep trees.
    valid: set[UUID] = set()
    for start in parents:
        path: set[UUID] = set()
        current: UUID | None = start
        while current is not None and current not in valid:
            if current in path:
                raise ValueError(f"Folder cycle through {current}")
            path.add(current)
            parent = parents[current]
            if parent is not None and owners.get(parent) != owners[current]:
                raise ValueError(f"Invalid parent {parent} of folder {current}")
            current = parent
        valid.update(path)
    if missing:
        raise ValueError(f"Missing root for vaults {missing}")
    if updates:
        db.execute(
            sa.text(
                "UPDATE folders SET name_key=:key, modified_at=created_at WHERE id=:id"
            ),
            updates,
        )


def upgrade() -> None:
    op.add_column("folders", sa.Column("name_key", sa.Text()))
    op.add_column("folders", sa.Column("modified_at", sa.DateTime(timezone=True)))
    op.add_column("folders", sa.Column("deleted_at", sa.DateTime(timezone=True)))
    _backfill()
    op.alter_column("folders", "name_key", nullable=False)
    op.alter_column("folders", "modified_at", nullable=False)
    op.drop_constraint("fk_folders_parent_id_folders", "folders", type_="foreignkey")
    op.create_foreign_key(
        "fk_folders_vault_id_folders",
        "folders",
        "folders",
        ["vault_id", "parent_id"],
        ["vault_id", "id"],
    )
    op.create_check_constraint("not_self", "folders", "parent_id <> id")
    op.create_check_constraint(
        "live_root", "folders", "parent_id IS NOT NULL OR deleted_at IS NULL"
    )
    op.create_index(
        "uq_folders_live_sibling",
        "folders",
        ["vault_id", "parent_id", "name_key"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL AND parent_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_folders_live_sibling", table_name="folders")
    op.drop_constraint("live_root", "folders", type_="check")
    op.drop_constraint("not_self", "folders", type_="check")
    op.drop_constraint("fk_folders_vault_id_folders", "folders", type_="foreignkey")
    op.create_foreign_key(
        "fk_folders_parent_id_folders", "folders", "folders", ["parent_id"], ["id"]
    )
    op.drop_column("folders", "deleted_at")
    op.drop_column("folders", "modified_at")
    op.drop_column("folders", "name_key")
