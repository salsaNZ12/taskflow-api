from fastapi import Depends, FastAPI

from app.api import account, audit_logs, auth, health, members, projects, tasks, users
from app.core.config import get_settings
from app.core.logging import RequestLoggingMiddleware, configure_logging
from app.core.metrics import MetricsMiddleware
from app.core.metrics import router as metrics_router
from app.core.rate_limit import rate_limit_auth


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )
    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(MetricsMiddleware)  # added last = outermost, so it sees the 500s
    app.include_router(health.router)
    app.include_router(metrics_router)
    # Rate limiting is attached here so the auth routes themselves stay unchanged.
    app.include_router(auth.router, dependencies=[Depends(rate_limit_auth)])
    app.include_router(users.router)
    app.include_router(account.router, dependencies=[Depends(rate_limit_auth)])
    app.include_router(members.router)
    app.include_router(audit_logs.router)
    app.include_router(projects.router)
    app.include_router(tasks.project_tasks_router)
    app.include_router(tasks.router)
    return app


app = create_app()
