import math
from typing import Annotated, Any

from fastapi import APIRouter, Path, Query, Response
from sqlalchemy.ext.asyncio import AsyncConnection

from ..database import Connection
from ..models import deliveries, occurrences, sync_state
from ..schemas.deliveries import (
    DeliveryCreate,
    DeliveryDetailOut,
    DeliveryFilters,
    DeliveryPage,
    DeliveryUpdate,
)
from ..schemas.occurrences import OccurrenceIn, OccurrenceOut
from .dependencies import Orchestrator
from .errors import ApiError, error_responses

router = APIRouter(tags=["entregas"], responses=error_responses(422))

TrackingCode = Annotated[str, Path(max_length=20, examples=["RC4K9P2M7XBR"])]


@router.get("/entregas")
async def list_deliveries(
    filters: Annotated[DeliveryFilters, Query()], conn: Connection
) -> DeliveryPage:
    items, total = await deliveries.list_deliveries(
        conn,
        search=filters.busca,
        status=filters.status,
        destination_state=filters.uf_destino,
        updated_since=filters.atualizado_desde,
        order_by=filters.ordenar,
        limit=filters.por_pagina,
        offset=filters.offset,
    )
    state = await sync_state.get_state(conn)
    return DeliveryPage.model_validate(
        {
            "itens": items,
            "pagina": filters.pagina,
            "por_pagina": filters.por_pagina,
            "total": total,
            "total_paginas": math.ceil(total / filters.por_pagina),
            "sincronizado_em": state["monitoramento_ultimo_ciclo_em"] if state else None,
        }
    )


@router.get("/entregas/{codigo_rastreio}", responses=error_responses(404))
async def get_delivery(
    codigo_rastreio: TrackingCode, conn: Connection, orchestrator: Orchestrator
) -> DeliveryDetailOut:
    delivery = await _find(conn, codigo_rastreio)
    if _history_pending(delivery):
        # Sob demanda (plano 1.3): busca agora e espera até 5 s; depois responde com o que houver
        await orchestrator.request_history(codigo_rastreio)
        delivery = await _find(conn, codigo_rastreio)
    return await _detail(conn, delivery)


@router.post("/entregas", status_code=201, responses=error_responses(409))
async def create_delivery(body: DeliveryCreate, conn: Connection) -> DeliveryDetailOut:
    if not await deliveries.create_delivery(conn, body.model_dump()):
        raise ApiError(
            409, "ja_existe", f"Já existe uma entrega com o código {body.codigo_rastreio}."
        )
    # Sem historico_em: a fila de histórico recebe 404 lá fora e marca (plano 1.3)
    return await _detail(conn, await _find(conn, body.codigo_rastreio))


@router.put("/entregas/{codigo_rastreio}", responses=error_responses(404))
async def update_delivery(
    codigo_rastreio: TrackingCode, body: DeliveryUpdate, conn: Connection
) -> DeliveryDetailOut:
    if not await deliveries.update_delivery(conn, codigo_rastreio, body.model_dump()):
        raise _not_found()
    return await _detail(conn, await _find(conn, codigo_rastreio))


@router.delete("/entregas/{codigo_rastreio}", status_code=204, responses=error_responses(404))
async def delete_delivery(codigo_rastreio: TrackingCode, conn: Connection) -> Response:
    if not await deliveries.delete_delivery(conn, codigo_rastreio):
        raise _not_found()
    return Response(status_code=204)


@router.get("/entregas/{codigo_rastreio}/ocorrencias", responses=error_responses(404))
async def list_occurrences(codigo_rastreio: TrackingCode, conn: Connection) -> list[OccurrenceOut]:
    await _ensure_exists(conn, codigo_rastreio)
    rows = await occurrences.list_occurrences(conn, codigo_rastreio)
    return [OccurrenceOut.model_validate(row) for row in rows]


@router.post(
    "/entregas/{codigo_rastreio}/ocorrencias",
    status_code=201,
    responses=error_responses(404, 409),
)
async def create_occurrence(
    codigo_rastreio: TrackingCode, body: OccurrenceIn, conn: Connection
) -> OccurrenceOut:
    await _ensure_exists(conn, codigo_rastreio)
    row = await occurrences.create_occurrence(conn, codigo_rastreio, body.model_dump())
    if row is None:
        raise ApiError(
            409, "ja_existe", "Já existe uma ocorrência desse tipo nesse horário para a entrega."
        )
    return OccurrenceOut.model_validate(row)


@router.delete(
    "/entregas/{codigo_rastreio}/ocorrencias/{id}",
    status_code=204,
    responses=error_responses(404),
)
async def delete_occurrence(
    codigo_rastreio: TrackingCode, id: Annotated[int, Path(ge=1)], conn: Connection
) -> Response:
    if not await occurrences.delete_occurrence(conn, codigo_rastreio, id):
        raise ApiError(404, "nao_encontrada", "Ocorrência não encontrada nesta entrega.")
    return Response(status_code=204)


def _not_found() -> ApiError:
    return ApiError(404, "nao_encontrada", "Entrega não encontrada.")


async def _find(conn: AsyncConnection, tracking_code: str) -> dict[str, Any]:
    delivery = await deliveries.get_delivery(conn, tracking_code)
    if delivery is None:
        raise _not_found()
    return delivery


async def _ensure_exists(conn: AsyncConnection, tracking_code: str) -> None:
    if not await deliveries.delivery_exists(conn, tracking_code):
        raise _not_found()


async def _detail(conn: AsyncConnection, delivery: dict[str, Any]) -> DeliveryDetailOut:
    code = delivery["codigo_rastreio"]
    return DeliveryDetailOut.model_validate(
        {
            **delivery,
            "historico_pendente": _history_pending(delivery),
            "ocorrencias": await occurrences.list_occurrences(conn, code),
        }
    )


def _history_pending(delivery: dict[str, Any]) -> bool:
    synced_at = delivery["historico_em"]
    return synced_at is None or synced_at < delivery["atualizado_em"]
