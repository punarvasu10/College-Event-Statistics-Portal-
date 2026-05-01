from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.httpsredirect import HTTPSRedirectMiddleware
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import get_settings
from .database import SessionLocal, init_db
from .importers.university_excel import import_university_excel_file
from .routers import api, web
from .seed import bootstrap_admin, seed_reference_data, seed_sample_data
from .security import get_csrf_token

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:  # noqa: ARG001
    if settings.auto_create_tables:
        init_db()
        with SessionLocal() as db:
            admin = bootstrap_admin(db, settings)
            seed_reference_data(db)
            if settings.seed_sample_data:
                seed_sample_data(db, admin)
            if settings.import_university_excel_on_startup:
                excel_path = Path(settings.university_excel_path)
                if excel_path.exists():
                    import_university_excel_file(
                        db,
                        excel_path,
                        default_event_date=settings.ojas_default_event_date,
                        default_venue=settings.ojas_default_venue,
                    )
                else:
                    print(f"University Excel import skipped; file not found: {excel_path}")
    yield


def create_app() -> FastAPI:
    app = FastAPI(title=settings.app_name, version="1.1.0", lifespan=lifespan)
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret,
        same_site="lax",
        https_only=settings.is_production,
        max_age=60 * 60 * 8,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_host_list)
    if settings.force_https:
        app.add_middleware(HTTPSRedirectMiddleware)

    app.mount("/static", StaticFiles(directory="app/static"), name="static")
    app.include_router(web.router)
    app.include_router(api.router)

    @app.exception_handler(404)
    async def not_found(request: Request, exc):  # noqa: ANN001, ARG001
        return HTMLResponse(
            f"""
            <html><head><title>Not found</title></head>
            <body style='font-family: sans-serif; margin: 3rem;'>
            <h1>404 - Page not found</h1>
            <p>The requested page does not exist.</p>
            <p><a href='/dashboard'>Back to dashboard</a></p>
            </body></html>
            """,
            status_code=404,
        )

    return app


app = create_app()
