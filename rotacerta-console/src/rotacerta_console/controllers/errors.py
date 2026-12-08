from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..schemas.errors import ErrorOut


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def error_responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    # Documenta no Swagger o formato {erro, mensagem}; o 422 substitui o HTTPValidationError
    return {status: {"model": ErrorOut} for status in statuses}


_HTTP_ERRORS = {
    404: ("rota_nao_encontrada", "Rota não encontrada."),
    405: ("metodo_nao_permitido", "Método não permitido nesta rota."),
}


def _describe_problem(error: Any) -> str:
    # loc = ("query" | "path" | "body", campo, subcampo…); as regras nossas (ValueError) já
    # trazem a mensagem em português
    if error["type"] == "value_error":
        return str(error["msg"]).removeprefix("Value error, ")
    if error["type"] == "json_invalid":
        return "JSON do corpo"
    return ".".join(str(part) for part in error["loc"][1:]) or "corpo da requisição"


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"erro": code, "mensagem": message})


def register_error_handlers(app: FastAPI) -> None:
    """Todo erro sai como {"erro", "mensagem"}, no formato da API externa (plano 1.4)."""

    @app.exception_handler(ApiError)
    async def api_error(_request: Request, exc: ApiError) -> JSONResponse:
        return _error(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def invalid_parameter(_request: Request, exc: RequestValidationError) -> JSONResponse:
        problems = sorted({_describe_problem(error) for error in exc.errors()})
        label = "Parâmetro inválido" if len(problems) == 1 else "Parâmetros inválidos"
        return _error(422, "parametro_invalido", f"{label}: {', '.join(problems)}.")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code, message = _HTTP_ERRORS.get(exc.status_code, ("erro_http", str(exc.detail)))
        return _error(exc.status_code, code, message)

    @app.exception_handler(Exception)
    async def unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
        # O traceback já vai para o log pelo uvicorn; o front só recebe o formato padrão
        return _error(500, "erro_interno", "Erro interno na API.")
