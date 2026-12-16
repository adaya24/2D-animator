import hashlib
import hmac
import logging
import os
import time
import uuid

import redis
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field
from rq import Queue

from storage import create_storage_client

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("animation-api")

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
APP_PASSWORD = os.getenv("APP_PASSWORD")
SESSION_SECRET = os.getenv("SESSION_SECRET")
if not APP_PASSWORD or not SESSION_SECRET:
    raise RuntimeError("APP_PASSWORD and SESSION_SECRET must be configured.")

SESSION_COOKIE = "animation_session"
SESSION_MAX_AGE = 60 * 60 * 24 * 7
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
JOB_TTL_SECONDS = int(os.getenv("JOB_TTL_SECONDS", "86400"))
MAX_JOBS_PER_HOUR = int(os.getenv("MAX_JOBS_PER_HOUR", "10"))

redis_client = redis.Redis.from_url(REDIS_URL, decode_responses=True)
queue = Queue("animations", connection=redis_client)
session_signer = URLSafeTimedSerializer(SESSION_SECRET, salt="animation-session")

http_requests = Counter(
    "animation_http_requests_total",
    "HTTP requests served by the animation API.",
    ["method", "path", "status"],
)
http_request_duration = Histogram(
    "animation_http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ["method", "path"],
)

app = FastAPI(title="AI Animation Generator")
allowed_origins = [
    origin.strip()
    for origin in os.getenv("FRONTEND_ORIGIN", "").split(",")
    if origin.strip()
]
if allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )


class PromptRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


@app.middleware("http")
async def record_metrics(request: Request, call_next):
    started = time.monotonic()
    response = await call_next(request)
    route = request.scope.get("route")
    path = route.path if route else request.url.path
    if path != "/metrics":
        http_requests.labels(request.method, path, str(response.status_code)).inc()
        http_request_duration.labels(request.method, path).observe(
            time.monotonic() - started
        )
    return response


def _session_is_valid(request: Request) -> bool:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return False
    try:
        session_signer.loads(token, max_age=SESSION_MAX_AGE)
        return True
    except (BadSignature, SignatureExpired):
        return False


def _require_session(request: Request) -> None:
    if not _session_is_valid(request):
        raise HTTPException(status_code=401, detail="Please sign in.")


def _rate_limit(key: str, limit: int, window_seconds: int) -> bool:
    bucket = int(time.time() // window_seconds)
    redis_key = f"rate-limit:{key}:{bucket}"
    count = redis_client.eval(
        """
        local count = redis.call('INCR', KEYS[1])
        if count == 1 then
            redis.call('EXPIRE', KEYS[1], ARGV[1])
        end
        return count
        """,
        1,
        redis_key,
        window_seconds,
    )
    return count <= limit


def _request_ip(request: Request) -> str:
    proxy_client_ip = request.headers.get("x-client-ip")
    if proxy_client_ip:
        return proxy_client_ip
    return request.client.host if request.client else "unknown"


def _job_key(job_id: str) -> str:
    return f"animation-job:{job_id}"


def _read_job(job_id: str) -> dict[str, str] | None:
    data = redis_client.hgetall(_job_key(job_id))
    return data or None


@app.get("/")
def home():
    return {"message": "Animation API is running"}


@app.get("/health")
def health():
    redis_client.ping()
    return {"status": "ok"}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/auth/session")
def auth_session(request: Request):
    return {"authenticated": _session_is_valid(request)}


@app.post("/auth/login")
def login(request: Request, body: LoginRequest, response: Response):
    ip_digest = hashlib.sha256(_request_ip(request).encode()).hexdigest()
    if not _rate_limit(f"login:{ip_digest}", 10, 300):
        raise HTTPException(status_code=429, detail="Too many login attempts.")
    if not hmac.compare_digest(body.password, APP_PASSWORD):
        raise HTTPException(status_code=401, detail="Incorrect password.")

    response.set_cookie(
        SESSION_COOKIE,
        session_signer.dumps({"authenticated": True}),
        max_age=SESSION_MAX_AGE,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
        path="/",
    )
    return {"authenticated": True}


@app.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(
        SESSION_COOKIE,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
        path="/",
    )
    return {"authenticated": False}


@app.post("/generate", status_code=202)
def generate_animation(request: Request, body: PromptRequest):
    _require_session(request)
    prompt = body.prompt.strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="Prompt cannot be empty.")

    ip_digest = hashlib.sha256(_request_ip(request).encode()).hexdigest()
    try:
        if not _rate_limit(f"generate:{ip_digest}", MAX_JOBS_PER_HOUR, 3600):
            raise HTTPException(
                status_code=429,
                detail="Animation generation limit reached. Try again later.",
            )

        job_id = str(uuid.uuid4())
        job_data = {
            "status": "queued",
            "message": "Animation queued.",
            "code": "",
            "video_key": "",
        }
        redis_client.hset(_job_key(job_id), mapping=job_data)
        redis_client.expire(_job_key(job_id), JOB_TTL_SECONDS)
        queue.enqueue(
            "worker.process_animation_job",
            job_id,
            prompt,
            job_id=job_id,
            result_ttl=JOB_TTL_SECONDS,
            failure_ttl=JOB_TTL_SECONDS,
            job_timeout=480,
        )
    except HTTPException:
        raise
    except redis.RedisError as error:
        logger.exception("Could not enqueue animation job")
        raise HTTPException(status_code=503, detail="Job service is unavailable.") from error

    logger.info("Queued animation job %s", job_id)
    return {"job_id": job_id}


@app.get("/jobs/{job_id}")
def get_job(job_id: str, request: Request):
    _require_session(request)
    try:
        job = _read_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        result = {
            "job_id": job_id,
            "status": job.get("status", "queued"),
            "message": job.get("message", ""),
            "code": job.get("code", ""),
        }
        if job.get("status") == "completed" and job.get("video_key"):
            storage = create_storage_client(public=True)
            result["video_url"] = storage.generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": os.getenv("S3_BUCKET", "animations"),
                    "Key": job["video_key"],
                },
                ExpiresIn=3600,
            )
        return result
    except redis.RedisError as error:
        logger.exception("Could not read animation job %s", job_id)
        raise HTTPException(status_code=503, detail="Job service is unavailable.") from error
