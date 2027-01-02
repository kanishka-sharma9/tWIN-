"""Declarative base. D-026: 2.0 `select()` style, no lazy loading, no ORM object leaves a repository."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    MetaData,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Constraint names are fixed now because renaming unique indexes later is painful.
NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UserRow(Base):
    __tablename__ = "users"
    __table_args__ = (
        Index("uq_users_email_lower", func.lower(text("email")), unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(Text)
    password_hash: Mapped[str | None] = mapped_column(Text)
    google_subject: Mapped[str | None] = mapped_column(Text, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class VaultRow(Base):
    __tablename__ = "vaults"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class FolderRow(Base):
    __tablename__ = "folders"
    __table_args__ = (
        UniqueConstraint("vault_id", "id", name="uq_folders_vault_id_id"),
        ForeignKeyConstraint(
            ["vault_id", "parent_id"], ["folders.vault_id", "folders.id"]
        ),
        CheckConstraint("parent_id <> id", name="not_self"),
        CheckConstraint(
            "parent_id IS NOT NULL OR deleted_at IS NULL", name="live_root"
        ),
        Index(
            "uq_folders_live_sibling",
            "vault_id",
            "parent_id",
            "name_key",
            unique=True,
            postgresql_where=text("deleted_at IS NULL AND parent_id IS NOT NULL"),
        ),
        # Exactly one root (parent_id is null) per vault.
        Index(
            "uq_folders_vault_id_root",
            "vault_id",
            unique=True,
            postgresql_where=text("parent_id is null"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    vault_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vaults.id"))
    parent_id: Mapped[uuid.UUID | None]
    name_key: Mapped[str] = mapped_column(Text)
    modified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    name: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class RefreshTokenRow(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    # SHA-256 of the random token; the token itself is never stored.
    token_hash: Mapped[str] = mapped_column(Text, unique=True)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaced_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("refresh_tokens.id")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class FileRow(Base):
    __tablename__ = "files"
    blob_id: Mapped[uuid.UUID | None]
    __table_args__ = (
        UniqueConstraint("vault_id", "blob_id", name="uq_files_blob"),
        ForeignKeyConstraint(
            ["vault_id", "blob_id"],
            ["blobs.vault_id", "blobs.id"],
            name="fk_files_blob",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "size_bytes IS NULL OR size_bytes >= 0", name="size_nonnegative"
        ),
        ForeignKeyConstraint(
            ["vault_id", "folder_id"], ["folders.vault_id", "folders.id"]
        ),
        Index(
            "uq_files_live_pair",
            "vault_id",
            "name_key",
            "alter_key",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    vault_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vaults.id"))
    folder_id: Mapped[uuid.UUID]
    name: Mapped[str] = mapped_column(Text)
    alter: Mapped[str] = mapped_column(Text)
    name_key: Mapped[str] = mapped_column(Text)
    alter_key: Mapped[str] = mapped_column(Text)
    content_type: Mapped[str | None] = mapped_column(Text)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    modified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BlobRow(Base):
    __tablename__ = "blobs"
    __table_args__ = (CheckConstraint("size_bytes >= 0", name="size_nonnegative"),)
    vault_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vaults.id"), primary_key=True
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger)


class ChunkRow(Base):
    __tablename__ = "blob_chunks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["vault_id", "blob_id"], ["blobs.vault_id", "blobs.id"], ondelete="CASCADE"
        ),
        CheckConstraint("ordinal >= 0", name="ordinal_nonnegative"),
        CheckConstraint(
            "octet_length(payload) BETWEEN 1 AND 1048576", name="chunk_size"
        ),
    )
    vault_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    blob_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    ordinal: Mapped[int] = mapped_column(primary_key=True)
    payload: Mapped[bytes] = mapped_column(LargeBinary)
