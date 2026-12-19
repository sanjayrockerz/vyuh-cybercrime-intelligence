"""VYUH Phase 1 FastAPI entrypoint."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router as api_router
from app.core.config import get_settings
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.services.seed import ensure_dev_seed_data


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    if settings.vyuh_env == "development":
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            ensure_dev_seed_data(db)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="VYUH Cybercrime Intelligence API (Phase 1)",
        version="0.1.0",
        description="TN Police Hackathon Phase 1 prototype. Not for production use.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health():
        return {
            "status": "ok",
            "environment": settings.vyuh_env,
            "dev_auth_active": settings.is_dev_auth_active,
            "external_messaging_enabled": (
                settings.whatsapp_cloud_api_enabled or settings.telegram_bot_api_enabled
            ),
        }

    @app.get("/ready")
    def ready():
        from fastapi import HTTPException
        from sqlalchemy import text

        try:
            with SessionLocal() as db:
                db.execute(text("SELECT 1"))
            return {"status": "ready", "database": "connected"}
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"Database not ready: {exc}")

    app.include_router(api_router)
    from app.api.webhooks import router as webhook_router
    app.include_router(webhook_router)
    from app.api.engagements import router as engagement_router
    app.include_router(engagement_router)
    from app.api.engagements import conv_router
    app.include_router(conv_router)
    from app.api.profiles import router as profile_router
    app.include_router(profile_router)
    from app.api.exports import router as export_router
    app.include_router(export_router)
    return app


app = create_app()
