from collections.abc import Mapping
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Boolean,
    Column,
    ColumnElement,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    RowMapping,
    String,
    Table,
    delete,
    func,
    literal_column,
    or_,
    select,
    true,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from .addresses import addresses, upsert_address
from .metadata import metadata
from .occurrences import insert_occurrences, occurrences

deliveries = Table(
    "entregas",
    metadata,
    Column("codigo_rastreio", String(20), primary_key=True),
    Column("nota_fiscal", String(20)),
    Column("pedido_cliente", String(30)),
    Column("destinatario_id", Integer, ForeignKey("enderecos.id"), nullable=False),
    Column("origem_id", Integer, ForeignKey("enderecos.id"), nullable=False),
    Column("peso_kg", Numeric(10, 2, asdecimal=False)),
    Column("volumes", Integer),
    Column("valor_mercadoria", Numeric(12, 2, asdecimal=False)),
    Column("valor_frete", Numeric(12, 2, asdecimal=False)),
    Column("status", String(30), nullable=False, index=True),
    Column("previsao_entrega", Date),
    Column("entregue_em", DateTime(timezone=True)),
    Column("criado_em", DateTime(timezone=True), nullable=False, index=True),
    Column("atualizado_em", DateTime(timezone=True), nullable=False, index=True),
    Column("historico_em", DateTime(timezone=True)),
)


class UpsertOutcome(StrEnum):
    INSERTED = "inserted"
    UPDATED = "updated"
    UNCHANGED = "unchanged"


_DELIVERY_FIELDS = (
    "codigo_rastreio",
    "nota_fiscal",
    "pedido_cliente",
    "peso_kg",
    "volumes",
    "valor_mercadoria",
    "valor_frete",
    "status",
    "previsao_entrega",
    "entregue_em",
    "criado_em",
    "atualizado_em",
)


# Campos que o PUT do CRUD pode mudar: o código é a chave e as datas do portal são do servidor
_EDITABLE_FIELDS = tuple(
    key for key in _DELIVERY_FIELDS if key not in {"codigo_rastreio", "criado_em", "atualizado_em"}
)


async def _address_ids(conn: AsyncConnection, delivery: Mapping[str, Any]) -> dict[str, int]:
    recipient, origin = delivery["destinatario"], delivery["origem"]
    return {
        "destinatario_id": await upsert_address(
            conn, recipient["cidade"], recipient["uf"], recipient["nome"]
        ),
        "origem_id": await upsert_address(conn, origin["cidade"], origin["uf"]),
    }


async def upsert_delivery(conn: AsyncConnection, delivery: Mapping[str, Any]) -> UpsertOutcome:
    values = {key: delivery.get(key) for key in _DELIVERY_FIELDS}
    values |= await _address_ids(conn, delivery)

    stmt = insert(deliveries).values(values)
    stmt = stmt.on_conflict_do_update(
        index_elements=[deliveries.c.codigo_rastreio],
        set_={key: stmt.excluded[key] for key in values if key != "codigo_rastreio"},
        where=deliveries.c.atualizado_em < stmt.excluded.atualizado_em,
    )

    result = await conn.execute(stmt.returning(literal_column("xmax = 0", Boolean)))
    inserted = result.scalar_one_or_none()

    if latest := delivery.get("ultima_ocorrencia"):
        await insert_occurrences(conn, delivery["codigo_rastreio"], [latest])

    if inserted is None:
        return UpsertOutcome.UNCHANGED
    return UpsertOutcome.INSERTED if inserted else UpsertOutcome.UPDATED


async def create_delivery(conn: AsyncConnection, delivery: Mapping[str, Any]) -> bool:
    """CRUD: cria com criado_em = atualizado_em = agora. False se o código já existe."""
    values = {key: delivery.get(key) for key in _EDITABLE_FIELDS}
    values |= await _address_ids(conn, delivery)
    stmt = (
        insert(deliveries)
        .values(
            codigo_rastreio=delivery["codigo_rastreio"],
            criado_em=func.now(),
            atualizado_em=func.now(),
            **values,
        )
        .on_conflict_do_nothing(index_elements=[deliveries.c.codigo_rastreio])
        .returning(deliveries.c.codigo_rastreio)
    )
    return (await conn.execute(stmt)).scalar_one_or_none() is not None


async def update_delivery(
    conn: AsyncConnection, tracking_code: str, delivery: Mapping[str, Any]
) -> bool:
    """CRUD: substitui os campos editáveis e grava atualizado_em = agora. False se não existe.

    O upsert da sincronização só sobrescreve com um atualizado_em maior, então a edição local
    vale até a API externa mandar uma alteração feita depois dela.
    """
    values = {key: delivery.get(key) for key in _EDITABLE_FIELDS}
    values |= await _address_ids(conn, delivery)
    stmt = (
        update(deliveries)
        .where(deliveries.c.codigo_rastreio == tracking_code)
        .values(atualizado_em=func.now(), **values)
        .returning(deliveries.c.codigo_rastreio)
    )
    return (await conn.execute(stmt)).scalar_one_or_none() is not None


async def delete_delivery(conn: AsyncConnection, tracking_code: str) -> bool:
    # As ocorrências vão junto (ON DELETE CASCADE); os endereços ficam, porque são compartilhados
    stmt = (
        delete(deliveries)
        .where(deliveries.c.codigo_rastreio == tracking_code)
        .returning(deliveries.c.codigo_rastreio)
    )
    return (await conn.execute(stmt)).scalar_one_or_none() is not None


async def delivery_exists(conn: AsyncConnection, tracking_code: str) -> bool:
    stmt = select(deliveries.c.codigo_rastreio).where(deliveries.c.codigo_rastreio == tracking_code)
    return (await conn.execute(stmt)).first() is not None


_recipient = addresses.alias("destinatario")
_origin = addresses.alias("origem")

_latest_occurrence = (
    select(
        occurrences.c.tipo,
        occurrences.c.descricao,
        occurrences.c.local,
        occurrences.c.ocorrido_em,
    )
    .where(occurrences.c.codigo_rastreio == deliveries.c.codigo_rastreio)
    .order_by(occurrences.c.ocorrido_em.desc())
    .limit(1)
    .lateral("ultima_ocorrencia")
)

_joined = deliveries.join(_recipient, _recipient.c.id == deliveries.c.destinatario_id).join(
    _origin, _origin.c.id == deliveries.c.origem_id
)

# Os rótulos "pai__filho" viram objetos aninhados em _nest (destinatario, origem, ultima_ocorrencia)
_select_deliveries = select(
    *(c for c in deliveries.c if c.name not in {"destinatario_id", "origem_id"}),
    _recipient.c.nome.label("destinatario__nome"),
    _recipient.c.cidade.label("destinatario__cidade"),
    _recipient.c.uf.label("destinatario__uf"),
    _origin.c.cidade.label("origem__cidade"),
    _origin.c.uf.label("origem__uf"),
    _latest_occurrence.c.tipo.label("ultima_ocorrencia__tipo"),
    _latest_occurrence.c.descricao.label("ultima_ocorrencia__descricao"),
    _latest_occurrence.c.local.label("ultima_ocorrencia__local"),
    _latest_occurrence.c.ocorrido_em.label("ultima_ocorrencia__ocorrido_em"),
).select_from(_joined.outerjoin(_latest_occurrence, true()))

_ORDERINGS = {
    "-criado_em": deliveries.c.criado_em.desc(),
    "criado_em": deliveries.c.criado_em.asc(),
    "-atualizado_em": deliveries.c.atualizado_em.desc(),
    "atualizado_em": deliveries.c.atualizado_em.asc(),
}


def _nest(row: RowMapping) -> dict[str, Any]:
    data: dict[str, Any] = {}
    for key, value in row.items():
        parent, _, child = key.partition("__")
        if child:
            data.setdefault(parent, {})[child] = value
        else:
            data[key] = value
    if data["ultima_ocorrencia"]["tipo"] is None:
        data["ultima_ocorrencia"] = None
    return data


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _conditions(
    search: str | None,
    status: str | None,
    destination_state: str | None,
    updated_since: datetime | None,
) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if search:
        # A API externa não busca nas cidades; a nossa busca (plano, 1.4 e 2.3)
        pattern = func.unaccent(f"%{_escape_like(search)}%")
        searchable = (
            deliveries.c.codigo_rastreio,
            deliveries.c.nota_fiscal,
            deliveries.c.pedido_cliente,
            _recipient.c.nome,
            _recipient.c.cidade,
            _origin.c.cidade,
        )
        conditions.append(or_(*(func.unaccent(column).ilike(pattern) for column in searchable)))
    if status:
        conditions.append(deliveries.c.status == status)
    if destination_state:
        conditions.append(_recipient.c.uf == destination_state.upper())
    if updated_since:
        conditions.append(deliveries.c.atualizado_em >= updated_since)
    return conditions


async def list_deliveries(
    conn: AsyncConnection,
    *,
    search: str | None = None,
    status: str | None = None,
    destination_state: str | None = None,
    updated_since: datetime | None = None,
    order_by: str = "-criado_em",
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    conditions = _conditions(search, status, destination_state, updated_since)
    total = await conn.scalar(select(func.count()).select_from(_joined).where(*conditions))
    stmt = (
        _select_deliveries.where(*conditions)
        .order_by(_ORDERINGS[order_by], deliveries.c.codigo_rastreio)
        .limit(limit)
        .offset(offset)
    )
    result = await conn.execute(stmt)
    return [_nest(row) for row in result.mappings()], total or 0


async def get_delivery(conn: AsyncConnection, tracking_code: str) -> dict[str, Any] | None:
    stmt = _select_deliveries.where(deliveries.c.codigo_rastreio == tracking_code)
    row = (await conn.execute(stmt)).mappings().one_or_none()
    return _nest(row) if row else None


_history_pending = or_(
    deliveries.c.historico_em.is_(None),
    deliveries.c.historico_em < deliveries.c.atualizado_em,
)


async def list_history_pending(conn: AsyncConnection, limit: int) -> list[str]:
    stmt = (
        select(deliveries.c.codigo_rastreio)
        .where(_history_pending)
        .order_by(deliveries.c.atualizado_em.desc(), deliveries.c.codigo_rastreio)
        .limit(limit)
    )
    return list((await conn.scalars(stmt)).all())


async def count_history(conn: AsyncConnection) -> tuple[int, int]:
    """Devolve (pendentes, total) da fila de histórico."""
    stmt = select(func.count().filter(_history_pending), func.count()).select_from(deliveries)
    pending, total = (await conn.execute(stmt)).one()
    return int(pending), int(total)


async def mark_history_synced(conn: AsyncConnection, tracking_code: str) -> None:
    # A própria linha, e não o atualizado_em do detalhe: depois do upsert ela tem o mais novo
    # dos dois. Assim uma edição local (mais nova que o detalhe) não fica pendente para sempre
    await conn.execute(
        update(deliveries)
        .where(deliveries.c.codigo_rastreio == tracking_code)
        .values(historico_em=deliveries.c.atualizado_em)
    )
