from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    RowMapping,
    SmallInteger,
    Table,
    false,
    func,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from .metadata import metadata

sync_state = Table(
    "sincronizacao",
    metadata,
    Column("id", SmallInteger, primary_key=True, autoincrement=False),
    Column("t0", DateTime(timezone=True), nullable=False),
    Column("carga_inicial_cursor", DateTime(timezone=True)),
    Column("carga_inicial_concluida", Boolean, nullable=False, server_default=false()),
    Column("monitoramento_cursor", DateTime(timezone=True)),
    Column("monitoramento_ultimo_ciclo_em", DateTime(timezone=True)),
    CheckConstraint("id = 1"),
)


async def get_or_create_state(conn: AsyncConnection) -> RowMapping:
    await conn.execute(
        insert(sync_state)
        .values(id=1, t0=func.now())
        .on_conflict_do_nothing(index_elements=[sync_state.c.id])
    )
    result = await conn.execute(select(sync_state).where(sync_state.c.id == 1))
    return result.mappings().one()


async def get_state(conn: AsyncConnection) -> RowMapping | None:
    result = await conn.execute(select(sync_state).where(sync_state.c.id == 1))
    return result.mappings().one_or_none()


async def save_backfill_cursor(
    conn: AsyncConnection, cursor: datetime, *, done: bool = False
) -> None:
    await conn.execute(
        update(sync_state)
        .where(sync_state.c.id == 1)
        .values(carga_inicial_cursor=cursor, carga_inicial_concluida=done)
    )


async def save_monitor_cycle(conn: AsyncConnection, cursor: datetime, cycle_at: datetime) -> None:
    await conn.execute(
        update(sync_state)
        .where(sync_state.c.id == 1)
        .values(monitoramento_cursor=cursor, monitoramento_ultimo_ciclo_em=cycle_at)
    )
