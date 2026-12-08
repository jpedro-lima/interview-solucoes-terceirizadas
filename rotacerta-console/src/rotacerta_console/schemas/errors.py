from pydantic import BaseModel, Field


class ErrorOut(BaseModel):
    """Todo erro da nossa API, no mesmo formato da API externa."""

    erro: str = Field(examples=["nao_encontrada"])
    mensagem: str = Field(examples=["Entrega não encontrada."])
