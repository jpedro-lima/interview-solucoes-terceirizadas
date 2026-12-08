import asyncio
import contextlib
import functools
import time
from collections import deque
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

from rich.markup import escape

from ...config import BRT, settings
from ...database import engine
from ...logger import log
from ...models import sync_state
from ...models.external_requests import SyncTask
from ..rotacerta.client import ConfigurationError, RotaCertaClient, RotaCertaError
from . import history, monitor, summary
from .backfill import Backfill
from .history import HistoryQueue
from .monitor import MonitorCycle

CONFIGURATION_PAUSE_SECONDS = 60
MAX_CONFIGURATION_FAILURES = 3
RETRY_AFTER_FAILURE_SECONDS = 5
HISTORY_IDLE_SECONDS = 5
RECENT_ERRORS_KEPT = 20


class SyncStatus(StrEnum):
    ACTIVE = "ativa"
    PAUSED = "pausada"
    LOCKED = "travada"


@dataclass(frozen=True)
class RecentError:
    task: SyncTask
    message: str
    at: datetime


class ConfigurationGate:
    """Pausa e trava a sincronização em erro de configuração (plano 1.3)."""

    def __init__(self, on_lock: Callable[[], None]) -> None:
        self.status = SyncStatus.ACTIVE
        self.error: ConfigurationError | None = None
        self.since: datetime | None = None
        self._failures = 0
        self._resume_at = 0.0
        self._on_lock = on_lock

    async def wait(self) -> None:
        # Toda tarefa passa por aqui antes de cada passo; o primeiro a acordar reabre
        while self.status is SyncStatus.PAUSED:
            remaining = self._resume_at - time.monotonic()
            if remaining <= 0:
                self.status = SyncStatus.ACTIVE
            else:
                await asyncio.sleep(remaining)

    def report_failure(self, exc: ConfigurationError) -> None:
        # Várias tarefas falham juntas: só o primeiro erro de cada rodada conta
        if self.status is not SyncStatus.ACTIVE:
            return
        self._failures += 1
        self.error = exc
        self.since = self.since or datetime.now(BRT)
        if self._failures >= MAX_CONFIGURATION_FAILURES:
            self.status = SyncStatus.LOCKED
            log.error(
                f"Sincronização travada depois de {self._failures} erros de configuração seguidos"
                f" ({exc.code}). Corrija RC_CLIENT, RC_LOGIN e RC_PASSWORD no .env e suba a API"
                " de novo: docker compose up -d api"
            )
            self._on_lock()
            return
        self.status = SyncStatus.PAUSED
        self._resume_at = time.monotonic() + CONFIGURATION_PAUSE_SECONDS
        log.error(
            f"Sincronização pausada por {CONFIGURATION_PAUSE_SECONDS} s: erro de configuração"
            f" ({exc.code}), {self._failures} de {MAX_CONFIGURATION_FAILURES} antes de travar"
        )

    def report_success(self) -> None:
        if self.status is SyncStatus.LOCKED or self._failures == 0:
            return
        log.info("A API externa voltou a aceitar a configuração: sincronização retomada")
        self.status = SyncStatus.ACTIVE
        self.error = None
        self.since = None
        self._failures = 0


class SyncOrchestrator:
    def __init__(self, client: RotaCertaClient) -> None:
        self._client = client
        self.gate = ConfigurationGate(on_lock=self._halt)
        self.last_cycle: MonitorCycle | None = None
        self.recent_errors: deque[RecentError] = deque(maxlen=RECENT_ERRORS_KEPT)
        self._tasks: list[asyncio.Task[None]] = []
        self._on_demand: dict[str, asyncio.Task[bool | None]] = {}
        self._wake = asyncio.Event()
        self._cycle_running = False

    async def start(self) -> None:
        async with engine.begin() as conn:
            state = await sync_state.get_or_create_state(conn)
        if state["carga_inicial_concluida"]:
            log.info("Carga inicial já concluída numa subida anterior")
        else:
            self._spawn("carga_inicial", self._backfill_loop())
        self._spawn("monitoramento", self._monitor_loop())
        self._spawn("historico", self._history_loop())

    async def stop(self) -> None:
        self._halt()
        await asyncio.gather(*self._tasks, *self._on_demand.values(), return_exceptions=True)

    @property
    def format_reports(self) -> dict[str, dict[str, Any]]:
        return self._client.format_reports

    def trigger_cycle(self) -> bool:
        """Antecipa o próximo ciclo do monitoramento. False se já houver um rodando."""
        if self._cycle_running:
            return False
        self._wake.set()
        return True

    async def request_history(self, tracking_code: str) -> None:
        """Sob demanda: busca o histórico agora e espera até SYNC_ON_DEMAND_WAIT_SECONDS."""
        if self.gate.status is not SyncStatus.ACTIVE:
            return
        task = self._on_demand.get(tracking_code)
        if task is None:
            fetch = functools.partial(
                history.fetch_history, self._client, tracking_code, "sob_demanda"
            )
            task = asyncio.create_task(
                self._guarded("sob_demanda", fetch), name=f"sync-sob_demanda-{tracking_code}"
            )
            task.add_done_callback(_log_crash)
            task.add_done_callback(lambda _: self._on_demand.pop(tracking_code, None))
            self._on_demand[tracking_code] = task
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(asyncio.shield(task), settings.sync_on_demand_wait_seconds)

    def _spawn(self, name: str, coro: Coroutine[Any, Any, None]) -> None:
        task = asyncio.create_task(coro, name=f"sync-{name}")
        task.add_done_callback(_log_crash)
        self._tasks.append(task)

    def _halt(self) -> None:
        for task in [*self._tasks, *self._on_demand.values()]:
            task.cancel()

    async def _backfill_loop(self) -> None:
        backfill = Backfill(self._client)
        while True:
            done = await self._guarded("carga_inicial", backfill.step)
            if done:
                return
            if done is None:
                await asyncio.sleep(RETRY_AFTER_FAILURE_SECONDS)

    async def _monitor_loop(self) -> None:
        while True:
            self._cycle_running = True
            cycle = await self._guarded(
                "monitoramento", functools.partial(monitor.run_cycle, self._client)
            )
            if cycle is not None:
                self.last_cycle = cycle
                await self._guarded(
                    "resumo",
                    functools.partial(summary.copy_summary, self._client, cycle.started_at),
                )
            self._cycle_running = False
            await self._wait_next_cycle()

    async def _history_loop(self) -> None:
        queue = HistoryQueue(self._client)
        while True:
            fetched = await self._guarded("historico", queue.step)
            if fetched is None:
                await asyncio.sleep(RETRY_AFTER_FAILURE_SECONDS)
            elif not fetched:
                await asyncio.sleep(HISTORY_IDLE_SECONDS)

    async def _wait_next_cycle(self) -> None:
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(settings.sync_interval_seconds):
                await self._wake.wait()
        self._wake.clear()

    async def _guarded[T](self, task: SyncTask, work: Callable[[], Awaitable[T]]) -> T | None:
        # Único lugar que decide o que fazer com uma falha: as tarefas só repetem ou seguem.
        # Devolve None quando o passo falhou
        await self.gate.wait()
        try:
            result = await work()
        except Exception as exc:
            self._register_failure(task, exc)
            return None
        self.gate.report_success()
        return result

    def _register_failure(self, task: SyncTask, exc: Exception) -> None:
        message = _describe(exc)
        self.recent_errors.appendleft(RecentError(task, message, datetime.now(BRT)))
        if isinstance(exc, ConfigurationError):
            self.gate.report_failure(exc)
        elif isinstance(exc, RotaCertaError):
            log.warning(f"Sincronização ({task}): {escape(message)}; tenta de novo em seguida")
        else:
            log.error(f"Sincronização ({task}): erro inesperado", exc_info=exc)


def _describe(exc: Exception) -> str:
    if isinstance(exc, RotaCertaError):
        return f"{exc.status} {exc.code}: {exc}"
    return f"{type(exc).__name__}: {exc}"


def _log_crash(task: asyncio.Task[Any]) -> None:
    # Rede de segurança: uma tarefa não pode morrer calada
    if not task.cancelled() and (exc := task.exception()) is not None:
        log.error(f"Tarefa {task.get_name()} parou com erro", exc_info=exc)
