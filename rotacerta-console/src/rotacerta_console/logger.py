import logging

from rich.console import Console
from rich.logging import RichHandler
from rich.markup import escape

log = logging.getLogger("rotacerta")


def setup_logging() -> None:
    console = Console(force_terminal=True, width=150)
    handler = RichHandler(
        console=console,
        show_path=False,
        markup=True,
        rich_tracebacks=True,
        log_time_format="%H:%M:%S",
    )
    logging.basicConfig(level=logging.INFO, format="%(message)s", handlers=[handler], force=True)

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
