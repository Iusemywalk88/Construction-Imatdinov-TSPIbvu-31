from fastapi import FastAPI

from app.api.routes import health
from app.config import Settings
from app.db.session import make_engine, make_session_factory


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or Settings.from_env()
    engine = make_engine(resolved.database_url)
    application = FastAPI(title="Онлайн-курсы с проверкой заданий", version="0.2.0")
    application.state.settings = resolved
    application.state.engine = engine
    application.state.session_factory = make_session_factory(engine)
    application.include_router(health.router)
    return application


app = create_app()
