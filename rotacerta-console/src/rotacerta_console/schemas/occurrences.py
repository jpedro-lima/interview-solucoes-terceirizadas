from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from .common import BrtDatetime, BrtDatetimeInput

# Os 11 tipos da sondagem mais endereco_nao_localizado, visto depois na sincronização
OccurrenceType = Literal[
    "entrega_registrada",
    "coleta_realizada",
    "saida_filial",
    "saiu_para_entrega",
    "entrega_realizada",
    "destinatario_ausente",
    "endereco_nao_localizado",
    "nova_tentativa",
    "avaria",
    "atraso_transferencia",
    "devolucao",
    "cancelamento",
]


class OccurrenceIn(BaseModel):
    """Entrada do POST de ocorrência (CRUD): tudo obrigatório, como na API externa."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "tipo": "saiu_para_entrega",
                    "descricao": "Objeto saiu para entrega ao destinatário",
                    "local": "Jundiaí/SP",
                    "ocorrido_em": "2026-12-06T09:30:00-03:00",
                }
            ]
        },
    )

    tipo: OccurrenceType
    descricao: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ]
    local: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    ocorrido_em: BrtDatetimeInput


class LatestOccurrenceOut(BaseModel):
    # Saída: tipo como texto livre, porque é gravado como chega da API externa
    tipo: str
    descricao: str | None
    local: str | None
    ocorrido_em: BrtDatetime


class OccurrenceOut(LatestOccurrenceOut):
    id: int
