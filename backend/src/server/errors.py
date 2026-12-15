import uuid

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from src.server.models.enums import ErrorCode
from src.server.models.request import RunError
from src.server.simulation.exceptions import SimulationError, located
from src.server.utils.logger import alert_logger, sim_logger


# The code tells the UI what happened; the status only says whose fault it is.
STATUS_BY_CODE = {
    ErrorCode.INVALID_COMBO: 400,
    ErrorCode.INVALID_DATA: 500,
    ErrorCode.NOT_ENTERED: 501,
    ErrorCode.NOT_SUPPORTED: 501,
    ErrorCode.INTERNAL: 500,
}

# An internal error's text only helps the developer; the error id finds it in the logs.
INTERNAL_DETAIL = "Unexpected error"


def new_error_id() -> str:
    return uuid.uuid4().hex[:8]


def error_response(code: ErrorCode, detail: str, error_id: str, location: dict | None = None) -> JSONResponse:
    content = {"detail": detail, "code": code.value, "error_id": error_id} | (location or {})
    return JSONResponse(status_code=STATUS_BY_CODE[code], content=jsonable_encoder(content))


def simulation_failed(request: BaseModel, error: Exception) -> JSONResponse:
    failure, error = _logged(request, error)
    return error_response(failure.code, failure.detail, failure.error_id, _location(error))


def run_failed(request: BaseModel, error: Exception) -> RunError:
    """One failed run of several (the item contribution's runs), answered inside the response instead of as an error."""
    return _logged(request, error)[0]


def _logged(request: BaseModel, error: Exception) -> tuple[RunError, SimulationError]:
    """Logs the whole request with the traceback, so every failed simulation can be replayed as a test."""
    error = located(error)
    error_id = new_error_id()
    sim_logger.error(f"[{error_id}] [{error.code.value}] {error}\nRequest: {request.json()}", exc_info=error)
    detail = error.user_message(INTERNAL_DETAIL if error.code == ErrorCode.INTERNAL else None)
    return RunError(detail=detail, code=error.code, error_id=error_id), error


def _location(error: SimulationError) -> dict:
    """Where it failed, so the UI can mark the combo action without parsing the detail."""
    location = {"action_index": error.action_index, "actor": error.actor, "origin": error.origin}
    return {key: value for key, value in location.items() if value is not None}


def unexpected_error_handler(show_internals: bool):
    async def unexpected_error(request: Request, error: Exception) -> JSONResponse:
        error_id = new_error_id()
        alert_logger.error(f"[{error_id}] {request.method} {request.url.path}: {type(error).__name__}: {error}", exc_info=error)
        detail = f"{type(error).__name__}: {error}" if show_internals else INTERNAL_DETAIL
        return error_response(ErrorCode.INTERNAL, detail, error_id)
    return unexpected_error


def add_error_handlers(app: FastAPI, show_internals: bool = False) -> None:
    """`show_internals` for the admin app: its only user is the developer."""
    # Starlette still re-raises after this handler, so uvicorn prints the traceback to the console as before.
    app.add_exception_handler(Exception, unexpected_error_handler(show_internals))
