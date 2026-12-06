from datetime import datetime

from ...database import engine
from ...models import summaries
from ..rotacerta.client import RotaCertaClient


async def copy_summary(client: RotaCertaClient, synced_at: datetime) -> None:
    """Copia o /v2/painel/resumo como veio, com o horário do ciclo do monitoramento."""
    data = await client.get_summary()
    async with engine.begin() as conn:
        await summaries.save_summary(conn, data, synced_at)
