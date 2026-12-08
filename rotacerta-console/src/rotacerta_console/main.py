import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response

from .controllers import dashboard, deliveries, external_requests, sync
from .controllers.errors import register_error_handlers
from .database import create_schema, engine
from .logger import log, log_request, setup_logging
from .services.rotacerta.client import RotaCertaClient
from .services.sync.orchestrator import SyncOrchestrator

setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    await create_schema()
    log.info("Banco pronto: tabelas e extensão unaccent verificadas")

    client = RotaCertaClient()
    orchestrator = SyncOrchestrator(client)
    app.state.orchestrator = orchestrator
    try:
        await client.verify_credentials()
        await orchestrator.start()
        yield
    finally:
        await orchestrator.stop()
        await client.aclose()
        await engine.dispose()


app = FastAPI(
    title="RotaCerta",
    description="Painel das entregas da Atacadista Vasconcelos Ltda.",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
    lifespan=lifespan,
)
register_error_handlers(app)
for router in (deliveries.router, dashboard.router, sync.router, external_requests.router):
    app.include_router(router, prefix="/api")


@app.middleware("http")
async def log_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    start = time.perf_counter()
    path = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    try:
        response = await call_next(request)
    except Exception:
        log_request(request.method, path, 500, (time.perf_counter() - start) * 1000)
        raise
    log_request(request.method, path, response.status_code, (time.perf_counter() - start) * 1000)
    return response
