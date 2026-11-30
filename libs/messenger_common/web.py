import asyncio
import json
import logging
import sys
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID, uuid4

import httpx
import jwt
from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.exc import OperationalError

from .events import Consumer, EventEnvelope, Outbox, connect_broker
from .repositories import MemoryRepository, PostgresRepository
from .settings import Settings

bearer = HTTPBearer(auto_error=False)
DB_SERVICES = {"account", "status", "chats", "notifications", "subscriptions"}
ERRORS = {
    400: ("BAD_REQUEST", "Некорректный формат"),
    401: ("UNAUTHORIZED", "Недействительные учетные данные"),
    403: ("FORBIDDEN", "Недостаточно прав"),
    404: ("NOT_FOUND", "Ресурс не найден"),
    409: ("CONFLICT", "Конфликт состояния"),
    413: ("FILE_TOO_LARGE", "Файл слишком велик"),
    422: ("VALIDATION_ERROR", "Некорректные значения"),
    500: ("INTERNAL_ERROR", "Ошибка сервиса"),
    503: ("UNAVAILABLE", "Сервис временно недоступен"),
}


class ApiError(Exception):
    def __init__(self, status, message=None):
        self.status = status
        self.message = message


def now():
    return datetime.now(timezone.utc)


def timestamp():
    return now().isoformat()


def new_id():
    return str(uuid4())


def identity(request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    if credentials is None:
        raise ApiError(401)
    try:
        claims = jwt.decode(credentials.credentials, request.app.state.settings.jwt_secret,
                            algorithms=["HS256"], options={"require": ["sub", "sid", "exp"]})
        request.state.actor = str(UUID(claims["sub"]))
        return request.state.actor
    except (jwt.PyJWTError, ValueError, TypeError):
        raise ApiError(401) from None


User = Annotated[str, Depends(identity)]
Offset = Annotated[int, Query(ge=0)]
Count = Annotated[int, Query(ge=1, le=100)]
Sort = Literal["created_at", "-created_at"]


def page(items, offset, count):
    return {"items": items[offset:offset+count], "offset": offset, "count": count, "total": len(items)}


def select_by_date(items, search, date_from, date_to, sort):
    if any(date is not None and date.tzinfo is None for date in (date_from, date_to)):
        raise ApiError(422, "Для дат требуется часовой пояс")
    if date_from is not None and date_to is not None and date_from >= date_to:
        raise ApiError(422, "date_from должно предшествовать date_to")
    selected = []
    for item in items:
        created = datetime.fromisoformat(item["created_at"])
        if search and search.casefold() not in item["text"].casefold():
            continue
        if date_from is not None and created < date_from or date_to is not None and created >= date_to:
            continue
        selected.append(item)
    return sorted(selected, key=lambda item: (item["created_at"], item["id"]), reverse=sort != "created_at")


class Context:
    def __init__(self, request):
        self.state = request.app.state
        self.settings = self.state.settings
        self.repo = self.state.repository
        self.authorization = request.headers.get("authorization", "")

    async def call(self, service, method, path, *, files=None, accepted=(200,)):
        base = getattr(self.settings, f"{service}_url")
        try:
            response = await self.state.http.request(
                method, f"{base.rstrip('/')}{path}", files=files,
                headers={"Authorization": self.authorization, "X-Messenger-Internal": "1"}, timeout=5,
            )
        except httpx.HTTPError:
            raise ApiError(503) from None
        if response.status_code not in accepted:
            raise ApiError(response.status_code if response.status_code in {403, 404, 409, 413, 422} else 503)
        try:
            return response.status_code, response.json()
        except ValueError:
            raise ApiError(503) from None

    async def members(self, chat_id):
        members = []
        while True:
            _, result = await self.call("chats", "GET", f"/api/chats/{chat_id}/members?offset={len(members)}&count=100")
            members.extend(member["user_id"] for member in result["items"])
            if len(members) >= result["total"] or not result["items"]:
                return members

    async def publish(self, event):
        try:
            await self.state.publisher.publish(event)
        except Exception:
            raise ApiError(503) from None


def context(request: Request):
    return Context(request)


Ctx = Annotated[Context, Depends(context)]


class JsonFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps({"level": record.levelname, "logger": record.name,
                           "message": record.getMessage()}, ensure_ascii=False)


def configure_logging():
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
    logging.getLogger("httpx").setLevel(logging.WARNING)


def make_app(service, router, *, settings=None, repository=None, publisher=None, http_transport=None, handle=None):
    settings = settings or Settings()
    injected = repository is not None

    @asynccontextmanager
    async def lifespan(app):
        if not injected:
            configure_logging()
        if len(settings.jwt_secret.encode()) < 32:
            raise RuntimeError("JWT_SECRET короче 32 байт. В корне проекта выполните python -m scripts.setup_env --repair-jwt")
        repo = repository
        if repo is None:
            repo = PostgresRepository(settings.database_connection()) if service in DB_SERVICES else MemoryRepository()
        app.state.repository = repo
        app.state.publisher = publisher
        connection = task = None
        try:
            async with httpx.AsyncClient(transport=http_transport, trust_env=False) as client:
                app.state.http = client
                if not injected:
                    connection, app.state.publisher, dead = await connect_broker(settings)
                    if service in {"account", "chats"}:
                        task = asyncio.create_task(Outbox(repo, app.state.publisher).run())
                    if handle is not None:
                        channel = await connection.channel()
                        await channel.set_qos(prefetch_count=1)
                        queue = await channel.declare_queue(f"messenger.{service}", durable=True)
                        await queue.consume(Consumer(service, dead, lambda event: handle(repo, settings, event)))
                yield
        finally:
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            if connection:
                await connection.close()
            if isinstance(repo, PostgresRepository):
                repo.engine.dispose()

    app = FastAPI(title=service, lifespan=lifespan)
    app.state.settings = settings
    app.include_router(router)

    @app.middleware("http")
    async def record_activity(request: Request, call_next):
        response = await call_next(request)
        actor = getattr(request.state, "actor", None)
        # A downstream request made on the user's behalf is part of the same action.
        if (actor and 200 <= response.status_code < 300
                and request.url.path.startswith("/api/")
                and request.headers.get("X-Messenger-Internal") != "1"):
            event = EventEnvelope.create("user.activity", user_id=actor)
            try:
                await asyncio.wait_for(app.state.publisher.publish(event), timeout=1)
            except Exception:
                # A completed business operation must not be retried due to presence.
                logging.getLogger(__name__).warning("activity_delivery_failed")
        return response

    @app.get("/health", include_in_schema=False)
    def health():
        repo = app.state.repository
        if isinstance(repo, PostgresRepository):
            with repo.engine.connect() as conn:
                conn.exec_driver_sql("SELECT 1")
        return {"status": "ok"}

    @app.exception_handler(ApiError)
    async def api_error(request, exc):
        code, default = ERRORS[exc.status]
        headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else None
        return JSONResponse({"code": code, "message": exc.message or default}, exc.status, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def validation(request, exc):
        malformed = any(
            item["type"] == "json_invalid" or item["loc"][0] == "path"
            for item in exc.errors()
        )
        status = 400 if malformed else 422
        return await api_error(request, ApiError(status))

    @app.exception_handler(OperationalError)
    async def unavailable(request, exc):
        return await api_error(request, ApiError(503))

    @app.exception_handler(Exception)
    async def unexpected(request, exc):
        logging.getLogger(__name__).error("request_failed %s", type(exc).__name__)
        return await api_error(request, ApiError(500))

    return app
