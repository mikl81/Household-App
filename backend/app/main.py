"""FastAPI app: shared core routers plus every module's router."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.router import auth_router, household_router, households_router
from app.modules import load
from app.modules.calendar.router import feed_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.arq = app.state.redis = None
    if settings.env != "test":
        from arq import create_pool

        from app.core.redis import redis_settings

        try:
            app.state.arq = await create_pool(redis_settings())
            app.state.redis = app.state.arq  # ArqRedis is a redis.asyncio.Redis
        except Exception:  # noqa: BLE001 - API still serves without Redis
            pass
    yield
    if app.state.arq is not None:
        await app.state.arq.aclose()


def create_app() -> FastAPI:
    app = FastAPI(title="Household App", version="0.1.0", lifespan=lifespan)
    load("subscribers")  # in-process subscribers register on import
    for router in (auth_router, households_router, household_router, feed_router):
        app.include_router(router)
    for module in load("router"):
        app.include_router(module.router)

    @app.get("/api/health", tags=["meta"])
    async def health():
        return {"status": "ok"}

    return app


app = create_app()
