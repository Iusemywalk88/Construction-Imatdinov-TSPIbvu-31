from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.domain.errors import (
    AuthenticationError,
    ConflictError,
    DomainError,
    ForbiddenError,
    NotFoundError,
)

PROBLEM_JSON = "application/problem+json"
PROBLEM_SCHEMA_NAME = "Problem"
PROBLEM_REF: dict[str, Any] = {"$ref": f"#/components/schemas/{PROBLEM_SCHEMA_NAME}"}
PROBLEM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["type", "title", "status"],
    "properties": {
        "type": {"type": "string"},
        "title": {"type": "string"},
        "status": {"type": "integer"},
        "detail": {"type": "string"},
        "instance": {"type": "string"},
    },
}
PROBLEM_CODES = {
    "401": "Требуется действующий токен",
    "403": "Недостаточно прав",
    "404": "Объект не найден",
    "409": "Конфликт с текущим состоянием",
    "422": "Нарушено правило предметной области",
}
HTTP_METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")


class Problem(BaseModel):
    type: str = "about:blank"
    title: str
    status: int
    detail: str | None = None
    instance: str | None = None


def problem_status(error: DomainError) -> int:
    if isinstance(error, NotFoundError):
        return HTTPStatus.NOT_FOUND
    if isinstance(error, ConflictError):
        return HTTPStatus.CONFLICT
    if isinstance(error, ForbiddenError):
        return HTTPStatus.FORBIDDEN
    if isinstance(error, AuthenticationError):
        return HTTPStatus.UNAUTHORIZED
    return HTTPStatus.UNPROCESSABLE_ENTITY


def problem_response(
    status: int, detail: str, instance: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    body = Problem(title=HTTPStatus(status).phrase, status=status, detail=detail, instance=instance)
    return JSONResponse(
        status_code=status,
        content=body.model_dump(exclude_none=True),
        media_type=PROBLEM_JSON,
        headers=headers,
    )


async def domain_error_handler(request: Request, error: Exception) -> JSONResponse:
    failure = error if isinstance(error, DomainError) else DomainError(str(error))
    return problem_response(problem_status(failure), str(failure), request.url.path)


async def http_error_handler(request: Request, error: Exception) -> JSONResponse:
    status = getattr(error, "status_code", HTTPStatus.INTERNAL_SERVER_ERROR)
    detail = getattr(error, "detail", HTTPStatus(int(status)).phrase)
    headers = getattr(error, "headers", None)
    return problem_response(int(status), str(detail), request.url.path, headers)


async def validation_error_handler(request: Request, error: Exception) -> JSONResponse:
    return problem_response(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        "Тело запроса не соответствует схеме",
        request.url.path,
    )


def install_problem_handlers(application: FastAPI) -> None:
    application.add_exception_handler(DomainError, domain_error_handler)
    application.add_exception_handler(StarletteHTTPException, http_error_handler)
    application.add_exception_handler(RequestValidationError, validation_error_handler)


def _document_operation(operation: dict[str, Any]) -> None:
    responses = operation.setdefault("responses", {})
    for code, response in responses.items():
        if code.startswith(("4", "5")) and isinstance(response, dict):
            response["content"] = {PROBLEM_JSON: {"schema": PROBLEM_REF}}
    for code, description in PROBLEM_CODES.items():
        responses.setdefault(
            code,
            {"description": description, "content": {PROBLEM_JSON: {"schema": PROBLEM_REF}}},
        )
    if "requestBody" in operation:
        responses.setdefault(
            "400",
            {
                "description": "Тело запроса не удалось разобрать",
                "content": {PROBLEM_JSON: {"schema": PROBLEM_REF}},
            },
        )


def document_problems(schema: dict[str, Any]) -> None:
    components = schema.setdefault("components", {})
    schemas = components.setdefault("schemas", {})
    schemas[PROBLEM_SCHEMA_NAME] = PROBLEM_SCHEMA
    for item in (schema.get("paths") or {}).values():
        for method, operation in (item or {}).items():
            if method in HTTP_METHODS and isinstance(operation, dict):
                _document_operation(operation)


class ProblemAwareFastAPI(FastAPI):
    def openapi(self) -> dict[str, Any]:
        cached = self.openapi_schema is not None
        schema = super().openapi()
        if not cached:
            document_problems(schema)
        return schema
