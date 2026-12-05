from sqlalchemy import CHAR, Column, Integer, String, Table, UniqueConstraint
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from .metadata import metadata

addresses = Table(
    "enderecos",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("nome", String(120)),
    Column("cidade", String(80), nullable=False),
    Column("uf", CHAR(2), nullable=False),
    UniqueConstraint("nome", "cidade", "uf", postgresql_nulls_not_distinct=True),
)


async def upsert_address(
    conn: AsyncConnection, city: str, state: str, name: str | None = None
) -> int:
    stmt = insert(addresses).values(nome=name, cidade=city, uf=state.upper())
    stmt = stmt.on_conflict_do_update(
        index_elements=[addresses.c.nome, addresses.c.cidade, addresses.c.uf],
        set_={"cidade": stmt.excluded.cidade},
    )
    result = await conn.execute(stmt.returning(addresses.c.id))
    return int(result.scalar_one())
