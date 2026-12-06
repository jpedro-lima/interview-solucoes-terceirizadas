import asyncio
import base64
import json
import time
from collections.abc import Mapping
from datetime import datetime
from enum import IntEnum
from typing import Any
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ValidationError
from rich.markup import escape

from ...config import BRT, settings
from ...database import engine
from ...logger import log, log_external_call, mask_token
from ...models import external_requests
from ...models.external_requests import SyncTask
from .rate_limiter import RateLimiter
from .schemas import AuthSession, DeliveryDetail, DeliveryPage, describe_report, format_report

API_PREFIX = "/api/_"
RENEW_BEFORE_SECONDS = 20
DEFAULT_RETRY_AFTER_SECONDS = 60
CONFIGURATION_ERRORS = {"cliente_nao_suportado", "credenciais_invalidas"}
TOKEN_REJECTED_ERRORS = {"token_expirado", "token_invalido"}

QueryParams = Mapping[str, str | int]


class Priority(IntEnum):
    SESSION = 0
    MONITOR = 1
    ON_DEMAND = 2
    BACKFILL = 3
    HISTORY = 4


TASK_PRIORITY: dict[SyncTask, Priority] = {
    "sessao": Priority.SESSION,
    "monitoramento": Priority.MONITOR,
    "resumo": Priority.MONITOR,
    "sob_demanda": Priority.ON_DEMAND,
    "carga_inicial": Priority.BACKFILL,
    "historico": Priority.HISTORY,
}


class RotaCertaError(Exception):
    def __init__(self, status: int, code: str | None, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code


class ConfigurationError(RotaCertaError):
    # cliente_nao_suportado ou credenciais_invalidas: só corrigindo o .env
    pass


class UnavailableError(RotaCertaError):
    # Esgotou as tentativas em 5xx, timeout ou erro de rede
    pass


class FormatError(RotaCertaError):
    # Resposta 2xx fora do schema: um item obrigatório sumiu ou mudou de nome (RC_CAMPO_* no .env)
    pass


class RotaCertaClient:
    def __init__(self) -> None:
        self._http = httpx.AsyncClient(
            base_url=settings.rc_base_url.rstrip("/") + API_PREFIX,
            headers={"x-rc-client": settings.rc_client, "accept": "application/json"},
            timeout=settings.rc_timeout_seconds,
        )
        self._limiter = RateLimiter(settings.rc_requests_per_minute)
        self._session_lock = asyncio.Lock()
        self._token: str | None = None
        self._expires_at = 0.0
        # Último formato diferente do esperado, por rota; o /sincronizacao mostra daqui
        self.format_reports: dict[str, dict[str, Any]] = {}

    async def aclose(self) -> None:
        await self._http.aclose()

    async def verify_credentials(self) -> None:
        try:
            await self._valid_token()
        except ConfigurationError:
            raise
        except RotaCertaError as exc:
            log.warning(f"API externa indisponível na subida ({exc}); a sincronização tenta depois")

    async def list_deliveries(self, task: SyncTask, params: QueryParams) -> DeliveryPage:
        response = await self._call(
            task, "GET", "/v2/entregas", "/v2/entregas", params=params, schema=DeliveryPage
        )
        self._raise_for_status(response)
        return _parse(DeliveryPage, response)

    async def get_delivery(self, task: SyncTask, tracking_code: str) -> DeliveryDetail | None:
        path = f"/v2/entregas/{quote(tracking_code, safe='')}"
        response = await self._call(
            task, "GET", "/v2/entregas/{codigo}", path, schema=DeliveryDetail
        )
        if response.status_code == 404 and _error_code(response) == "nao_encontrado":
            return None
        self._raise_for_status(response)
        return _parse(DeliveryDetail, response)

    async def get_summary(self, task: SyncTask = "resumo") -> dict[str, Any]:
        response = await self._call(task, "GET", "/v2/painel/resumo", "/v2/painel/resumo")
        self._raise_for_status(response)
        body = _json_body(response)
        if body is None:
            raise RotaCertaError(response.status_code, None, "Resumo em formato inesperado")
        return body

    async def _call(
        self,
        task: SyncTask,
        method: str,
        route: str,
        path: str,
        *,
        params: QueryParams | None = None,
        body: dict[str, Any] | None = None,
        authenticated: bool = True,
        schema: type[BaseModel] | None = None,
    ) -> httpx.Response:
        # Uma chamada lógica pode virar várias tentativas; cada uma pega vaga no limitador,
        # vira uma linha em requisicoes_externas e uma linha no log
        url = f"{path}?{httpx.QueryParams(params)}" if params else path
        attempt = failures = 0
        token_renewed = False
        while True:
            await self._limiter.acquire(TASK_PRIORITY[task])
            token = await self._valid_token() if authenticated else None
            headers = {"authorization": f"Bearer {token}"} if token else {}
            attempt += 1
            started = time.perf_counter()
            try:
                response = await self._http.request(
                    method, path, params=params, json=body, headers=headers
                )
            except httpx.TransportError as exc:
                error = type(exc).__name__
                await self._register(task, method, route, url, 0, attempt, started, error)
                failures += 1
                if failures >= settings.rc_max_attempts:
                    raise UnavailableError(0, error, f"{method} {url} sem resposta") from exc
                await asyncio.sleep(failures)
                continue

            status = response.status_code
            code = _error_code(response)
            report = None
            if schema is not None and response.is_success:
                report = format_report(schema, _json_body(response))
            await self._register(task, method, route, url, status, attempt, started, code, report)
            if schema is not None and response.is_success:
                self._track_format(method, route, report)

            if status == 429:
                pause = _retry_after(response)
                self._limiter.pause(pause)
                log.warning(f"Rate limit da API externa: envios pausados por {pause:.0f} s")
                continue
            if status >= 500:
                failures += 1
                if failures >= settings.rc_max_attempts:
                    raise UnavailableError(status, code, f"{method} {url} falhou com {status}")
                await asyncio.sleep(failures)
                continue
            if authenticated and status == 401 and code in TOKEN_REJECTED_ERRORS:
                if token_renewed:
                    self._raise_for_status(response)
                token_renewed = True
                await self._renew_rejected(token)
                continue
            if code in CONFIGURATION_ERRORS:
                log.error(
                    f"Erro de configuração na API externa ({code}): confira RC_CLIENT, "
                    "RC_LOGIN e RC_PASSWORD no .env"
                )
                raise ConfigurationError(status, code, _error_message(response))
            return response

    async def _valid_token(self) -> str:
        # O lock garante uma renovação por vez: quem chega durante uma renovação espera e
        # já recebe o token novo, sem reenviar o rc_rt antigo (o que revogaria a sessão)
        async with self._session_lock:
            token = self._token
            if token is None:
                token = await self._login()
            elif self._expires_at - time.time() < RENEW_BEFORE_SECONDS:
                token = await self._renew()
            return token

    async def _renew_rejected(self, rejected: str | None) -> None:
        async with self._session_lock:
            if self._token is None:
                await self._login()
            elif self._token == rejected:
                await self._renew()

    async def _login(self) -> str:
        credentials = {"login": settings.rc_login, "senha": settings.rc_password.get_secret_value()}
        response = await self._call(
            "sessao", "POST", "/auth/sessao", "/auth/sessao", body=credentials, authenticated=False
        )
        self._raise_for_status(response)
        return self._start_session(response, "Sessão iniciada")

    async def _renew(self) -> str:
        response = await self._call(
            "sessao", "POST", "/auth/renovar", "/auth/renovar", authenticated=False
        )
        if response.status_code == 401 and _error_code(response) == "sessao_invalida":
            log.warning("Renovação recusada (sessao_invalida): fazendo novo login")
            return await self._login()
        self._raise_for_status(response)
        return self._start_session(response, "Sessão renovada")

    def _start_session(self, response: httpx.Response, label: str) -> str:
        session = AuthSession.model_validate_json(response.content)
        self._token = session.access_token
        self._expires_at = _jwt_expiration(session.access_token)
        expires = datetime.fromtimestamp(self._expires_at, BRT)
        log.info(f"{label}: token {mask_token(self._token)}, expira às {expires:%H:%M:%S}")
        return self._token

    async def _register(
        self,
        task: SyncTask,
        method: str,
        route: str,
        url: str,
        status: int,
        attempt: int,
        started: float,
        error: str | None,
        report: dict[str, Any] | None = None,
    ) -> None:
        duration_ms = int((time.perf_counter() - started) * 1000)
        log_external_call(task, method, url, status, duration_ms, attempt, error)
        try:
            async with engine.begin() as conn:
                await external_requests.record_request(
                    conn,
                    task=task,
                    method=method,
                    route=route,
                    url=url,
                    status=status,
                    attempt=attempt,
                    duration_ms=duration_ms,
                    error=error,
                    format_report=report,
                )
        except Exception:
            # Falha ao registrar não pode derrubar a sincronização
            log.exception("Não foi possível gravar a chamada em requisicoes_externas")

    def _track_format(self, method: str, route: str, report: dict[str, Any] | None) -> None:
        # Toda requisição grava o formato em requisicoes_externas; o terminal só avisa quando muda
        if report == self.format_reports.get(route):
            return
        if report is None:
            del self.format_reports[route]
            log.info(f"Formato da API externa em {method} {route} voltou ao esperado")
            return
        self.format_reports[route] = report
        log.warning(
            f"Formato da API externa mudou em {method} {route}: {escape(describe_report(report))}"
        )

    def _raise_for_status(self, response: httpx.Response) -> None:
        if response.is_success:
            return
        code = _error_code(response)
        message = _error_message(response)
        log.error(f"API externa recusou a chamada: {response.status_code} {code} ({message})")
        raise RotaCertaError(response.status_code, code, message)


def _parse[M: BaseModel](schema: type[M], response: httpx.Response) -> M:
    try:
        return schema.model_validate_json(response.content)
    except ValidationError as exc:
        report = format_report(schema, _json_body(response))
        if report and report["faltando"]:
            detail = describe_report(report)
        else:
            first = exc.errors()[0]
            detail = f"{'.'.join(str(part) for part in first['loc'])}: {first['msg']}"
        raise FormatError(
            response.status_code,
            "formato_invalido",
            f"Resposta fora do formato esperado ({detail})",
        ) from exc


def _json_body(response: httpx.Response) -> dict[str, Any] | None:
    # O 502 intermitente vem em HTML do nginx: só lemos JSON quando o content-type diz que é
    if "json" not in response.headers.get("content-type", ""):
        return None
    try:
        data = response.json()
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _error_code(response: httpx.Response) -> str | None:
    if response.is_success:
        return None
    body = _json_body(response)
    if body is None:
        return "resposta_nao_json"
    code = body.get("erro") or body.get("detail")
    return str(code) if code else None


def _error_message(response: httpx.Response) -> str:
    body = _json_body(response) or {}
    return str(body.get("mensagem") or response.reason_phrase)


def _retry_after(response: httpx.Response) -> float:
    try:
        return float(response.headers["retry-after"])
    except (KeyError, ValueError):
        return DEFAULT_RETRY_AFTER_SECONDS


def _jwt_expiration(token: str) -> float:
    # O `exp` do JWT (sem validar assinatura: só queremos saber quando renovar)
    payload = token.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    return float(claims["exp"])
