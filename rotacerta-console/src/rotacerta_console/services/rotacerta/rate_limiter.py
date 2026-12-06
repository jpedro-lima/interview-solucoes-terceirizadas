import asyncio
import contextlib
import heapq
import itertools
import time
from collections import deque


class RateLimiter:
    def __init__(self, per_minute: int, window_seconds: float = 60.0) -> None:
        self._capacity = per_minute
        self._window = window_seconds
        # Espaço mínimo entre envios (60 s / 38 ≈ 1,6 s): sem ele, o histórico gastava as 38
        # vagas em 15 s e o sob demanda e o monitoramento esperavam até 45 s pela próxima
        self._interval = window_seconds / per_minute
        self._sent: deque[float] = deque()
        self._queue: list[tuple[int, int]] = []
        self._arrival = itertools.count()
        self._paused_until = 0.0
        self._condition = asyncio.Condition()

    def pause(self, seconds: float) -> None:
        # 429: ninguém envia nada até o Retry-After passar (insistir gera bloqueio de 300 s)
        self._paused_until = max(self._paused_until, time.monotonic() + seconds)

    async def acquire(self, priority: int) -> None:
        ticket = (priority, next(self._arrival))
        async with self._condition:
            heapq.heappush(self._queue, ticket)
            granted = False
            try:
                while not granted:
                    delay = self._delay() if self._queue[0] == ticket else None
                    if delay is not None and delay <= 0:
                        heapq.heappop(self._queue)
                        self._sent.append(time.monotonic())
                        granted = True
                    else:
                        await self._wait(delay)
            finally:
                if not granted:
                    # Cancelado na fila: sai dela sem consumir vaga
                    self._queue.remove(ticket)
                    heapq.heapify(self._queue)
                self._condition.notify_all()

    def _delay(self) -> float:
        now = time.monotonic()
        while self._sent and now - self._sent[0] >= self._window:
            self._sent.popleft()
        if self._paused_until > now:
            return self._paused_until - now
        if not self._sent:
            return 0.0
        spacing = self._sent[-1] + self._interval - now
        if len(self._sent) < self._capacity:
            return spacing
        return max(spacing, self._sent[0] + self._window - now)

    async def _wait(self, delay: float | None) -> None:
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(delay):
                await self._condition.wait()
