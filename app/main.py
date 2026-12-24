from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import init_db, close_db, get_pool, get_connection
from app.storage import router as storage_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    await init_db()
    yield
    await close_db()


app = FastAPI(
    title=settings.app_name,
    description="The Postgres development platform",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(storage_router)


@app.get("/health")
async def health() -> JSONResponse:
    """Health check endpoint."""
    try:
        async with get_connection() as conn:
            await conn.fetchval("SELECT 1")
        return JSONResponse(
            content={"status": "healthy", "database": "connected"}
        )
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "database": "disconnected", "error": str(e)}
        )


@app.get("/")
async def root() -> JSONResponse:
    """Root endpoint."""
    return JSONResponse(
        content={
            "name": settings.app_name,
            "version": "0.1.0",
            "description": "The Postgres development platform"
        }
    )


@app.get("/status")
async def status() -> JSONResponse:
    """Status endpoint with detailed application state."""
    try:
        pool = get_pool()
        pool_initialized = pool is not None
        if pool_initialized:
            pool_size = pool.min_size
            pool_max = pool.max_size
        else:
            pool_size = 0
            pool_max = settings.database_pool_size
        return JSONResponse(
            content={
                "name": settings.app_name,
                "version": "0.1.0",
                "description": "The Postgres development platform",
                "pool_initialized": pool_initialized,
                "pool_min_size": pool_size,
                "pool_max_size": pool_max,
            }
        )
    except RuntimeError:
        # Pool not initialized yet; report known config state
        return JSONResponse(
            content={
                "name": settings.app_name,
                "version": "0.1.0",
                "description": "The Postgres development platform",
                "pool_initialized": False,
                "pool_min_size": 0,
                "pool_max_size": settings.database_pool_size,
            }
        )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.host, port=settings.port)
