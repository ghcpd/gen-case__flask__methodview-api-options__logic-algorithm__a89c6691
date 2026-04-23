from __future__ import annotations

import typing as t
from datetime import datetime
from datetime import timezone
from functools import wraps

from celery.result import AsyncResult
from flask import Blueprint
from flask import abort
from flask import request
from flask.views import MethodView

from . import tasks

bp = Blueprint("tasks", __name__, url_prefix="/tasks")


def _utcnow() -> str:
    """Return the current UTC time as an ISO 8601 string."""
    return datetime.now(timezone.utc).isoformat()


def validate_required_fields(
    fields: dict[str, type],
) -> t.Callable[[t.Callable[..., t.Any]], t.Callable[..., t.Any]]:
    """Decorator factory that validates required form fields and their types
    before the view function executes. Returns 422 on validation failure.
    """

    def decorator(f: t.Callable[..., t.Any]) -> t.Callable[..., t.Any]:
        @wraps(f)
        def wrapper(*args: t.Any, **kwargs: t.Any) -> t.Any:
            errors: list[str] = []
            for field_name, field_type in fields.items():
                value = request.form.get(field_name, type=field_type)
                if value is None:
                    raw = request.form.get(field_name)
                    if raw is None:
                        errors.append(f"Missing required field: {field_name}")
                    else:
                        errors.append(
                            f"Invalid type for field '{field_name}': "
                            f"expected {field_type.__name__}"
                        )
            if errors:
                return {
                    "status": "error",
                    "errors": errors,
                    "timestamp": _utcnow(),
                }, 422
            return f(*args, **kwargs)

        return wrapper

    return decorator


def api_response(
    data: dict[str, object],
    status: str = "ok",
    status_code: int = 200,
) -> tuple[dict[str, object], int]:
    """Wrap a data payload in a standard API response envelope with metadata."""
    envelope: dict[str, object] = {
        "status": status,
        "data": data,
        "timestamp": _utcnow(),
    }
    return envelope, status_code


class TaskResultView(MethodView):
    """Retrieve the result of a previously submitted Celery task.

    GET /tasks/result/<id> - Returns task status and result value.
    """

    def get(self, id: str) -> tuple[dict[str, object], int]:
        result = AsyncResult(id)
        ready = result.ready()
        data: dict[str, object] = {
            "task_id": id,
            "ready": ready,
            "successful": result.successful() if ready else None,
            "value": result.get() if ready else result.result,
        }
        return api_response(data)


class AddTaskView(MethodView):
    """Submit an addition task to the Celery worker queue.

    POST /tasks/add - Requires form fields 'a' and 'b' (integers).
    """

    decorators = [validate_required_fields({"a": int, "b": int})]

    def post(self) -> tuple[dict[str, object], int]:
        a = request.form.get("a", type=int)
        b = request.form.get("b", type=int)
        result = tasks.add.delay(a, b)
        return api_response(
            {"result_id": result.id, "operation": "add", "operands": [a, b]},
            status_code=202,
        )


class BlockTaskView(MethodView):
    """Submit a blocking task to the Celery worker queue.

    POST /tasks/block - No parameters required.
    """

    def post(self) -> tuple[dict[str, object], int]:
        result = tasks.block.delay()
        return api_response(
            {"result_id": result.id, "operation": "block"},
            status_code=202,
        )


class ProcessTaskView(MethodView):
    """Submit a long-running process task to the Celery worker queue.

    POST /tasks/process - Requires form field 'total' (integer).
    """

    decorators = [validate_required_fields({"total": int})]

    def post(self) -> tuple[dict[str, object], int]:
        total = request.form.get("total", type=int)
        result = tasks.process.delay(total=total)
        return api_response(
            {"result_id": result.id, "operation": "process", "total": total},
            status_code=202,
        )


class TaskHealthView(MethodView):
    """Health check endpoint for the task subsystem.

    GET /tasks/health - Returns service health information.
    """

    def get(self) -> tuple[dict[str, object], int]:
        return api_response(
            {
                "service": "task_app",
                "version": "1.0",
                "endpoints": [
                    "/tasks/result/<id>",
                    "/tasks/add",
                    "/tasks/block",
                    "/tasks/process",
                    "/tasks/health",
                ],
            }
        )


# Register class-based views with the blueprint
bp.add_url_rule(
    "/result/<id>", view_func=TaskResultView.as_view("result")
)
bp.add_url_rule("/add", view_func=AddTaskView.as_view("add"))
bp.add_url_rule("/block", view_func=BlockTaskView.as_view("block"))
bp.add_url_rule("/process", view_func=ProcessTaskView.as_view("process"))
bp.add_url_rule("/health", view_func=TaskHealthView.as_view("health"))
