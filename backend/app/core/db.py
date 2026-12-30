"""Database engine, declarative base and per-request session.

Tenancy has two walls (see the architecture doc):
1. Every repository function takes household_id and filters on it.
2. PostgreSQL row-level security: `set_household` sets app.household_id for the
   transaction, and RLS policies (added in migrations) reject other rows.
"""
import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, MetaData, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column

from app.core.config import get_settings

# Consistent constraint names keep Alembic autogenerate diffs stable.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

# JSONB on PostgreSQL, plain JSON elsewhere (e.g. SQLite in unit tests).
JSONType = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class IdMixin:
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class HouseholdScoped:
    """Mixin for every domain table: non-null, indexed household_id FK."""

    @declared_attr
    def household_id(cls) -> Mapped[uuid.UUID]:
        return mapped_column(
            Uuid, ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
        )


# Tests run each case in its own event loop, so they can't share pooled connections.
_pool = {"poolclass": NullPool} if get_settings().env == "test" else {"pool_pre_ping": True}
# Errors would otherwise quote the row being saved, bank transactions included, in the logs.
engine = create_async_engine(get_settings().database_url, hide_parameters=True, **_pool)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


async def set_household(session: AsyncSession, household_id: uuid.UUID) -> None:
    """Scope the current transaction for RLS. No-op on non-PostgreSQL backends."""
    if session.bind.dialect.name == "postgresql":
        await session.execute(
            text("SELECT set_config('app.household_id', :hid, true)"), {"hid": str(household_id)}
        )
