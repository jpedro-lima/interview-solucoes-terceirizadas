import logging
from datetime import datetime

from rich.console import Console
from rich.logging import RichHandler
from rich.markup import escape
from rich.text import Text

from .config import BRT

log = logging.getLogger("rotacerta")


def _brasilia_time(moment: datetime) -> Text:
    # O container roda em UTC; a coluna de hora do log fica em Brasília, como as datas da API
    return Text(moment.astimezone(BRT).strftime("%H:%M:%S"))


def setup_logging() -> None:
    console = Console(force_terminal=True, width=150)
    handler = RichHandler(
        console=console,
        show_path=False,
        markup=True,
        rich_tracebacks=True,
        log_time_format=_brasilia_time,
    )
    logging.basicConfig(level=logging.INFO, format="%(message)s", handlers=[handler], force=True)
    # O httpx loga cada request em INFO; o nosso cliente já registra cada tentativa
    logging.getLogger("httpx").setLevel(logging.WARNING)

    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
    logging.getLogger("uvicorn.access").disabled = True


def _status_color(status: int) -> str:
    if status < 400:
        return "green"
    if status < 500:
        return "yellow"
    return "red"


PLAIN = {"highlighter": None}


def log_request(method: str, path: str, status: int, duration_ms: float) -> None:
    color = _status_color(status)
    log.info(
        f"[bold]{method}[/] {escape(path)} [{color}]{status}[/] [dim]{duration_ms:.0f} ms[/]",
        extra=PLAIN,
    )


def _external_status_color(status: int) -> str:
    # Amarelo = aviso esperado da API externa (rate limit, instabilidade, timeout/rede)
    if 200 <= status < 300:
        return "green"
    if status == 0 or status == 429 or status >= 500:
        return "yellow"
    return "red"


def log_external_call(
    task: str,
    method: str,
    url: str,
    status: int,
    duration_ms: float,
    attempt: int,
    error: str | None = None,
) -> None:
    color = _external_status_color(status)
    outcome = f"{status} {error}" if error else str(status)
    log.log(
        logging.WARNING if color == "yellow" else logging.INFO,
        f"  ↳ [bold]{method}[/] {escape(url)} [{color}]{escape(outcome)}[/] "
        f"[dim]{duration_ms:.0f} ms · tentativa {attempt} · {task}[/]",
        extra=PLAIN,
    )


def mask_token(token: str) -> str:
    return f"{token[:6]}…{token[-4:]}"
