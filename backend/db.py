"""
MySQL storage (SQLAlchemy 2.0 async + asyncmy).

Connection is configured with DATABASE_URL, e.g.
    mysql+asyncmy://user:password@host:3306/void_forge

If DATABASE_URL is not set, a local SQLite file is used so the backend
still runs for quick local development.
"""
import os
import ssl
from datetime import datetime, timezone
from typing import Optional

from dotenv import load_dotenv
from sqlalchemy import DateTime, Integer, LargeBinary, String, Text, delete, func, select
from sqlalchemy.dialects import mysql
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, deferred, mapped_column

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL") or "sqlite+aiosqlite:///./void_forge.db"
IS_MYSQL = DATABASE_URL.startswith("mysql")

# MEDIUMBLOB holds up to 16 MB — plenty for a 1024x1024 PNG.
ImageBlob = LargeBinary().with_variant(mysql.MEDIUMBLOB(), "mysql", "mariadb")
# Microsecond precision so "newest first" is stable for creatures made in the same second.
Timestamp = DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql", "mariadb")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Creature(Base):
    __tablename__ = "creatures"

    creature_id:   Mapped[str]      = mapped_column(String(36), primary_key=True)
    title:         Mapped[str]      = mapped_column(String(255), nullable=False)
    subtitle:      Mapped[str]      = mapped_column(String(255), default="")
    backstory:     Mapped[str]      = mapped_column(Text, default="")
    weakness:      Mapped[str]      = mapped_column(Text, default="")
    ability:       Mapped[str]      = mapped_column(Text, default="")
    rarity:        Mapped[str]      = mapped_column(String(16), default="Common", index=True)
    intensity:     Mapped[int]      = mapped_column(Integer, default=50)
    stealth:       Mapped[int]      = mapped_column(Integer, default=50)
    rift_affinity: Mapped[int]      = mapped_column(Integer, default=50)
    prompt:        Mapped[str]      = mapped_column(String(500), default="")
    created_at:    Mapped[datetime] = mapped_column(Timestamp, default=_utcnow, index=True)

    # Image bytes are deferred: list/detail queries never load them,
    # only the image endpoints do.
    full_image:  Mapped[bytes] = deferred(mapped_column(ImageBlob, nullable=False))
    thumb_image: Mapped[bytes] = deferred(mapped_column(ImageBlob, nullable=False))


def _connect_args() -> dict:
    # Hosted MySQL (Aiven, TiDB Cloud, Azure, ...) usually requires TLS.
    if IS_MYSQL and os.getenv("DB_SSL", "").lower() in ("1", "true", "yes"):
        ctx = ssl.create_default_context()
        ca = os.getenv("DB_SSL_CA")
        if ca:
            ctx.load_verify_locations(ca)
        return {"ssl": ctx}
    return {}


engine = create_async_engine(
    DATABASE_URL,
    pool_pre_ping=True,   # drop connections the server closed while idle
    pool_recycle=280,     # stay under typical hosted wait_timeout values
    connect_args=_connect_args(),
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def init_db() -> None:
    """Create tables if they don't exist yet."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_db() -> None:
    await engine.dispose()


# ---------------------------------------------------------------------------
# Queries
# ---------------------------------------------------------------------------

async def insert_creature(creature: Creature) -> Creature:
    async with SessionLocal() as session:
        session.add(creature)
        await session.commit()
    return creature


async def list_creatures(limit: int, skip: int) -> tuple[list[Creature], int]:
    """Newest first."""
    async with SessionLocal() as session:
        rows = await session.scalars(
            select(Creature)
            .order_by(Creature.created_at.desc(), Creature.creature_id)
            .offset(skip)
            .limit(limit)
        )
        total = await session.scalar(select(func.count()).select_from(Creature))
        return list(rows), total or 0


async def get_creature(creature_id: str) -> Optional[Creature]:
    async with SessionLocal() as session:
        return await session.get(Creature, creature_id)


async def get_image(creature_id: str, kind: str) -> Optional[bytes]:
    column = Creature.full_image if kind == "full" else Creature.thumb_image
    async with SessionLocal() as session:
        return await session.scalar(select(column).where(Creature.creature_id == creature_id))


async def delete_creature(creature_id: str) -> bool:
    async with SessionLocal() as session:
        result = await session.execute(delete(Creature).where(Creature.creature_id == creature_id))
        await session.commit()
        return result.rowcount > 0
