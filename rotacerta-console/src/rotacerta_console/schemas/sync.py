from typing import Literal

from pydantic import BaseModel, Field

from ..models.external_requests import SyncTask
from .common import BrtDatetime
from .external_requests import FormatOut


class SyncErrorOut(BaseModel):
    erro: str | None
    mensagem: str
    desde: BrtDatetime | None


class BackfillOut(BaseModel):
    cursor: BrtDatetime | None
    concluida: bool


class MonitorOut(BaseModel):
    cursor: BrtDatetime | None
    ultimo_ciclo_em: BrtDatetime | None
    novas: int | None = Field(description="Do último ciclo; nulo até o primeiro ciclo da subida")
    atualizadas: int | None
    sem_mudanca: int | None


class HistoryOut(BaseModel):
    pendentes: int
    total: int


class RecentErrorOut(BaseModel):
    tarefa: SyncTask
    mensagem: str
    em: BrtDatetime


class SyncOut(BaseModel):
    estado: Literal["ativa", "pausada", "travada"]
    erro: SyncErrorOut | None = Field(description="Erro de configuração que pausou ou travou")
    carga_inicial: BackfillOut
    monitoramento: MonitorOut
    historico: HistoryOut
    formato: dict[str, FormatOut] = Field(
        description="Por rota externa, o último formato diferente do esperado nesta subida"
    )
    sincronizado_em: BrtDatetime | None = Field(
        description="Horário do último ciclo do monitoramento bem-sucedido"
    )
    erros_recentes: list[RecentErrorOut]


class SyncTriggerOut(BaseModel):
    iniciado: bool = Field(description="false quando já havia um ciclo rodando")
