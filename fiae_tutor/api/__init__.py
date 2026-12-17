"""REST-API unter /api. Das Frontend spricht nur mit ihr, nie direkt mit Ollama oder Qdrant."""

import json

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ..app import Tutor
from ..errors import TutorError
from ..turns import FairQueue
from .auth import Authenticator
from .jobs import IngestJob
from .presence import Presence
from .ratelimit import RateLimiter
from .routes import router

RELEASE_SECONDS = 2
STATUS_CODES = {
    "unauthorized": 401,
    "forbidden": 403,
    "not_found": 404,
    "no_task": 404,
    "all_seen": 404,
    "index_empty": 409,
    "index_outdated": 409,
    "ingest_running": 409,
    "request_running": 409,
    "rate_limited": 429,
    "queue_full": 429,
    "no_sources": 404,
    "model_error": 502,
    "model_missing": 503,
    "ollama_offline": 503,
    "store_offline": 503,
    "auth_offline": 503,
    "timeout": 504,
}


def create_api(tutor: Tutor, authenticator: Authenticator | None = None) -> FastAPI:
    api = FastAPI(title="fiae-tutor", docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")
    api.state.tutor = tutor
    api.state.authenticator = authenticator or Authenticator(tutor.settings)
    api.state.rate_limiter = RateLimiter(tutor.settings.rate_limit_per_minute)
    api.state.presence = Presence()
    api.state.queue = FairQueue(tutor.settings.max_waiting_requests, patience=RELEASE_SECONDS)
    api.state.ingest_job = IngestJob(tutor, api.state.queue)
    api.include_router(router)

    @api.exception_handler(TutorError)
    def show_error(request: Request, error: TutorError) -> JSONResponse:
        content = {"code": error.code, "message": error.message, "retry_after": error.retry_after}
        headers = {"Retry-After": str(error.retry_after)} if error.retry_after else None
        return JSONResponse(content, STATUS_CODES.get(error.code, 500), headers)

    return api


def schema_json(api: FastAPI) -> str:
    return json.dumps(api.openapi(), ensure_ascii=False, indent=2) + "\n"
