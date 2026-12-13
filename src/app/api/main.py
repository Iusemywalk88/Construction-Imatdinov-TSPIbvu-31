from fastapi import FastAPI

from app.adapters.clock import SystemClock
from app.adapters.notifications import LoggingNotifier, RetryingNotifier
from app.adapters.passwords import Argon2PasswordHasher
from app.adapters.tokens import JwtAccessTokens
from app.api.deps import Container
from app.api.problems import ProblemAwareFastAPI, install_problem_handlers
from app.api.routes import auth, courses, enrollments, health, submissions, users
from app.config import Settings
from app.db.session import make_engine, make_session_factory
from app.domain.events import AuditObserver, NotificationObserver, SubmissionEventBus
from app.domain.penalties import DailyPercentPenalty
from app.domain.score_policy import WeightedScorePolicy

DAILY_PENALTY_PERCENT = 10


def build_container(settings: Settings) -> Container:
    clock = SystemClock()
    audit = AuditObserver()
    notifier = SubmissionEventBus(
        [NotificationObserver(RetryingNotifier(LoggingNotifier())), audit]
    )
    return Container(
        clock=clock,
        passwords=Argon2PasswordHasher(),
        tokens=JwtAccessTokens(settings.secret_key, settings.token_ttl_seconds, clock),
        notifier=notifier,
        penalty=DailyPercentPenalty(DAILY_PENALTY_PERCENT),
        scores=WeightedScorePolicy(),
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or Settings.from_env()
    engine = make_engine(resolved.database_url)
    application = ProblemAwareFastAPI(title="Онлайн-курсы с проверкой заданий", version="0.4.0")
    application.state.settings = resolved
    application.state.engine = engine
    application.state.session_factory = make_session_factory(engine)
    application.state.container = build_container(resolved)
    install_problem_handlers(application)
    application.include_router(auth.router)
    application.include_router(courses.router)
    application.include_router(enrollments.router)
    application.include_router(submissions.router)
    application.include_router(users.router)
    application.include_router(health.router)
    return application


app = create_app()
