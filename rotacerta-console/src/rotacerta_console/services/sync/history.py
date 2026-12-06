from collections import deque

from ...database import engine
from ...logger import log
from ...models import deliveries, occurrences
from ...models.external_requests import SyncTask
from ..rotacerta.client import RotaCertaClient

BATCH_SIZE = 50


async def fetch_history(client: RotaCertaClient, tracking_code: str, task: SyncTask) -> bool:
    """Busca o detalhe e grava entrega, ocorrências e historico_em. False se lá fora deu 404."""
    detail = await client.get_delivery(task, tracking_code)
    async with engine.begin() as conn:
        if detail is not None:
            await deliveries.upsert_delivery(conn, detail.model_dump())
            await occurrences.insert_occurrences(
                conn, tracking_code, [item.model_dump() for item in detail.ocorrencias]
            )
        # 404 também marca: entrega criada pelo nosso CRUD não existe lá fora (plano 1.3)
        await deliveries.mark_history_synced(conn, tracking_code)
    return detail is not None


class HistoryQueue:
    """Fila de histórico: um detalhe por passo, das entregas pendentes mais recentes."""

    def __init__(self, client: RotaCertaClient) -> None:
        self._client = client
        self._batch: deque[str] = deque()
        self._fetched = 0

    async def step(self) -> bool:
        """Busca o histórico de uma entrega pendente. False quando não há pendentes."""
        if not self._batch:
            async with engine.begin() as conn:
                self._batch.extend(await deliveries.list_history_pending(conn, BATCH_SIZE))
            if not self._batch:
                if self._fetched:
                    log.info(f"Fila de histórico em dia: {self._fetched} históricos buscados")
                    self._fetched = 0
                return False
        # Sai do lote antes de buscar: se falhar, volta num lote seguinte e não trava a fila
        await fetch_history(self._client, self._batch.popleft(), "historico")
        self._fetched += 1
        return True
