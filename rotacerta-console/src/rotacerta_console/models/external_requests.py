from datetime import datetime
from typing import Any, Literal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    ColumnElement,
    DateTime,
    Index,
    Integer,
    SmallInteger,
    String,
    Table,
    func,
    insert,
    not_,
    select,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncConnection

from .metadata import metadata

external_requests = Table(
    "requisicoes_externas",
    metadata,
    Column("id", BigInteger, primary_key=True),
    Column("criado_em", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("tarefa", String(20), nullable=False),
    Column("metodo", String(8), nullable=False),
    Column("rota", String(100), nullable=False),
    Column("url", String(500), nullable=False),
    Column("status", SmallInteger, nullable=False),
    Column("sucesso", Boolean, nullable=False),
    Column("tentativa", SmallInteger, nullable=False),
    Column("duracao_ms", Integer, nullable=False),
    Column("erro", String(200)),
    # Diferenças entre a resposta e o schema (faltando, novos, variaveis); nulo se não houver
    Column("formato", JSONB(none_as_null=True)),
)

Index("ix_requisicoes_externas_criado_em", external_requests.c.criado_em.desc())

SyncTask = Literal[
    "carga_inicial",
    "monitoramento",
    "historico",
    "sob_demanda",
    "resumo",
    "sessao",
]


async def record_request(
    conn: AsyncConnection,
    *,
    task: SyncTask,
    method: str,
    route: str,
    url: str,
    status: int,
    attempt: int,
    duration_ms: int,
    error: str | None = None,
    format_report: dict[str, Any] | None = None,
) -> None:
    # Cada tentativa vira uma linha; textos cortados no tamanho das colunas
    await conn.execute(
        insert(external_requests).values(
            tarefa=task,
            metodo=method,
            rota=route,
            url=url[:500],
            status=status,
            sucesso=200 <= status < 300,
            tentativa=attempt,
            duracao_ms=duration_ms,
            erro=error[:200] if error else None,
            formato=format_report,
        )
    )


def _conditions(
    success: bool | None,
    task: str | None,
    route: str | None,
    status: int | None,
    since: datetime | None,
    missing_items: bool | None,
) -> list[ColumnElement[bool]]:
    table = external_requests.c
    conditions: list[ColumnElement[bool]] = []
    if success is not None:
        conditions.append(table.sucesso.is_(success))
    if task:
        conditions.append(table.tarefa == task)
    if route:
        conditions.append(table.rota == route)
    if status is not None:
        conditions.append(table.status == status)
    if since:
        conditions.append(table.criado_em >= since)
    if missing_items is not None:
        has_missing = func.coalesce(func.jsonb_array_length(table.formato["faltando"]), 0) > 0
        conditions.append(has_missing if missing_items else not_(has_missing))
    return conditions


async def list_requests(
    conn: AsyncConnection,
    *,
    success: bool | None = None,
    task: str | None = None,
    route: str | None = None,
    status: int | None = None,
    since: datetime | None = None,
    missing_items: bool | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    conditions = _conditions(success, task, route, status, since, missing_items)
    total = await conn.scalar(
        select(func.count()).select_from(external_requests).where(*conditions)
    )
    stmt = (
        select(external_requests)
        .where(*conditions)
        .order_by(external_requests.c.criado_em.desc(), external_requests.c.id.desc())
        .limit(limit)
        .offset(offset)
    )
    result = await conn.execute(stmt)
    return [dict(row) for row in result.mappings()], total or 0


def _counts(total: int, success: int) -> dict[str, int]:
    return {"total": total, "sucesso": success, "falha": total - success}


async def get_metrics(conn: AsyncConnection) -> dict[str, Any]:
    total = func.count().label("total")
    success = func.count().filter(external_requests.c.sucesso).label("sucesso")

    overall = (await conn.execute(select(total, success))).one()
    by_route = await conn.execute(
        select(external_requests.c.rota, total, success)
        .group_by(external_requests.c.rota)
        .order_by(external_requests.c.rota)
    )
    return {
        **_counts(overall.total, overall.sucesso),
        "por_rota": [{"rota": row.rota, **_counts(row.total, row.sucesso)} for row in by_route],
    }
