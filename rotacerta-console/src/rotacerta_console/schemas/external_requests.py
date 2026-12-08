from pydantic import BaseModel, Field

from ..models.external_requests import SyncTask
from .common import BrtDatetime, BrtDatetimeInput, PageParams


class ExternalRequestFilters(PageParams):
    sucesso: bool | None = None
    tarefa: SyncTask | None = None
    rota: str | None = Field(None, description="Ex.: /v2/entregas/{codigo}")
    status: int | None = Field(None, description="0 = timeout ou erro de rede")
    desde: BrtDatetimeInput | None = Field(
        None, description="ISO 8601; sem fuso, vale o horário de Brasília"
    )
    faltando: bool | None = Field(
        None,
        description="true: só as respostas em que faltou algum item (ver formato.faltando); "
        "false: só as que vieram completas",
    )


class FormatOut(BaseModel):
    faltando: list[str] = Field(description="Itens que não vieram com nenhum nome aceito")
    novos: list[str] = Field(description="Chaves que o schema não conhece (ignoradas)")
    variaveis: dict[str, str] = Field(
        default_factory=dict,
        description="Para cada obrigatório faltando: a variável do .env e o valor atual dela",
    )


class ExternalRequestOut(BaseModel):
    id: int
    criado_em: BrtDatetime
    tarefa: SyncTask
    metodo: str
    rota: str
    url: str
    status: int = Field(description="0 = timeout ou erro de rede")
    sucesso: bool
    tentativa: int
    duracao_ms: int
    erro: str | None
    formato: FormatOut | None = Field(
        description="Diferenças entre a resposta e o schema; nulo se veio como o esperado "
        "(ou se a rota não é comparada)"
    )


class ExternalRequestPage(BaseModel):
    itens: list[ExternalRequestOut]
    pagina: int
    por_pagina: int
    total: int
    total_paginas: int


class RouteMetrics(BaseModel):
    rota: str
    total: int
    sucesso: int
    falha: int


class MetricsOut(BaseModel):
    total: int
    sucesso: int
    falha: int
    por_rota: list[RouteMetrics]
