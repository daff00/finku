from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from slowapi.middleware import SlowAPIASGIMiddleware

from app.api.routes import (
    accounts,
    analytics,
    auth,
    exchange_rate,
    imports,
    transactions,
)
from app.core.config import settings
from app.core.dependencies import DbSession
from app.core.exceptions import register_exception_handlers
from app.core.logging import LoggingMiddleware, setup_logging
from app.core.origin import OriginValidationMiddleware
from app.core.rate_limit import limiter

# setup logging first
setup_logging()


def create_app(environment: str | None = None) -> FastAPI:
    is_production = (
        environment or settings.ENVIRONMENT
    ).casefold() == "production"

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logger.info("🚀 Finku API started")
        if not is_production:
            logger.info("📄 Docs available at /docs")
        logger.info(f"🗄️  Database: {settings.DATABASE_URL}")
        yield
        logger.info("👋 Finku API shutting down")

    app = FastAPI(
        title="Finku API",
        version="1.0.0",
        description="Personal finance tracker — track all your Indonesian bank accounts in one place",
        docs_url=None if is_production else "/docs",
        redoc_url=None if is_production else "/redoc",
        openapi_url=None if is_production else "/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(SlowAPIASGIMiddleware)
    app.add_middleware(LoggingMiddleware)
    app.add_middleware(OriginValidationMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.limiter = limiter
    register_exception_handlers(app)

    app.include_router(accounts.router, prefix="/api/v1")
    app.include_router(transactions.router, prefix="/api/v1")
    app.include_router(analytics.router, prefix="/api/v1")
    app.include_router(imports.router, prefix="/api/v1")
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(exchange_rate.router, prefix="/api/v1")

    @app.get("/")
    def root():
        return {
            "message": "Finku API is running 🚀",
            "version": "1.0.0",
            "docs": None if is_production else "/docs",
        }

    @app.get("/health")
    @limiter.exempt
    def health_check(db: DbSession):
        try:
            db.execute(text("SELECT 1"))
        except SQLAlchemyError:
            return JSONResponse(
                status_code=503,
                content={"status": "unhealthy", "database": "disconnected"},
            )

        return {
            "status": "healthy",
            "database": "connected",
        }

    return app


app = create_app()
