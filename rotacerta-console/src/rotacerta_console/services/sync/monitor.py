from dataclasses import dataclass
from datetime import datetime, timedelta

from ...config import BRT, settings
from ...database import engine
from ...logger import log
from ...models import deliveries, sync_state
from ..rotacerta.client import RotaCertaClient
from .common import PAGE_SIZE, UpsertCounts, api_datetime, save_deliveries


@dataclass(frozen=True)
class MonitorCycle:
    started_at: datetime
    counts: UpsertCounts


async def run_cycle(client: RotaCertaClient) -> MonitorCycle:
    """Um ciclo do monitoramento: alterações a partir do cursor, com margem (plano 1.3)."""
    started_at = datetime.now(BRT)
    async with engine.begin() as conn:
        state = await sync_state.get_or_create_state(conn)
    cursor: datetime = state["monitoramento_cursor"] or state["t0"]
    since = api_datetime(cursor - timedelta(seconds=settings.sync_margin_seconds))

    counts = UpsertCounts()
    newest = cursor
    page_number = 1
    while True:
        page = await client.list_deliveries(
            "monitoramento",
            {
                "ordenar": "-atualizado_em",
                "por_pagina": PAGE_SIZE,
                "pagina": page_number,
                "atualizado_desde": since,
            },
        )
        await save_deliveries(page.itens, counts)
        newest = max([newest, *(item.atualizado_em for item in page.itens)])
        if not page.itens or page_number >= page.total_paginas:
            break
        page_number += 1

    async with engine.begin() as conn:
        await sync_state.save_monitor_cycle(conn, newest, started_at)
        pending, total = await deliveries.count_history(conn)
    log.info(f"Monitoramento: {counts} · histórico {total - pending}/{total}")
    return MonitorCycle(started_at, counts)
