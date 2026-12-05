from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Column, DateTime, RowMapping, SmallInteger, Table, select
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncConnection

from .metadata import metadata

summaries = Table(
    "resumos",
    metadata,
    Column("id", SmallInteger, primary_key=True, autoincrement=False),
    Column("sincronizado_em", DateTime(timezone=True), nullable=False),
    Column("dados", JSONB, nullable=False),
    CheckConstraint("id = 1"),
)


async def save_summary(conn: AsyncConnection, data: dict[str, Any], synced_at: datetime) -> None:
    stmt = insert(summaries).values(id=1, dados=data, sincronizado_em=synced_at)
    stmt = stmt.on_conflict_do_update(
        index_elements=[summaries.c.id],
        set_={"dados": stmt.excluded.dados, "sincronizado_em": stmt.excluded.sincronizado_em},
    )
    await conn.execute(stmt)


async def get_summary(conn: AsyncConnection) -> RowMapping | None:
    result = await conn.execute(select(summaries.c.dados, summaries.c.sincronizado_em))
    return result.mappings().one_or_none()
