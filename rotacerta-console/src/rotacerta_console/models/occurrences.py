from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
    Table,
    UniqueConstraint,
    select,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from .metadata import metadata

occurrences = Table(
    "ocorrencias",
    metadata,
    Column("id", BigInteger, primary_key=True),
    Column(
        "codigo_rastreio",
        String(20),
        ForeignKey("entregas.codigo_rastreio", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("tipo", String(40), nullable=False),
    Column("descricao", String(200)),
    Column("local", String(100)),
    Column("ocorrido_em", DateTime(timezone=True), nullable=False),
    UniqueConstraint("codigo_rastreio", "tipo", "ocorrido_em"),
)

Index(
    "ix_ocorrencias_codigo_rastreio_ocorrido_em",
    occurrences.c.codigo_rastreio,
    occurrences.c.ocorrido_em.desc(),
)

_OCCURRENCE_FIELDS = ("tipo", "descricao", "local", "ocorrido_em")


async def insert_occurrences(
    conn: AsyncConnection, tracking_code: str, items: Sequence[Mapping[str, Any]]
) -> int:
    if not items:
        return 0
    stmt = insert(occurrences).values(
        [
            {"codigo_rastreio": tracking_code, **{key: item.get(key) for key in _OCCURRENCE_FIELDS}}
            for item in items
        ]
    )
    stmt = stmt.on_conflict_do_nothing(
        index_elements=[
            occurrences.c.codigo_rastreio,
            occurrences.c.tipo,
            occurrences.c.ocorrido_em,
        ]
    )
    result = await conn.execute(stmt)
    return result.rowcount


async def list_occurrences(conn: AsyncConnection, tracking_code: str) -> list[dict[str, Any]]:
    stmt = (
        select(occurrences)
        .where(occurrences.c.codigo_rastreio == tracking_code)
        .order_by(occurrences.c.ocorrido_em, occurrences.c.id)
    )
    result = await conn.execute(stmt)
    return [dict(row) for row in result.mappings()]
