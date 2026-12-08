import math
from typing import Annotated

from fastapi import APIRouter, Query

from ..database import Connection
from ..models import external_requests
from ..schemas.external_requests import ExternalRequestFilters, ExternalRequestPage, MetricsOut
from .errors import error_responses

router = APIRouter(tags=["requisições externas"])


@router.get("/requisicoes", responses=error_responses(422))
async def list_requests(
    filters: Annotated[ExternalRequestFilters, Query()], conn: Connection
) -> ExternalRequestPage:
    items, total = await external_requests.list_requests(
        conn,
        success=filters.sucesso,
        task=filters.tarefa,
        route=filters.rota,
        status=filters.status,
        since=filters.desde,
        missing_items=filters.faltando,
        limit=filters.por_pagina,
        offset=filters.offset,
    )
    return ExternalRequestPage.model_validate(
        {
            "itens": items,
            "pagina": filters.pagina,
            "por_pagina": filters.por_pagina,
            "total": total,
            "total_paginas": math.ceil(total / filters.por_pagina),
        }
    )


@router.get("/metricas")
async def get_metrics(conn: Connection) -> MetricsOut:
    return MetricsOut.model_validate(await external_requests.get_metrics(conn))
