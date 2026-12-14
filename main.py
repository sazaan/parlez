import os
import math
import time
import uuid
import secrets
import asyncio
import datetime
import urllib.parse
import logging
import logging.handlers
import re
import base64
import hashlib
import hmac
import json
from dataclasses import asdict, replace
from typing import Optional
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Depends, Response, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, StreamingResponse, RedirectResponse
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

from opentelemetry import propagate, trace
from opentelemetry.trace import SpanKind, Status, StatusCode
from observability import (
    OBSERVABILITY,
    configure_json_logging,
    get_tracer,
    initialize_tracing,
    log_event,
    metrics_bytes,
    metrics_content_type,
    observe_ai_call,
    observe_http_request,
    record_database_health,
    reset_request_context,
    route_service_class,
    safe_route,
    set_request_context,
    valid_correlation_id,
)

configure_json_logging()
tracer = initialize_tracing()
logger = logging.getLogger("allo")

import httpx
import bcrypt
import jwt
import pyotp
import qrcode
from cryptography.fernet import Fernet, InvalidToken
from qrcode.image.svg import SvgPathImage
import db
from email_validator import validate_email, EmailNotValidError
from sqlalchemy.exc import IntegrityError
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

JWT_SECRET = os.getenv('JWT_SECRET')
if not JWT_SECRET:
    raise RuntimeError("JWT_SECRET environment variable is required. Set it in .env file.")
if len(JWT_SECRET) < 32:
    raise RuntimeError("JWT_SECRET must be at least 32 characters long. Generate one with: openssl rand -hex 32")
JWT_ALGORITHM = 'HS256'
TOKEN_EXPIRY_HOURS = int(os.getenv('TOKEN_EXPIRY_HOURS', '24'))

# Cookie security: disable secure flag for local HTTP dev by setting COOKIE_SECURE=false
COOKIE_SECURE = os.getenv('COOKIE_SECURE', 'true').lower() in ('1', 'true', 'yes')
COOKIE_SAMESITE = os.getenv('COOKIE_SAMESITE', 'lax')

# The admin URL stays on this origin. Changing the path is only a discovery
# deterrent; authorization is enforced independently on every admin API.
ADMIN_PATH = os.getenv("ADMIN_PATH", "/allo-admin").strip() or "/allo-admin"
if (
    not ADMIN_PATH.startswith("/")
    or ADMIN_PATH == "/"
    or ADMIN_PATH in {"/api", "/login", "/static"}
    or not re.fullmatch(r"/[A-Za-z0-9/_-]+", ADMIN_PATH)
    or ADMIN_PATH.startswith("/api/")
):
    logger.error("Invalid ADMIN_PATH; using /allo-admin")
    ADMIN_PATH = "/allo-admin"
if ADMIN_PATH != "/" and ADMIN_PATH.endswith("/"):
    ADMIN_PATH = ADMIN_PATH.rstrip("/")

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "").strip()
ADMIN_PASSWORD_HASH = os.getenv("ADMIN_PASSWORD_HASH", "").strip()
ADMIN_SESSION_SECRET = os.getenv("ADMIN_SESSION_SECRET", "").strip()
# MFA is optional and configured from the admin panel. Legacy ADMIN_TOTP_SECRET
# values are intentionally ignored so bootstrap sign-in only needs a password.
try:
    ADMIN_SESSION_TTL_MINUTES = max(5, min(60, int(os.getenv("ADMIN_SESSION_TTL_MINUTES", "15"))))
except ValueError:
    ADMIN_SESSION_TTL_MINUTES = 15
ADMIN_PASSWORD_HASH_VALID = bool(
    re.fullmatch(r"\$2[aby]\$\d{2}\$[./A-Za-z0-9]{53}", ADMIN_PASSWORD_HASH)
)
ADMIN_AUTH_CONFIGURED = bool(
    ADMIN_USERNAME
    and ADMIN_PASSWORD_HASH_VALID
    and len(ADMIN_SESSION_SECRET) >= 32
)
if any((ADMIN_USERNAME, ADMIN_PASSWORD_HASH, ADMIN_SESSION_SECRET)) and not ADMIN_AUTH_CONFIGURED:
    logger.error("Admin panel is disabled: configure ADMIN_USERNAME, ADMIN_PASSWORD_HASH, and ADMIN_SESSION_SECRET")

from courses import conversation_scenarios, COURSE_CATALOG, COURSE_LEVEL_CATALOG
from courses.validation import validate_catalog, validate_course
from engine import build_system_prompt, detect_mode, find_lesson_context, LEVEL_NAMES

# Task 4.3 (A3 fix): build a {lesson_id: (course, unit, lesson)} index once
# at import time so handlers don't do full nested scans of all courses ×
# units × lessons on every request.
LESSON_INDEX: dict = {}
for _c in COURSE_CATALOG.values():
    for _u in _c.units:
        for _l in _u.lessons:
            LESSON_INDEX[_l.id] = (_c, _u, _l)

COURSE_DATA_ISSUES = validate_catalog(COURSE_CATALOG)
for _level, _issues in COURSE_DATA_ISSUES.items():
    logger.error("Course %s failed startup content validation: %s", _level, _issues[:10])


def serialize_lesson(lesson, course=None, unit=None) -> dict:
    """Task 4.3: one helper for the duplicated lesson-serialization
    dict-comprehension that was previously copy-pasted across endpoints.
    Pass course/unit when you have them; otherwise they're looked up in
    LESSON_INDEX (cheaper than re-walking the tree)."""
    if course is None or unit is None:
        hit = LESSON_INDEX.get(lesson.id)
        if hit is not None:
            course, unit, _ = hit
    return {
        'id': lesson.id,
        'title': lesson.title,
        'titleFr': lesson.titleFr,
        'description': lesson.description,
        'objectives': lesson.objectives,
        'skillTags': lesson.skillTags,
        'transferTask': lesson.transferTask,
        'selfCheck': lesson.selfCheck,
        'estimatedMinutes': lesson.estimatedMinutes,
        'vocabulary': [{'fr': v.fr, 'en': v.en, 'ipa': v.ipa, 'example': v.example} for v in lesson.vocabulary] if lesson.vocabulary else [],
        'grammar': [{'title': g.title, 'explanation': g.explanation, 'examples': [{'fr': e.fr, 'en': e.en} for e in g.examples]} for g in lesson.grammar] if lesson.grammar else [],
        'dialogue': [{'speaker': d.speaker, 'name': d.name, 'fr': d.fr, 'en': d.en} for d in lesson.dialogue] if lesson.dialogue else [],
        'culturalNote': lesson.culturalNote,
    }

from engine.exercises import check_answer
from engine.flashcards import create_flashcard, review_flashcard, get_due_cards, get_review_stats
from engine.practice import generate_vocab_quiz, generate_conj_quiz, generate_fill_blank_vocab, categorize_vocabulary, get_word_of_day
from engine.adaptive import analyze_weak_areas, get_difficulty_adjustments, build_adaptive_prompt_addition
from engine.content_ingestion import process_french_content
from engine.writing import build_writing_correction_prompt, parse_correction_response, format_correction_for_display
from engine.rewards import award as award_reward, utc_day as reward_day, BADGES as REWARD_BADGES, DAILY_XP_CAP
from engine.moderation import sanitize_output, check_output, SAFE_REPLY
from mock_tests import mock_tests, get_test
from mock_tests.data import (
    get_practice_set_questions,
    get_short_practice_question_count,
    get_section_sets,
    get_all_section_sets,
    get_task,
    PRACTICE_SETS_COUNT,
)
from mock_tests.preparation import get_exam_preparation, get_exam_study_plan
from courses.attributed_content import ATTRIBUTED_CATALOG
from courses.assessment import public_items as placement_items, evaluate as evaluate_placement
from courses.checkpoints import build_checkpoint, grade_checkpoint, PASS_PERCENT
from mock_tests.formats import EXAM_FORMATS, public_format
from mock_tests.original_items import get_items as get_practice_items, grade as grade_practice, SPEC_SOURCES
from mock_tests.resources import public_resources as public_practice_resources
from mock_tests.tasks import public_tasks as public_exam_tasks, check_response as check_exam_response
import payments

def build_limiter(redis_url: str | None = None) -> Limiter:
    """Create a rate limiter. Use Redis storage when a URL is provided."""
    if redis_url:
        return Limiter(key_func=get_remote_address, storage_uri=redis_url)
    return Limiter(key_func=get_remote_address)


REDIS_URL = os.getenv("REDIS_URL")
METRICS_ENABLED = os.getenv("METRICS_ENABLED", "false").lower() in {"1", "true", "yes"}
METRICS_TOKEN = os.getenv("METRICS_TOKEN", "").strip()
limiter = build_limiter(REDIS_URL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and graceful shutdown."""
    # Uvicorn's CLI configures logging after importing this module; reapply the
    # privacy-safe JSON formatter at startup for the python main.py entrypoint.
    configure_json_logging()
    if ADMIN_AUTH_CONFIGURED:
        storage.seed_admin_account(ADMIN_USERNAME, ADMIN_PASSWORD_HASH, "owner")
    log_event("application.startup", service="allo")
    try:
        yield
    finally:
        log_event("application.shutdown", service="allo")
        try:
            storage.close()
        except Exception as exc:
            logger.exception(
                "Database engine shutdown failed",
                extra={"event_name": "application.shutdown.database_error", "event_fields": {"error_type": type(exc).__name__}},
            )
        from observability import shutdown_tracing
        shutdown_tracing()


app = FastAPI(lifespan=lifespan)
app.state.limiter = limiter


def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded):
    """Record rate-limit events without logging client IPs or request bodies."""
    log_event(
        "security.rate_limit.exceeded",
        logging.WARNING,
        method=request.method,
        route=safe_route(request.scope),
        outcome="failure",
    )
    return _rate_limit_exceeded_handler(request, exc)


app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)
app.mount("/static", StaticFiles(directory="static", html=True), name="static")


class RequestLoggingMiddleware:
    """Request correlation, structured access logs, metrics, and server traces.

    Implemented as pure ASGI middleware to avoid the Starlette
    BaseHTTPMiddleware + TestClient EndOfStream issue.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", [])
            if key.lower() in {b"x-correlation-id", b"x-request-id", b"traceparent"}
        }
        supplied_id = request_headers.get("x-correlation-id") or request_headers.get("x-request-id")
        request_id = supplied_id if valid_correlation_id(supplied_id) else uuid.uuid4().hex
        correlation_id = request_id
        context_token = set_request_context(request_id, correlation_id)
        parent_context = propagate.extract(request_headers)
        started = time.perf_counter()
        status_code = 500
        route = safe_route(scope)
        service_class = route_service_class(route)

        async def wrapped_send(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message.get("status", 500))
                headers = [
                    (key, value)
                    for key, value in message.get("headers", [])
                    if key.lower() not in {b"x-request-id", b"x-correlation-id", b"x-trace-id"}
                ]
                span_context = trace.get_current_span().get_span_context()
                if span_context.is_valid:
                    scope.setdefault("state", {})["allo_trace_id"] = f"{span_context.trace_id:032x}"
                headers.extend([
                    (b"x-request-id", request_id.encode("ascii")),
                    (b"x-correlation-id", correlation_id.encode("ascii")),
                ])
                if span_context.is_valid:
                    headers.append((b"x-trace-id", f"{span_context.trace_id:032x}".encode("ascii")))
                message["headers"] = headers
            await send(message)

        try:
            with get_tracer().start_as_current_span(
                "http.server.request",
                context=parent_context,
                kind=SpanKind.SERVER,
                record_exception=False,
                set_status_on_exception=False,
            ) as span:
                span.set_attribute("http.request.method", str(scope.get("method", "GET")))
                span.set_attribute("allo.request_id", request_id)
                span.set_attribute("allo.correlation_id", correlation_id)
                try:
                    await self.app(scope, receive, wrapped_send)
                except Exception as exc:
                    status_code = status_code if status_code >= 500 else 500
                    span.set_attribute("allo.error_type", type(exc).__name__[:80])
                    span.set_status(Status(StatusCode.ERROR))
                    log_event(
                        "http.request.unhandled_exception",
                        logging.ERROR,
                        method=str(scope.get("method", "GET")),
                        route=safe_route(scope),
                        error_type=type(exc).__name__,
                    )
                    logger.exception(
                        "Unhandled HTTP request exception",
                        extra={
                            "event_name": "http.request.exception.stack",
                            "event_fields": {"method": str(scope.get("method", "GET")), "route": safe_route(scope)},
                        },
                    )
                    raise
                finally:
                    duration_seconds = max(0.0, time.perf_counter() - started)
                    route = safe_route(scope)
                    service_class = route_service_class(route)
                    trace_context = span.get_span_context()
                    trace_id = f"{trace_context.trace_id:032x}" if trace_context.is_valid else None
                    if trace_id is not None:
                        scope.setdefault("state", {})["allo_trace_id"] = trace_id
                    span.set_attribute("http.route", route)
                    span.set_attribute("http.response.status_code", status_code)
                    span.set_attribute("allo.slo_class", service_class)
                    if status_code >= 500:
                        span.set_status(Status(StatusCode.ERROR))
                    observe_http_request(
                        method=str(scope.get("method", "GET")),
                        route=route,
                        status_code=status_code,
                        duration_seconds=duration_seconds,
                        service_class=service_class,
                        request_id=request_id,
                        correlation_id=correlation_id,
                        trace_id=trace_id,
                    )
                    event_level = logging.ERROR if status_code >= 500 else logging.WARNING if status_code >= 400 else logging.INFO
                    log_event(
                        "http.request.completed" if status_code < 500 else "http.request.failed",
                        event_level,
                        method=str(scope.get("method", "GET")),
                        route=route,
                        status_code=status_code,
                        duration_ms=round(duration_seconds * 1000, 2),
                        slo_class=service_class,
                    )
        finally:
            reset_request_context(context_token)


class ResponseCorrelationMiddleware:
    """Outermost ASGI wrapper so even framework-generated 500s get a request ID."""

    def __init__(self, app):
        self.app = app

    def __getattr__(self, name):
        # Preserve FastAPI conveniences used by tests, lifespan tooling, and ops.
        return getattr(self.app, name)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", [])
            if key.lower() in {b"x-correlation-id", b"x-request-id"}
        }
        supplied_id = headers.get("x-correlation-id") or headers.get("x-request-id")
        request_id = supplied_id if valid_correlation_id(supplied_id) else uuid.uuid4().hex
        normalized_headers = [
            (key, value)
            for key, value in scope.get("headers", [])
            if key.lower() not in {b"x-request-id", b"x-correlation-id"}
        ]
        normalized_headers.extend([
            (b"x-request-id", request_id.encode("ascii")),
            (b"x-correlation-id", request_id.encode("ascii")),
        ])
        scope["headers"] = normalized_headers
        state = scope.setdefault("state", {})
        state["allo_request_id"] = request_id
        state["allo_correlation_id"] = request_id

        async def wrapped_send(message):
            if message["type"] == "http.response.start":
                response_headers = [
                    (key, value)
                    for key, value in message.get("headers", [])
                    if key.lower() not in {b"x-request-id", b"x-correlation-id", b"x-trace-id"}
                ]
                response_headers.extend([
                    (b"x-request-id", request_id.encode("ascii")),
                    (b"x-correlation-id", request_id.encode("ascii")),
                ])
                trace_id = state.get("allo_trace_id")
                if isinstance(trace_id, str) and re.fullmatch(r"[0-9a-f]{32}", trace_id):
                    response_headers.append((b"x-trace-id", trace_id.encode("ascii")))
                message["headers"] = response_headers
            await send(message)

        await self.app(scope, receive, wrapped_send)


class NoCacheMiddleware:
    """Pure ASGI middleware to disable caching for static and HTML responses."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope, receive)
        path = request.url.path

        async def wrapped_send(message):
            if (
                message["type"] == "http.response.start"
                and path.startswith(("/static/", "/"))
            ):
                headers = [
                    (k, v)
                    for k, v in message.get("headers", [])
                    if k.lower() != b"cache-control"
                ]
                headers.append(
                    (b"cache-control", b"no-cache, no-store, must-revalidate")
                )
                message["headers"] = headers
            await send(message)

        await self.app(scope, request.receive, wrapped_send)


class SecurityHeadersMiddleware:
    """Pure ASGI middleware to add baseline security headers.

    - CSP: blocks injected inline scripts until Task 2.1/2.2 land (uses
      'unsafe-inline' for scripts because app.js still has inline handlers).
      Tighten script-src to 'self' once Task 2.2 removes inline onclick.
    - X-Frame-Options / frame-ancestors: prevent clickjacking.
    - X-Content-Type-Options: stop MIME sniffing.
    - Referrer-Policy: don't leak full URLs to third parties.
    HSTS is set at the Caddy layer (see Caddyfile).
    """

    CSP = (
        "default-src 'self'; "
        "script-src 'self'; "
        "img-src 'self' data:; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "connect-src 'self' https://translate.google.com; "
        # TTS is fetched from our API and played through a local object URL.
        "media-src 'self' blob:; "
        "base-uri 'self'; "
        "object-src 'none'; "
        # eSewa checkout is a form POST straight to the gateway; Khalti and
        # Paddle navigate via location/redirect, which form-action ignores.
        "form-action 'self' https://epay.esewa.com.np https://rc-epay.esewa.com.np; "
        "frame-ancestors 'none'"
    )

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def wrapped_send(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"content-security-policy", self.CSP.encode("latin-1")))
                headers.append((b"x-frame-options", b"DENY"))
                headers.append((b"x-content-type-options", b"nosniff"))
                headers.append(
                    (b"referrer-policy", b"strict-origin-when-cross-origin")
                )
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, wrapped_send)


# Add ASGI middlewares. FastAPI applies add_middleware in reverse order, so the
# last-added middleware is the outermost wrapper. We add security, then cache,
# then logging to preserve the previous @app.middleware execution order.
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(NoCacheMiddleware)
app.add_middleware(RequestLoggingMiddleware)


class XP:
    """XP reward amounts used across endpoints."""

    CHAT_MESSAGE = 5
    EXERCISE_CORRECT = 10
    LESSON_COMPLETE = 50
    FLASHCARD_REVIEW = 5
    EXAM_QUESTION_CORRECT = 5
    WRITING_CORRECTION = 15


NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY")
INVOKE_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
DEFAULT_NVIDIA_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
DEFAULT_AI_PROVIDER = os.getenv("AI_PROVIDER", "").strip().lower()


def resolve_nvidia_model(configured_model: str | None = None) -> str:
    """Use NVIDIA_MODEL or the current text-model default."""
    if configured_model is None:
        configured_model = os.getenv("NVIDIA_MODEL")
    return (configured_model or "").strip() or DEFAULT_NVIDIA_MODEL


MODEL = resolve_nvidia_model()

# Provider endpoints are deliberately fixed in server code. The admin API
# accepts provider/model IDs, never arbitrary URLs (which would create an SSRF
# surface). API keys remain server-side in environment/secret configuration.
AI_PROVIDER_SPECS = {
    # Allowlisted providers only: the admin UI chooses a key, never a URL/model.
    # Research 2026-11-27: Luna is the best price/latency/quality fit for the
    # short French tutor tasks; Gemini 3.8 Flash is the fallback.
    "openai": {
        "label": "OpenAI GPT‑6 Luna",
        "base_url": "https://api.openai.com/v1/chat/completions",
        "key_env": "OPENAI_API_KEY",
        "default_model": os.getenv("OPENAI_MODEL", "gpt-6-luna").strip() or "gpt-6-luna",
        "extra": {"reasoning_effort": os.getenv("OPENAI_REASONING_EFFORT", "low").strip() or "low"},
        "classic_sampling": False,
    },
    "gemini": {
        "label": "Google Gemini 3.8 Flash",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "key_env": "GEMINI_API_KEY",
        "default_model": os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip() or "gemini-3.8-flash",
        "extra": {"reasoning_effort": os.getenv("GEMINI_REASONING_EFFORT", "low").strip() or "low"},
        "classic_sampling": False,
    },
    "nvidia": {
        "label": "NVIDIA NIM (dev/free tier)",
        "base_url": INVOKE_URL,
        "key_env": "NVIDIA_API_KEY",
        "default_model": MODEL,
        # Thinking shares the max_tokens budget; disable it for short answers.
        "extra": {"chat_template_kwargs": {"enable_thinking": False}},
        "classic_sampling": True,
    },
    "openrouter": {
        "label": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1/chat/completions",
        "key_env": "OPENROUTER_API_KEY",
        "default_model": os.getenv("OPENROUTER_MODEL", "openai/gpt-6-luna").strip() or "openai/gpt-6-luna",
        "classic_sampling": True,
    },
    "opencode_zen": {
        "label": "OpenCode Zen",
        "base_url": "https://opencode.ai/zen/v1/chat/completions",
        "key_env": "OPENCODE_ZEN_API_KEY",
        "default_model": os.getenv("OPENCODE_ZEN_MODEL", "gemini-3.8-flash").strip() or "gemini-3.8-flash",
        "classic_sampling": False,
    },
}

PROVIDER_ORDER = ("openai", "gemini", "nvidia", "openrouter", "opencode_zen")


def _provider_key(provider: str) -> str | None:
    spec = AI_PROVIDER_SPECS.get(provider)
    if not spec:
        return None
    if provider == "nvidia":
        key = NVIDIA_API_KEY or ""
    else:
        key = os.getenv(spec["key_env"], "").strip()
    if provider == "opencode_zen" and not key:
        key = os.getenv("OPENCODE_API_KEY", "").strip()
    return key or None


def _default_ai_config() -> dict:
    provider = DEFAULT_AI_PROVIDER.strip().lower() if DEFAULT_AI_PROVIDER else ""
    if provider not in AI_PROVIDER_SPECS or not _provider_key(provider):
        provider = next((p for p in PROVIDER_ORDER if _provider_key(p)), "nvidia")
    return {"provider": provider, "model": AI_PROVIDER_SPECS[provider]["default_model"]}


def get_active_ai_config() -> dict:
    """Read the DB-managed active model, falling back to deployment defaults."""
    saved = storage.get_setting("ai_config")
    if isinstance(saved, dict):
        provider = str(saved.get("provider", "")).strip().lower()
        model = str(saved.get("model", "")).strip()
        if provider in AI_PROVIDER_SPECS and model:
            return {"provider": provider, "model": model}
    return _default_ai_config()


def get_course_review_records() -> dict:
    """Load explicit, version-bound administrator review attestations."""
    saved = storage.get_setting("course_reviews", {})
    return saved if isinstance(saved, dict) else {}


def course_content_fingerprint(course) -> str:
    """Hash the full serialized curriculum so edits invalidate stale reviews."""
    material = json.dumps(asdict(course), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def get_current_course_review(level: str) -> Optional[dict]:
    """Return a review attestation only when it covers the current course version."""
    course = COURSE_CATALOG.get(level)
    record = get_course_review_records().get(level)
    if (
        course is not None
        and isinstance(record, dict)
        and record.get("reviewed") is True
        and record.get("version") == course.version
        and record.get("content_fingerprint") == course_content_fingerprint(course)
        and record.get("reviewer_name")
        and record.get("qualification")
    ):
        return record
    return None


COURSE_ACCESS_RELEASE_REVISION = "2026.2-owner-release"
DEFAULT_PUBLIC_COURSE_LEVELS = ("A1", "A2", "B1", "B2")


def get_course_access_config() -> dict:
    """Load access flags and migrate legacy A1-only settings for the owner-directed release."""
    saved = storage.get_setting("course_access")
    if not isinstance(saved, dict):
        return {
            "enabled_levels": [level for level in DEFAULT_PUBLIC_COURSE_LEVELS if level in COURSE_CATALOG],
            "enabled_units": {},
            "release_revision": COURSE_ACCESS_RELEASE_REVISION,
        }

    enabled = [
        str(level).upper()
        for level in saved.get("enabled_levels", DEFAULT_PUBLIC_COURSE_LEVELS)
        if str(level).upper() in COURSE_CATALOG
    ]
    if "A1" not in enabled:
        enabled.insert(0, "A1")
    enabled = list(dict.fromkeys(enabled))
    units = saved.get("enabled_units", {})
    units = dict(units) if isinstance(units, dict) else {}
    release_revision = saved.get("release_revision")

    # Upgrade legacy settings once, adding all A2–B2 units for this explicit
    # owner-directed release. Later administrator choices carry this revision
    # marker and are not migrated again; no reviewer record is created here.
    if release_revision != COURSE_ACCESS_RELEASE_REVISION:
        released_levels = [
            level for level, course in COURSE_CATALOG.items()
            if course.contentStatus == "published_unattested"
        ]
        enabled = list(dict.fromkeys([*enabled, *released_levels]))
        for level in released_levels:
            units[level] = [unit.id for unit in COURSE_CATALOG[level].units]
        release_revision = COURSE_ACCESS_RELEASE_REVISION
        storage.set_setting("course_access", {
            "enabled_levels": enabled,
            "enabled_units": units,
            "release_revision": release_revision,
        })

    return {
        "enabled_levels": enabled,
        "enabled_units": units,
        "release_revision": release_revision,
    }


def get_enabled_courses() -> list:
    """Return published course objects with only published units attached."""
    access = get_course_access_config()
    enabled = set(access["enabled_levels"])
    unit_flags = access["enabled_units"]
    result = []
    for level, course in COURSE_CATALOG.items():
        review_record = get_current_course_review(level) if level != "A1" else None
        if level not in enabled or level in COURSE_DATA_ISSUES:
            continue
        if validate_course(course):
            continue
        if (
            level != "A1"
            and review_record is None
            and course.contentStatus != "published_unattested"
        ):
            continue
        configured_units = unit_flags.get(level)
        if not isinstance(configured_units, list):
            configured_units = [unit.id for unit in course.units]
        configured_units = set(configured_units)
        visible_units = [unit for unit in course.units if unit.id in configured_units]
        if visible_units:
            effective_status = "reviewed" if review_record else course.contentStatus
            result.append(replace(course, units=visible_units, contentStatus=effective_status))
    return result


def get_public_course(level: str):
    normalized = str(level or "").upper()
    return next((course for course in get_enabled_courses() if course.level == normalized), None)


def require_public_course(level: str):
    course = get_public_course(level)
    if course is None:
        raise HTTPException(status_code=404, detail="Course level is not available")
    return course


def get_public_course_levels() -> list[dict]:
    enabled = {course.level: course for course in get_enabled_courses()}
    return [
        {
            **meta,
            "unitCount": len(enabled[meta["level"]].units),
            "lessonCount": sum(len(unit.lessons) for unit in enabled[meta["level"]].units),
            "contentStatus": enabled[meta["level"]].contentStatus,
            "version": enabled[meta["level"]].version,
        }
        for meta in COURSE_LEVEL_CATALOG
        if meta["level"] in enabled
    ]

MAX_CHUNK_LENGTH = 190
MAX_UPLOAD_SIZE = 10 * 1024 * 1024  # 10 MB
ALLOWED_UPLOAD_TYPES = {"application/pdf", "text/plain", "text/markdown"}
ALLOWED_UPLOAD_EXTENSIONS = {".pdf", ".txt", ".md"}
MAX_CHAT_MESSAGE_LENGTH = 4000
MAX_WRITING_TEXT_LENGTH = 4000


def validate_user_text(text: str, max_length: int, field_name: str = "text") -> str:
    """Validate and sanitize free-form user text before AI processing."""
    if not isinstance(text, str):
        raise HTTPException(status_code=400, detail=f"{field_name} must be a string")
    text = text.strip()
    if not text:
        raise HTTPException(status_code=400, detail=f"{field_name} cannot be empty")
    if len(text) > max_length:
        raise HTTPException(status_code=400, detail=f"{field_name} must be at most {max_length} characters")
    return text

def split_text_into_chunks(text):
    if len(text) <= MAX_CHUNK_LENGTH:
        return [text]
    chunks = []
    remaining = text
    while remaining:
        if len(remaining) <= MAX_CHUNK_LENGTH:
            chunks.append(remaining)
            break
        split_at = remaining.rfind('.', 0, MAX_CHUNK_LENGTH)
        if split_at < MAX_CHUNK_LENGTH * 0.5:
            split_at = remaining.rfind('!', 0, MAX_CHUNK_LENGTH)
        if split_at < MAX_CHUNK_LENGTH * 0.5:
            split_at = remaining.rfind('?', 0, MAX_CHUNK_LENGTH)
        if split_at < MAX_CHUNK_LENGTH * 0.5:
            split_at = remaining.rfind(' ', 0, MAX_CHUNK_LENGTH)
        if split_at < MAX_CHUNK_LENGTH * 0.3:
            split_at = MAX_CHUNK_LENGTH
        chunks.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].lstrip()
    return chunks


class ChatMessage(BaseModel):
    message: str
    conv_id: Optional[str] = None
    level: Optional[str] = None
    mode: Optional[str] = None
    scenario_id: Optional[str] = None
    lesson_id: Optional[str] = None

class ConversationCreate(BaseModel):
    title: Optional[str] = None
    level: Optional[str] = None

class TTSRequest(BaseModel):
    text: str
    lang: str = "fr"

class ExerciseCheck(BaseModel):
    exercise_id: str
    answer: str
    exercise_data: Optional[dict] = None

class FlashcardReview(BaseModel):
    quality: int  # 1-5

class FlashcardCreate(BaseModel):
    front: str
    back: str
    card_type: str = "vocab"
    level: Optional[str] = None
    lesson_id: Optional[str] = None
    meta: Optional[dict] = None

class VocabQuizRequest(BaseModel):
    level: str = "A1"
    lesson_id: Optional[str] = None
    count: int = 5

class UserSettings(BaseModel):
    level: Optional[str] = "A1"
    name: Optional[str] = None

class SignupRequest(BaseModel):
    email: str
    username: str
    password: str
    name: Optional[str] = None
    ref: Optional[str] = None
    accept_terms: bool = False

class LoginRequest(BaseModel):
    username: str
    password: str

class PasswordConfirm(BaseModel):
    """Re-confirmation of the current password for destructive actions."""
    password: str

class PasswordChangeRequest(BaseModel):
    """Change-password request; new password must satisfy signup rules."""
    current_password: str
    new_password: str


class AdminLoginRequest(BaseModel):
    username: str
    password: str
    totp: Optional[str] = None


class AdminMFASetupRequest(BaseModel):
    password: str
    totp: Optional[str] = None


class AdminMFAVerifyRequest(BaseModel):
    code: str


class AdminMFADisableRequest(BaseModel):
    password: str
    totp: Optional[str] = None


class AdminAIConfigUpdate(BaseModel):
    provider: str
    model: str


class AdminAITestRequest(BaseModel):
    provider: str
    model: str


class AdminCourseAccessUpdate(BaseModel):
    enabled_levels: list[str]
    enabled_units: dict[str, list[str]]


class AdminCourseReviewAttestation(BaseModel):
    reviewer_name: str
    qualification: str
    confirm_review: bool = False


# SQLite-backed storage. See db.py for the implementation.
storage = db.Storage()

def create_token(user_id, token_version: int = 1):
    """Create a JWT token for a user.

    Carries the user's token_version so a password change can revoke every
    previously issued token (Phase 4 / ALL-10).
    """
    now = datetime.datetime.now(datetime.timezone.utc)
    payload = {
        'user_id': user_id,
        'exp': now + datetime.timedelta(hours=TOKEN_EXPIRY_HOURS),
        'iat': now,
        'ver': int(token_version or 1),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

def verify_token(token):
    """Verify a JWT token and return user_id."""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload.get('user_id')
    except jwt.PyJWTError:
        return None

def verify_token_payload(token):
    """Verify a JWT token and return the full payload, or None."""
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None

def get_current_user(request: Request):
    """Extract user from Authorization header or cookie."""
    token = None
    # Try Authorization header first
    auth = request.headers.get('Authorization', '')
    if auth.startswith('Bearer '):
        token = auth[7:]

    # Fall back to cookie
    if not token:
        token = request.cookies.get('token')
    if not token:
        return None

    payload = verify_token_payload(token)
    if not payload or not payload.get('user_id'):
        return None
    user = storage.get_user_by_id(payload['user_id'])
    if not user:
        return None
    # Password change bumps token_version; tokens minted before it (ver too
    # old) are revoked. Tokens without a ver claim are legacy pre-change
    # tokens and stay valid only while the stored version is still 1.
    if int(payload.get('ver', 1)) != int(user.get('token_version', 1)):
        return None
    return user

def require_auth(request: Request):
    """Dependency that requires authentication."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


def _admin_origin_is_same(request: Request) -> bool:
    """Reject explicit cross-origin admin requests; same-origin UI needs no CORS."""
    origin = request.headers.get("origin")
    if not origin:
        return True
    try:
        supplied = urllib.parse.urlsplit(origin)
        expected = urllib.parse.urlsplit(str(request.base_url))
        return supplied.scheme == expected.scheme and supplied.netloc == expected.netloc
    except ValueError:
        return False


ADMIN_MFA_SETTING_KEY = "admin_mfa"
ADMIN_MFA_PENDING_SETTING_KEY = "admin_mfa_pending"


def _admin_mfa_cipher() -> Fernet:
    """Derive a separate Fernet key from the random, server-only admin session secret."""
    if len(ADMIN_SESSION_SECRET) < 32:
        raise RuntimeError("Admin session secret is not configured strongly enough to protect MFA data.")
    key_material = hmac.new(
        ADMIN_SESSION_SECRET.encode("utf-8"),
        b"allo-admin-mfa-encryption-v1",
        hashlib.sha256,
    ).digest()
    return Fernet(base64.urlsafe_b64encode(key_material))


def _encrypt_admin_mfa_secret(secret: str) -> str:
    return _admin_mfa_cipher().encrypt(secret.encode("ascii")).decode("ascii")


def _decrypt_admin_mfa_secret(encrypted: str) -> str:
    try:
        return _admin_mfa_cipher().decrypt(encrypted.encode("ascii")).decode("ascii")
    except (InvalidToken, UnicodeError, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Admin authenticator settings could not be decrypted. Check the server session secret or reset MFA.",
        ) from exc


def _get_admin_mfa_state() -> dict:
    """Load the optional TOTP factor, failing closed if enabled state is corrupt."""
    stored = storage.get_setting(ADMIN_MFA_SETTING_KEY)
    if stored is None:
        enabled = False
        encrypted_secret = None
    elif not isinstance(stored, dict) or not isinstance(stored.get("enabled"), bool):
        raise HTTPException(status_code=503, detail="Admin authenticator settings are invalid.")
    else:
        enabled = stored["enabled"]
        encrypted_secret = stored.get("secret_encrypted")

    secret = None
    if enabled:
        if not isinstance(encrypted_secret, str) or not encrypted_secret:
            raise HTTPException(status_code=503, detail="Admin authenticator settings are incomplete.")
        secret = _decrypt_admin_mfa_secret(encrypted_secret)

    pending = storage.get_setting(ADMIN_MFA_PENDING_SETTING_KEY)
    return {
        "enabled": enabled,
        "secret": secret,
        "secret_encrypted": encrypted_secret if enabled else None,
        "setup_pending": isinstance(pending, str) and bool(pending),
    }


def _valid_admin_totp(secret: Optional[str], code: Optional[str]) -> bool:
    if not secret or not isinstance(code, str):
        return False
    normalized = code.strip()
    if not re.fullmatch(r"\d{6}", normalized):
        return False
    try:
        return pyotp.TOTP(secret).verify(normalized, valid_window=1)
    except (ValueError, TypeError):
        return False


def _admin_password_matches(username: str, password: str) -> bool:
    """Check a named admin account first, then the env owner as fallback."""
    name = username.strip()
    account = storage.get_admin_account(name)
    if account and account["active"]:
        try:
            return bcrypt.checkpw(password.encode("utf-8"), account["password_hash"].encode("utf-8"))
        except (ValueError, TypeError, AttributeError):
            return False
    username_ok = secrets.compare_digest(name, ADMIN_USERNAME)
    try:
        password_ok = bcrypt.checkpw(password.encode("utf-8"), ADMIN_PASSWORD_HASH.encode("utf-8"))
    except (ValueError, TypeError, AttributeError):
        password_ok = False
    return username_ok and password_ok


def _admin_role(username: str) -> str:
    """Env-configured owner remains an owner when no DB account exists."""
    account = storage.get_admin_account(username)
    if account and account["active"]:
        return account["role"]
    return "owner" if secrets.compare_digest(username, ADMIN_USERNAME) else "viewer"


def _admin_mfa_qr_data_uri(otpauth_uri: str) -> str:
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=5, border=3)
    qr.add_data(otpauth_uri)
    qr.make(fit=True)
    svg = qr.make_image(image_factory=SvgPathImage).to_string(encoding="utf-8")
    return "data:image/svg+xml;base64," + base64.b64encode(svg).decode("ascii")


def _decode_admin_session(request: Request):
    if not ADMIN_AUTH_CONFIGURED:
        raise HTTPException(status_code=503, detail="Admin access is not configured on this server.")
    token = request.cookies.get("allo_admin")
    if not token:
        raise HTTPException(status_code=401, detail="Admin sign-in required.")
    try:
        payload = jwt.decode(token, ADMIN_SESSION_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        log_event("auth.admin_session.failure", logging.WARNING, outcome="failure", reason_code="invalid_token")
        raise HTTPException(status_code=401, detail="Admin session expired. Sign in again.")
    if payload.get("scope") != "allo_admin" or not secrets.compare_digest(
        str(payload.get("sub", "")), ADMIN_USERNAME
    ):
        log_event("auth.admin_session.failure", logging.WARNING, outcome="failure", reason_code="invalid_scope")
        raise HTTPException(status_code=401, detail="Admin session expired. Sign in again.")
    session_id = str(payload.get("jti", ""))
    if not session_id or not storage.admin_session_is_active(session_id, ADMIN_USERNAME):
        log_event("auth.admin_session.failure", logging.WARNING, outcome="failure", reason_code="expired_or_revoked")
        raise HTTPException(status_code=401, detail="Admin session expired. Sign in again.")
    return payload


def require_admin(request: Request):
    """Authorize admin APIs with a dedicated session and per-request CSRF check."""
    payload = _decode_admin_session(request)
    if request.method.upper() in {"POST", "PUT", "PATCH", "DELETE"}:
        supplied_csrf = request.headers.get("X-CSRF-Token", "")
        expected_csrf = str(payload.get("csrf", ""))
        if not expected_csrf or not secrets.compare_digest(supplied_csrf, expected_csrf):
            log_event("auth.admin_session.failure", logging.WARNING, outcome="failure", reason_code="csrf_rejected")
            raise HTTPException(status_code=403, detail="Admin request could not be verified.")
        if not _admin_origin_is_same(request):
            log_event("auth.admin_session.failure", logging.WARNING, outcome="failure", reason_code="origin_rejected")
            raise HTTPException(status_code=403, detail="Cross-origin admin requests are not allowed.")
    username = payload.get("sub") or ADMIN_USERNAME
    return {
        "username": username,
        "role": _admin_role(username),
        "csrf": payload["csrf"],
        "session_id": payload["jti"],
    }


def require_owner(admin=Depends(require_admin)):
    if admin.get("role") != "owner":
        raise HTTPException(status_code=403, detail="Owner role required.")
    return admin


DAILY_LLM_BUDGET = 100  # paid-plan per-user LLM request cap, keyed by UTC date


def _free_daily_ai_turns() -> int:
    """Free-trial daily AI turn cap (tighter than the paid budget)."""
    try:
        return max(1, int(os.getenv("FREE_DAILY_AI_TURNS", "15").strip() or 15))
    except ValueError:
        return 15


def _daily_ai_turn_limit(user_id: str) -> int:
    """Plan-aware daily cap: paid plans get DAILY_LLM_BUDGET, free gets the trial cap."""
    entitlement = storage.get_entitlement(user_id)
    if payments.has_entitlement(entitlement, "extended_speaking"):
        return DAILY_LLM_BUDGET
    return _free_daily_ai_turns()


def require_paid_feature(feature: str):
    """API-level plan gate. The UI may hide upsells, but this is what enforces them."""
    def dependency(user=Depends(require_auth)):
        entitlement = storage.get_entitlement(user["id"])
        if not payments.has_entitlement(entitlement, feature):
            raise HTTPException(
                status_code=403,
                detail={"code": "upgrade_required", "message": f"'{feature}' needs an Allo Plus plan."},
            )
        return user
    return dependency
CHAT_MAX_TOKENS = 4096  # reasoning models spend part of this budget on thinking


def _utc_day() -> str:
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


def check_daily_llm_budget(user):
    """Atomically reserve one LLM request for the user's current UTC day.

    The authoritative counter lives in the typed `llm_usage` table so it is
    durable, concurrency-safe and consumed even when the provider call fails.
    The legacy `llm_daily` blob is kept in sync for older clients only.
    The cap is plan-aware: free trial users get FREE_DAILY_AI_TURNS/day, paid
    plans get DAILY_LLM_BUDGET. Raises 429 when the cap is exceeded.
    """
    day = _utc_day()
    limit = _daily_ai_turn_limit(user["id"])
    used = storage.consume_llm_budget(user["id"], day, limit)
    if used < 0:
        log_event(
            "ai.budget.rejected",
            logging.WARNING,
            outcome="rejected",
            user_id=user["id"],
            day=day,
            limit=limit,
        )
        raise HTTPException(
            status_code=429,
            detail=f"Daily AI tutor limit reached ({limit} requests/day). Resets at midnight UTC. Upgrade to Allo Plus for a higher allowance.",
        )
    llm_daily = user.setdefault('llm_daily', {'date': day, 'count': 0})
    llm_daily['date'] = day
    llm_daily['count'] = used
    return used


class ProviderResponseInvalid(Exception):
    """The provider returned HTTP 200 but no usable assistant message."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def extract_assistant_text(result) -> str:
    """Validate a chat-completions result and return its non-empty text.

    Reasoning models may finish with `finish_reason: "length"` while their
    visible content is empty. Such a response must be treated as a failure,
    never as a successful tutor reply. A missing finish_reason is accepted for
    compatibility with providers (and test doubles) that omit it.
    """
    if not isinstance(result, dict):
        raise ProviderResponseInvalid("unexpected response shape")
    choices = result.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ProviderResponseInvalid("no completion choices")
    choice = choices[0]
    if not isinstance(choice, dict):
        raise ProviderResponseInvalid("invalid completion choice")
    finish_reason = choice.get("finish_reason")
    if finish_reason in {"length", "max_tokens", "content_filter"}:
        raise ProviderResponseInvalid(f"incomplete completion ({finish_reason})")
    message = choice.get("message")
    if not isinstance(message, dict):
        raise ProviderResponseInvalid("invalid completion message")
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise ProviderResponseInvalid("empty completion")
    return content.strip()


async def call_ai_provider(
    messages,
    provider: str,
    model: str,
    max_tokens: int = 2048,
    operation: str = "chat",
):
    """Call a configured provider with traces and usage metrics, never logging prompts."""
    spec = AI_PROVIDER_SPECS.get(provider)
    api_key = _provider_key(provider)
    started = time.perf_counter()
    call_span = get_tracer().start_as_current_span
    normalized_operation = operation if operation in {"chat", "writing_correction", "provider_test"} else "other"
    recorded = False

    def record_failure(error_type: str, http_status: int | None = None, attempts: int = 0) -> None:
        nonlocal recorded
        if recorded:
            return
        duration = max(0.0, time.perf_counter() - started)
        observe_ai_call(
            provider=provider if provider in AI_PROVIDER_SPECS else "unknown",
            operation=normalized_operation,
            outcome="failure",
            duration_seconds=duration,
        )
        log_event(
            "ai.provider.call.failed",
            logging.ERROR,
            provider=provider if provider in AI_PROVIDER_SPECS else "unknown",
            model=model,
            operation=normalized_operation,
            outcome="failure",
            attempts=attempts,
            error_type=error_type,
            http_status=http_status or 0,
            duration_ms=round(duration * 1000, 2),
        )
        recorded = True

    if not spec or not api_key:
        record_failure("provider_not_configured")
        raise HTTPException(status_code=503, detail="The selected AI provider is not configured.")
    if not model or len(model) > 200:
        record_failure("invalid_model")
        raise HTTPException(status_code=503, detail="The selected AI model is not configured correctly.")

    # Chat uses a larger budget because reasoning models spend part of it on
    # hidden thinking before emitting the visible answer. All call sites ask
    # for JSON (never an implicit SSE stream) so a 200 is a complete result.
    effective_max_tokens = max(max_tokens, CHAT_MAX_TOKENS) if operation == "chat" else max_tokens
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": effective_max_tokens,
        "stream": False,
    }
    # Modern reasoning models (Luna, Gemini 3.8) reject non-default sampling
    # values; steer with reasoning_effort instead. Legacy/open models accept
    # temperature/top_p and Nemotron needs thinking disabled explicitly.
    if spec.get("classic_sampling", False):
        payload["temperature"] = 0.6
        payload["top_p"] = 0.95
    payload.update(spec.get("extra", {}))
    deadline = started + 90.0  # hard overall cap, independent of per-attempt timeouts
    attempts = 0
    last_http_status = None
    last_error_type = "ProviderUnavailable"
    provider_span = None
    try:
        with call_span(
            "ai.provider.call",
            kind=SpanKind.CLIENT,
            attributes={
                "allo.provider": provider,
                "allo.model": model[:160],
                "allo.operation": normalized_operation,
            },
            record_exception=False,
            set_status_on_exception=False,
        ) as provider_span:
            async with httpx.AsyncClient(timeout=30.0) as client:
                for attempt in range(3):
                    if time.monotonic() >= deadline:
                        last_error_type = "ProviderTimeout"
                        break
                    attempts = attempt + 1
                    try:
                        with get_tracer().start_as_current_span(
                            "ai.provider.attempt",
                            kind=SpanKind.CLIENT,
                            attributes={
                                "allo.provider": provider,
                                "allo.operation": normalized_operation,
                                "allo.attempt": attempts,
                            },
                            record_exception=False,
                            set_status_on_exception=False,
                        ) as attempt_span:
                            response = await client.post(
                                spec["base_url"],
                                headers={
                                    "Authorization": f"Bearer {api_key}",
                                    "Content-Type": "application/json",
                                    "Accept": "application/json",
                                },
                                json=payload,
                            )
                            last_http_status = response.status_code
                            attempt_span.set_attribute("http.response.status_code", response.status_code)
                            if response.status_code == 200:
                                try:
                                    result = response.json()
                                except ValueError as exc:
                                    attempt_span.set_attribute("allo.error_type", type(exc).__name__)
                                    attempt_span.set_status(Status(StatusCode.ERROR))
                                    raise HTTPException(status_code=502, detail="AI provider returned an invalid response.") from exc
                                try:
                                    extract_assistant_text(result)
                                except ProviderResponseInvalid as exc:
                                    # A 200 with empty/truncated content is a failure, not a
                                    # success. Retry, then surface a 503 if all attempts fail.
                                    log_event(
                                        "ai.provider.invalid_response",
                                        logging.WARNING,
                                        provider=provider,
                                        model=model,
                                        operation=normalized_operation,
                                        reason=exc.reason[:80],
                                        attempt=attempts,
                                    )
                                    last_error_type = "ProviderResponseInvalid"
                                    attempt_span.set_attribute("allo.error_type", last_error_type)
                                    attempt_span.set_attribute("allo.invalid_reason", exc.reason[:80])
                                    attempt_span.set_status(Status(StatusCode.ERROR))
                                else:
                                    usage = result.get("usage") if isinstance(result, dict) else None
                                    input_tokens = _safe_token_count(usage, "prompt_tokens", "input_tokens")
                                    output_tokens = _safe_token_count(usage, "completion_tokens", "output_tokens")
                                    duration = max(0.0, time.perf_counter() - started)
                                    observe_ai_call(
                                        provider=provider,
                                        operation=normalized_operation,
                                        outcome="success",
                                        duration_seconds=duration,
                                        input_tokens=input_tokens,
                                        output_tokens=output_tokens,
                                    )
                                    provider_span.set_attribute("allo.outcome", "success")
                                    provider_span.set_attribute("allo.attempt", attempts)
                                    provider_span.set_status(Status(StatusCode.OK))
                                    log_event(
                                        "ai.provider.call.completed",
                                        logging.INFO,
                                        provider=provider,
                                        model=model,
                                        operation=normalized_operation,
                                        outcome="success",
                                        attempts=attempts,
                                        input_tokens=input_tokens or 0,
                                        output_tokens=output_tokens or 0,
                                        duration_ms=round(duration * 1000, 2),
                                    )
                                    recorded = True
                                    return result
                            if response.status_code == 429 or response.status_code >= 500:
                                last_error_type = "ProviderHTTPError"
                                attempt_span.set_status(Status(StatusCode.ERROR))
                            elif response.status_code != 200:
                                # A 200 with unusable content was already handled above
                                # and deliberately falls through to the retry.
                                last_error_type = "ProviderRejectedRequest"
                                attempt_span.set_status(Status(StatusCode.ERROR))
                                raise HTTPException(status_code=502, detail=f"AI request failed ({response.status_code}).")
                    except httpx.RequestError as exc:
                        last_error_type = type(exc).__name__
                        attempt_span.set_attribute("allo.error_type", last_error_type[:80])
                        attempt_span.set_status(Status(StatusCode.ERROR))
                    except HTTPException:
                        raise
                    if attempt < 2:
                        log_event(
                            "ai.provider.retry",
                            logging.WARNING,
                            provider=provider,
                            model=model,
                            operation=normalized_operation,
                            attempt=attempts,
                            http_status=last_http_status or 0,
                            error_type=last_error_type,
                        )
                        await asyncio.sleep(2 ** attempt)
            provider_span.set_attribute("allo.outcome", "failure")
            provider_span.set_attribute("allo.attempt", attempts)
            provider_span.set_status(Status(StatusCode.ERROR))
        record_failure(last_error_type, last_http_status, attempts)
        raise HTTPException(status_code=503, detail="AI service is temporarily unavailable. Please try again in a moment.")
    except HTTPException as exc:
        if provider_span is not None:
            provider_span.set_attribute("allo.error_type", type(exc).__name__[:80])
            provider_span.set_attribute("allo.outcome", "failure")
            provider_span.set_status(Status(StatusCode.ERROR))
        if not recorded:
            record_failure("HTTPException", last_http_status, attempts)
        raise
    except Exception as exc:
        if provider_span is not None:
            provider_span.set_attribute("allo.error_type", type(exc).__name__[:80])
            provider_span.set_attribute("allo.outcome", "failure")
            provider_span.set_status(Status(StatusCode.ERROR))
        if not recorded:
            record_failure(type(exc).__name__, last_http_status, attempts)
        raise


def _safe_token_count(usage, *keys) -> int | None:
    if not isinstance(usage, dict):
        return None
    for key in keys:
        value = usage.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 2**31:
            return value
    return None


# Simple in-process circuit breaker. The app runs a single worker (SQLite),
# so a module-level dict is sufficient; a multi-worker deployment should move
# this to Redis.
_provider_circuit = {}
_CIRCUIT_FAILURE_THRESHOLD = 3
_CIRCUIT_COOLDOWN_SECONDS = 60


def _circuit_is_open(provider: str) -> bool:
    state = _provider_circuit.get(provider)
    return bool(state and state.get("open_until", 0) > time.monotonic())


def _record_provider_failure(provider: str) -> None:
    state = _provider_circuit.setdefault(provider, {"failures": 0, "open_until": 0.0})
    state["failures"] += 1
    if state["failures"] >= _CIRCUIT_FAILURE_THRESHOLD:
        state["open_until"] = time.monotonic() + _CIRCUIT_COOLDOWN_SECONDS
        logger.warning("AI provider %s opened circuit after %s failures", provider, state["failures"])


def _record_provider_success(provider: str) -> None:
    _provider_circuit.pop(provider, None)


def _provider_candidates(active_provider: str):
    """Active provider first, then other configured providers as fallbacks."""
    ordered = [active_provider] + [p for p in PROVIDER_ORDER if p != active_provider]
    return [p for p in ordered if _provider_key(p) and not _circuit_is_open(p)]


async def call_nvidia(messages, max_tokens=CHAT_MAX_TOKENS, operation="chat"):
    """Dispatch through the admin-selected provider, failing over if needed."""
    config = get_active_ai_config()
    active = config["provider"]
    last_exc = None
    for provider in _provider_candidates(active):
        model = config["model"] if provider == active else AI_PROVIDER_SPECS[provider]["default_model"]
        try:
            result = await call_ai_provider(
                messages, provider, model, max_tokens, operation=operation
            )
            _record_provider_success(provider)
            return result
        except HTTPException as exc:
            last_exc = exc
            _record_provider_failure(provider)
            log_event(
                "ai.provider.failover",
                logging.WARNING,
                provider=provider,
                operation=operation,
                status_code=exc.status_code,
            )
    if last_exc is not None:
        raise last_exc
    raise HTTPException(status_code=503, detail="No AI provider is currently available.")


async def call_ai_provider_stream(messages, provider, model, max_tokens, operation="chat"):
    """Yield text deltas from an OpenAI-compatible streaming chat completion."""
    spec = AI_PROVIDER_SPECS.get(provider)
    api_key = _provider_key(provider)
    if not spec or not api_key:
        raise HTTPException(status_code=503, detail="The selected AI provider is not configured.")
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max(max_tokens, CHAT_MAX_TOKENS) if operation == "chat" else max_tokens,
        "stream": True,
    }
    if spec.get("classic_sampling", False):
        payload["temperature"] = 0.6
        payload["top_p"] = 0.95
    payload.update(spec.get("extra", {}))
    emitted = False
    async with httpx.AsyncClient(timeout=30.0) as client:
        async with client.stream(
            "POST",
            spec["base_url"],
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
            },
            json=payload,
        ) as response:
            if response.status_code != 200:
                raise HTTPException(status_code=502, detail=f"AI request failed ({response.status_code}).")
            async for line in response.aiter_lines():
                if not line.startswith("data:"):
                    continue
                raw = line[5:].strip()
                if not raw or raw == "[DONE]":
                    continue
                try:
                    chunk = json.loads(raw)
                    choices = chunk.get("choices") or []
                    delta = choices[0].get("delta", {}).get("content") if choices else None
                except (ValueError, AttributeError, IndexError, TypeError):
                    continue
                if isinstance(delta, str) and delta:
                    emitted = True
                    yield delta
    if not emitted:
        raise ProviderResponseInvalid("empty completion")


async def stream_chat(messages, max_tokens=CHAT_MAX_TOKENS):
    """Stream tutor text with the same provider fallback as non-streaming chat."""
    config = get_active_ai_config()
    active = config["provider"]
    last_exc = None
    for provider in _provider_candidates(active):
        model = config["model"] if provider == active else AI_PROVIDER_SPECS[provider]["default_model"]
        try:
            async for delta in call_ai_provider_stream(messages, provider, model, max_tokens):
                yield delta
            _record_provider_success(provider)
            return
        except (HTTPException, ProviderResponseInvalid) as exc:
            last_exc = exc
            _record_provider_failure(provider)
    if isinstance(last_exc, ProviderResponseInvalid):
        raise last_exc
    raise last_exc or HTTPException(status_code=503, detail="No AI provider is currently available.")


# ============================================================
# ROUTES
# ============================================================

# Task 4.7 (A8): read the static HTML once at import time instead of
# blocking open() per request. The no-cache header still forces clients to
# revalidate, but the server-side cost is now a single file read at boot.
_LANDING_HTML = open("static/landing.html").read()
_LEGAL_HTML = open("static/legal.html").read()
_CHECKOUT_HTML = open("static/checkout.html").read()
_GUIDE_HTML = open("static/guide.html").read()
_INDEX_HTML = open("static/index.html").read()
_ADMIN_HTML = open("static/admin.html").read()


@app.get(ADMIN_PATH, response_class=HTMLResponse, include_in_schema=False)
async def admin_page():
    """Serve the same-origin admin shell; every sensitive action uses admin APIs."""
    return Response(
        content=_ADMIN_HTML,
        media_type="text/html",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate", "X-Robots-Tag": "noindex, nofollow, noarchive"},
    )


# Friendly alias: the console is reachable at /admin as well as the
# configurable ADMIN_PATH (default /allo-admin). Both serve the same shell.
if ADMIN_PATH != "/admin":
    app.add_api_route(
        "/admin", admin_page, methods=["GET"], response_class=HTMLResponse,
        include_in_schema=False,
    )


@app.get("/metrics", include_in_schema=False)
async def prometheus_metrics(request: Request):
    """Expose Prometheus metrics only when explicitly enabled and token-protected."""
    if not METRICS_ENABLED:
        raise HTTPException(status_code=404, detail="Metrics endpoint is disabled.")
    if len(METRICS_TOKEN) < 32:
        log_event("observability.metrics.misconfigured", logging.ERROR, reason_code="missing_or_weak_token")
        raise HTTPException(status_code=503, detail="Metrics endpoint requires a strong METRICS_TOKEN.")
    supplied = request.headers.get("authorization", "")
    expected = f"Bearer {METRICS_TOKEN}"
    if not hmac.compare_digest(supplied, expected):
        log_event("observability.metrics.access_denied", logging.WARNING, reason_code="invalid_bearer")
        raise HTTPException(status_code=401, detail="Metrics authorization required.")
    return Response(
        content=metrics_bytes(),
        media_type=metrics_content_type(),
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@app.post("/api/admin/login", include_in_schema=False)
@limiter.limit("5/minute")
async def admin_login(request: Request, credentials: AdminLoginRequest, response: Response):
    """Sign in with username/password, then TOTP only when MFA is enabled."""
    if not ADMIN_AUTH_CONFIGURED:
        raise HTTPException(status_code=503, detail="Admin access is not configured on this server.")
    if not _admin_origin_is_same(request) or request.headers.get("sec-fetch-site") == "cross-site":
        log_event("auth.admin_login.failure", logging.WARNING, outcome="failure", reason_code="origin_rejected")
        storage.add_admin_audit(str(credentials.username)[:80], "admin_login_failed", {"reason": "origin_rejected"})
        raise HTTPException(status_code=403, detail="Cross-origin admin sign-in is not allowed.")

    if not _admin_password_matches(credentials.username, credentials.password):
        log_event("auth.admin_login.failure", logging.WARNING, outcome="failure", reason_code="credentials_rejected")
        storage.add_admin_audit(str(credentials.username)[:80], "admin_login_failed", {"reason": "credentials_rejected"})
        raise HTTPException(status_code=401, detail="Invalid admin credentials or verification code.")

    mfa = _get_admin_mfa_state()
    if mfa["enabled"] and not credentials.totp:
        log_event("auth.admin_login.mfa_challenge", logging.INFO, outcome="challenge")
        raise HTTPException(status_code=428, detail="Authenticator code required.")
    if mfa["enabled"] and not _valid_admin_totp(mfa["secret"], credentials.totp):
        log_event("auth.admin_login.failure", logging.WARNING, outcome="failure", reason_code="totp_rejected")
        storage.add_admin_audit(str(credentials.username)[:80], "admin_login_failed", {"reason": "totp_rejected"})
        raise HTTPException(status_code=401, detail="Invalid admin credentials or verification code.")

    now = datetime.datetime.now(datetime.timezone.utc)
    expires_at = now + datetime.timedelta(minutes=ADMIN_SESSION_TTL_MINUTES)
    csrf_token = secrets.token_urlsafe(32)
    session_id = secrets.token_urlsafe(24)
    storage.create_admin_session(session_id, ADMIN_USERNAME, expires_at.timestamp())
    session_token = jwt.encode(
        {
            "sub": ADMIN_USERNAME,
            "scope": "allo_admin",
            "csrf": csrf_token,
            "jti": session_id,
            "iat": now,
            "exp": expires_at,
        },
        ADMIN_SESSION_SECRET,
        algorithm=JWT_ALGORITHM,
    )
    response.set_cookie(
        key="allo_admin",
        value=session_token,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
        path="/api/admin",
        max_age=ADMIN_SESSION_TTL_MINUTES * 60,
    )
    storage.add_admin_audit(ADMIN_USERNAME, "admin_login", {"mfa_enabled": mfa["enabled"]})
    return {"ok": True}


@app.get("/api/admin/session", include_in_schema=False)
async def admin_session(admin=Depends(require_admin)):
    return {"username": admin["username"], "csrf_token": admin["csrf"]}


@app.get("/api/admin/sessions", include_in_schema=False)
async def admin_sessions(admin=Depends(require_admin)):
    """List active admin sessions (no tokens are stored in the database)."""
    return {"sessions": storage.list_admin_sessions()}


@app.delete("/api/admin/sessions/{session_id}", include_in_schema=False)
async def admin_revoke_session(session_id: str, admin=Depends(require_admin)):
    revoked = storage.revoke_admin_session(session_id)
    storage.add_admin_audit(admin["username"], "admin_session_revoked", {"session_id": session_id[:8], "revoked": revoked})
    return {"ok": revoked}


@app.post("/api/admin/sessions/revoke-all", include_in_schema=False)
async def admin_revoke_all_sessions(admin=Depends(require_admin)):
    storage.revoke_all_admin_sessions(ADMIN_USERNAME)
    storage.add_admin_audit(admin["username"], "admin_sessions_revoked_all", {})
    return {"ok": True}


@app.get("/api/admin/accounts", include_in_schema=False)
async def admin_accounts(owner=Depends(require_owner)):
    return {"accounts": storage.list_admin_accounts()}


@app.post("/api/admin/accounts", include_in_schema=False)
async def admin_create_account(data: dict, owner=Depends(require_owner)):
    username = str(data.get("username") or "").strip()
    password = str(data.get("password") or "")
    role = str(data.get("role") or "viewer").strip().lower()
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,40}", username):
        raise HTTPException(status_code=400, detail="Invalid username.")
    if len(password) < 12:
        raise HTTPException(status_code=400, detail="Password must be at least 12 characters.")
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    try:
        account = storage.create_admin_account(username, hashed, role)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    storage.add_admin_audit(owner["username"], "admin_account_created", {"username": username, "role": role})
    return account


@app.put("/api/admin/accounts/{username}", include_in_schema=False)
async def admin_update_account(username: str, data: dict, owner=Depends(require_owner)):
    role = data.get("role")
    active = data.get("active")
    if role is not None:
        role = str(role).strip().lower()
    if active is not None:
        active = bool(active)
    try:
        changed = storage.set_admin_account(username, role=role, active=active)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not changed:
        raise HTTPException(status_code=404, detail="Account not found")
    storage.add_admin_audit(owner["username"], "admin_account_updated", {"username": username})
    return {"ok": True}


@app.delete("/api/admin/accounts/{username}", include_in_schema=False)
async def admin_delete_account(username: str, owner=Depends(require_owner)):
    if username == owner["username"]:
        raise HTTPException(status_code=400, detail="Cannot delete your own account.")
    if not storage.delete_admin_account(username):
        raise HTTPException(status_code=404, detail="Account not found")
    storage.revoke_all_admin_sessions(username)
    storage.add_admin_audit(owner["username"], "admin_account_deleted", {"username": username})
    return {"ok": True}


@app.get("/api/admin/users/count", include_in_schema=False)
async def admin_user_count(admin=Depends(require_admin)):
    """Return only the number of registered learner accounts."""
    return {"total": storage.count_users()}


@app.get("/api/admin/users", include_in_schema=False)
async def admin_users(limit: int = 25, offset: int = 0, admin=Depends(require_admin)):
    """List basic learner account details without passwords or learning records."""
    if not 1 <= limit <= 100 or not 0 <= offset <= 1_000_000:
        raise HTTPException(status_code=400, detail="Choose a page size from 1 to 100 and a valid page offset.")
    return storage.list_admin_users(limit=limit, offset=offset)


@app.get("/api/admin/mfa", include_in_schema=False)
async def admin_mfa_status(admin=Depends(require_admin)):
    state = _get_admin_mfa_state()
    return {"enabled": state["enabled"], "setup_pending": state["setup_pending"]}


@app.post("/api/admin/mfa/setup", include_in_schema=False)
@limiter.limit("5/minute")
async def admin_mfa_setup(
    request: Request,
    credentials: AdminMFASetupRequest,
    response: Response,
    admin=Depends(require_admin),
):
    """Create a pending authenticator secret; it is not enabled until verified."""
    state = _get_admin_mfa_state()
    if not _admin_password_matches(admin["username"], credentials.password):
        raise HTTPException(status_code=403, detail="Current password or authenticator code did not match.")
    if state["enabled"] and not _valid_admin_totp(state["secret"], credentials.totp):
        raise HTTPException(status_code=403, detail="Current password or authenticator code did not match.")

    secret = pyotp.random_base32()
    provisioning_uri = pyotp.TOTP(secret).provisioning_uri(
        name=ADMIN_USERNAME,
        issuer_name="Allo Admin",
    )
    qr_data_uri = _admin_mfa_qr_data_uri(provisioning_uri)
    storage.set_setting(ADMIN_MFA_PENDING_SETTING_KEY, _encrypt_admin_mfa_secret(secret))
    storage.add_admin_audit(ADMIN_USERNAME, "admin_mfa_setup_started", {"replacing": state["enabled"]})
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return {"setup_pending": True, "secret": secret, "qr_data_uri": qr_data_uri}


@app.post("/api/admin/mfa/enable", include_in_schema=False)
@limiter.limit("5/minute")
async def admin_mfa_enable(
    request: Request,
    credentials: AdminMFAVerifyRequest,
    response: Response,
    admin=Depends(require_admin),
):
    encrypted_pending = storage.get_setting(ADMIN_MFA_PENDING_SETTING_KEY)
    if not isinstance(encrypted_pending, str) or not encrypted_pending:
        raise HTTPException(status_code=409, detail="Start authenticator setup before enabling MFA.")
    pending_secret = _decrypt_admin_mfa_secret(encrypted_pending)
    if not _valid_admin_totp(pending_secret, credentials.code):
        raise HTTPException(status_code=400, detail="That code did not match. Check your authenticator and try again.")

    storage.set_setting(
        ADMIN_MFA_SETTING_KEY,
        {"enabled": True, "secret_encrypted": encrypted_pending},
    )
    storage.delete_setting(ADMIN_MFA_PENDING_SETTING_KEY)
    storage.add_admin_audit(ADMIN_USERNAME, "admin_mfa_enabled", {})
    storage.revoke_all_admin_sessions(ADMIN_USERNAME)
    response.delete_cookie(
        key="allo_admin",
        path="/api/admin",
        secure=COOKIE_SECURE,
        httponly=True,
        samesite="strict",
    )
    response.headers["Cache-Control"] = "no-store"
    return {"ok": True, "enabled": True, "sign_in_again": True}


@app.post("/api/admin/mfa/disable", include_in_schema=False)
@limiter.limit("5/minute")
async def admin_mfa_disable(
    request: Request,
    credentials: AdminMFADisableRequest,
    response: Response,
    admin=Depends(require_admin),
):
    state = _get_admin_mfa_state()
    if not state["enabled"]:
        raise HTTPException(status_code=409, detail="Authenticator MFA is not enabled.")
    if not _admin_password_matches(admin["username"], credentials.password) or not _valid_admin_totp(
        state["secret"], credentials.totp
    ):
        raise HTTPException(status_code=403, detail="Current password or authenticator code did not match.")

    storage.set_setting(ADMIN_MFA_SETTING_KEY, {"enabled": False})
    storage.delete_setting(ADMIN_MFA_PENDING_SETTING_KEY)
    storage.add_admin_audit(ADMIN_USERNAME, "admin_mfa_disabled", {})
    storage.revoke_all_admin_sessions(ADMIN_USERNAME)
    response.delete_cookie(
        key="allo_admin",
        path="/api/admin",
        secure=COOKIE_SECURE,
        httponly=True,
        samesite="strict",
    )
    response.headers["Cache-Control"] = "no-store"
    return {"ok": True, "enabled": False, "sign_in_again": True}


@app.post("/api/admin/mfa/cancel", include_in_schema=False)
async def admin_mfa_cancel(admin=Depends(require_admin)):
    storage.delete_setting(ADMIN_MFA_PENDING_SETTING_KEY)
    storage.add_admin_audit(ADMIN_USERNAME, "admin_mfa_setup_cancelled", {})
    return {"ok": True}


@app.post("/api/admin/logout", include_in_schema=False)
async def admin_logout(request: Request, response: Response, admin=Depends(require_admin)):
    payload = _decode_admin_session(request)
    storage.revoke_admin_session(str(payload.get("jti", "")))
    response.delete_cookie(key="allo_admin", path="/api/admin", secure=COOKIE_SECURE, httponly=True, samesite="strict")
    storage.add_admin_audit(admin["username"], "admin_logout", {})
    return {"ok": True}


def _admin_ai_payload() -> dict:
    config = get_active_ai_config()
    providers = []
    for provider, spec in AI_PROVIDER_SPECS.items():
        providers.append({
            "id": provider,
            "label": spec["label"],
            "configured": bool(_provider_key(provider)),
            "default_model": spec["default_model"],
        })
    history = storage.get_setting("ai_config_history", [])
    can_rollback = isinstance(history, list) and bool(history)
    return {
        "provider": config["provider"],
        "model": config["model"],
        "providers": providers,
        "can_rollback": can_rollback,
    }


def _admin_course_payload() -> dict:
    access = get_course_access_config()
    configured_levels = set(access["enabled_levels"])
    unit_flags = access["enabled_units"]
    levels = []
    for level, course in COURSE_CATALOG.items():
        review_record = get_current_course_review(level) if level != "A1" else None
        unattested_release = level != "A1" and course.contentStatus == "published_unattested" and review_record is None
        is_enabled = level in configured_levels and (
            level == "A1" or review_record is not None or unattested_release
        )
        configured_units = unit_flags.get(level)
        if not isinstance(configured_units, list):
            configured_units = [unit.id for unit in course.units]
        configured_units = set(configured_units)
        lesson_count = sum(len(unit.lessons) for unit in course.units)
        release_warning = None
        if unattested_release:
            release_warning = (
                f"{level} is publicly available without a recorded reviewer attestation. "
                "No reviewer name or qualification is stored; this is not CEFR certification or an official test result."
            )
        elif level != "A1" and review_record is None:
            release_warning = (
                f"{level} is unpublished draft content. A qualified French educator must review the current version "
                f"and record a review attestation before public release."
            )
        elif review_record is not None:
            release_warning = (
                f"Review attestation recorded for version {course.version} by {review_record['reviewer_name']} "
                f"({review_record['qualification']}). Verify the reviewer's credentials independently; this is not certification."
            )
        levels.append({
            "level": level,
            "title": course.title,
            "description": course.description,
            "content_status": "reviewed" if review_record is not None else course.contentStatus,
            "version": course.version,
            "level_outcomes": course.levelOutcomes,
            "review_status": "reviewed" if review_record is not None else ("unattested" if unattested_release else "pending"),
            "reviewer_name": review_record.get("reviewer_name") if review_record else None,
            "reviewer_qualification": review_record.get("qualification") if review_record else None,
            "reviewed_at": review_record.get("reviewed_at") if review_record else None,
            "enabled": is_enabled,
            "module_count": len(course.units),
            "lesson_count": lesson_count,
            "release_warning": release_warning,
            "units": [
                {
                    "id": unit.id,
                    "title": unit.title,
                    "lesson_count": len(unit.lessons),
                    "capstone": unit.capstone,
                    "enabled": unit.id in configured_units,
                }
                for unit in course.units
            ],
        })
    return {"enabled_levels": sorted(level["level"] for level in levels if level["enabled"]), "levels": levels}


@app.get("/api/admin/config", include_in_schema=False)
async def admin_config(admin=Depends(require_admin)):
    return {
        "ai": _admin_ai_payload(),
        "courses": _admin_course_payload(),
        "admin_path": ADMIN_PATH,
        "storage": "shared-database-settings",
    }


@app.put("/api/admin/ai", include_in_schema=False)
async def update_admin_ai_config(config: AdminAIConfigUpdate, admin=Depends(require_admin)):
    provider = config.provider.strip().lower()
    model = config.model.strip()
    if provider not in AI_PROVIDER_SPECS:
        raise HTTPException(status_code=400, detail="Unsupported AI provider.")
    if not model or len(model) > 200 or any(ord(char) < 32 for char in model):
        raise HTTPException(status_code=400, detail="Enter a valid model ID (1–200 characters).")
    if not _provider_key(provider):
        raise HTTPException(status_code=400, detail="That provider has no API key configured on the server.")

    previous = get_active_ai_config()
    selected = {"provider": provider, "model": model}
    changed = selected != previous
    test_key = f"ai_provider_test:{admin['session_id']}"
    tested = storage.get_setting(test_key)
    if changed and not (
        isinstance(tested, dict)
        and tested.get("provider") == provider
        and tested.get("model") == model
        and time.time() - float(tested.get("tested_at", 0)) <= 300
    ):
        raise HTTPException(status_code=400, detail="Run a successful connection test for this exact provider/model before saving.")

    history = storage.get_setting("ai_config_history", [])
    if not isinstance(history, list):
        history = []
    if changed:
        history = (history + [previous])[-10:]
        storage.set_settings({"ai_config": selected, "ai_config_history": history})
        storage.delete_setting(test_key)
        storage.add_admin_audit(admin["username"], "ai_config_updated", {
            "previous_provider": previous["provider"],
            "previous_model": previous["model"],
            "provider": provider,
            "model": model,
        })
    return _admin_ai_payload()


@app.post("/api/admin/ai/test", include_in_schema=False)
@limiter.limit("5/minute")
async def test_admin_ai_provider(request: Request, test: AdminAITestRequest, admin=Depends(require_admin)):
    provider = test.provider.strip().lower()
    model = test.model.strip()
    if provider not in AI_PROVIDER_SPECS:
        raise HTTPException(status_code=400, detail="Unsupported AI provider.")
    if not model or len(model) > 200 or any(ord(char) < 32 for char in model):
        raise HTTPException(status_code=400, detail="Enter a valid model ID (1–200 characters).")
    if not _provider_key(provider):
        raise HTTPException(status_code=400, detail="That provider has no API key configured on the server.")

    result = await call_ai_provider(
        [{"role": "user", "content": "Reply with exactly: Allo connection test passed."}],
        provider,
        model,
        max_tokens=40,
        operation="provider_test",
    )
    try:
        message = result["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise HTTPException(status_code=502, detail="Provider responded, but returned an unexpected chat-completions result.")
    storage.set_setting(f"ai_provider_test:{admin['session_id']}", {
        "provider": provider,
        "model": model,
        "tested_at": time.time(),
    })
    storage.add_admin_audit(admin["username"], "ai_provider_tested", {"provider": provider, "model": model})
    return {"ok": True, "provider": provider, "model": model, "message": str(message)[:240]}


@app.post("/api/admin/ai/rollback", include_in_schema=False)
async def rollback_admin_ai_config(admin=Depends(require_admin)):
    history = storage.get_setting("ai_config_history", [])
    if not isinstance(history, list) or not history:
        raise HTTPException(status_code=400, detail="No previous AI configuration is available to restore.")
    previous = history[-1]
    if not isinstance(previous, dict) or previous.get("provider") not in AI_PROVIDER_SPECS or not previous.get("model"):
        raise HTTPException(status_code=409, detail="The saved previous AI configuration is invalid.")
    if not _provider_key(previous["provider"]):
        raise HTTPException(status_code=400, detail="The previous provider key is no longer configured; rollback is unavailable.")

    current = get_active_ai_config()
    history = history[:-1]
    storage.set_settings({"ai_config": previous, "ai_config_history": history})
    storage.add_admin_audit(admin["username"], "ai_config_rolled_back", {
        "from_provider": current["provider"],
        "from_model": current["model"],
        "to_provider": previous["provider"],
        "to_model": previous["model"],
    })
    return _admin_ai_payload()


@app.get("/api/admin/courses", include_in_schema=False)
async def admin_courses(admin=Depends(require_admin)):
    return _admin_course_payload()


@app.post("/api/admin/courses/{level}/review", include_in_schema=False)
async def attest_course_review(level: str, review: AdminCourseReviewAttestation, admin=Depends(require_admin)):
    normalized = level.strip().upper()
    course = COURSE_CATALOG.get(normalized)
    if course is None or normalized == "A1":
        raise HTTPException(status_code=404, detail="Review attestation is only available for non-A1 course levels.")
    if not review.confirm_review:
        raise HTTPException(status_code=400, detail="Confirm the qualified-educator review before recording the attestation.")
    reviewer_name = review.reviewer_name.strip()
    qualification = review.qualification.strip()
    if len(reviewer_name) < 2 or len(reviewer_name) > 120:
        raise HTTPException(status_code=400, detail="Enter the reviewer’s name (2–120 characters).")
    if len(qualification) < 10 or len(qualification) > 300:
        raise HTTPException(status_code=400, detail="Describe the reviewer’s relevant French-language education qualification (10–300 characters).")
    integrity_issues = validate_course(course)
    if integrity_issues:
        logger.error("Refusing review attestation for invalid %s course content: %s", normalized, integrity_issues[:10])
        raise HTTPException(status_code=409, detail=f"{normalized} course content failed integrity checks and cannot be reviewed for release.")

    # Ordinary draft courses still require a separate explicit publish action
    # after review. The published_unattested state is the documented owner override.
    if get_current_course_review(normalized) is None and course.contentStatus != "published_unattested":
        previous_access = get_course_access_config()
        if normalized in previous_access["enabled_levels"]:
            storage.set_setting("course_access", {
                "enabled_levels": [item for item in previous_access["enabled_levels"] if item != normalized],
                "enabled_units": previous_access["enabled_units"],
                "release_revision": previous_access["release_revision"],
            })

    record = {
        "reviewed": True,
        "version": course.version,
        "content_fingerprint": course_content_fingerprint(course),
        "reviewer_name": reviewer_name,
        "qualification": qualification,
        "reviewed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    review_records = get_course_review_records()
    review_records[normalized] = record
    storage.set_setting("course_reviews", review_records)
    storage.add_admin_audit(admin["username"], "course_review_attested", {
        "level": normalized,
        "version": course.version,
        "reviewer_name": reviewer_name,
    })
    return _admin_course_payload()


@app.put("/api/admin/courses", include_in_schema=False)
async def update_admin_courses(config: AdminCourseAccessUpdate, admin=Depends(require_admin)):
    requested_levels = {str(level).strip().upper() for level in config.enabled_levels}
    unknown_levels = requested_levels - set(COURSE_CATALOG)
    if unknown_levels:
        raise HTTPException(status_code=400, detail="One or more course levels are unknown.")
    if "A1" not in requested_levels:
        raise HTTPException(status_code=400, detail="A1 must remain published as the foundation level.")

    normalized_units: dict[str, list[str]] = {}
    for level, course in COURSE_CATALOG.items():
        selected = config.enabled_units.get(level, [unit.id for unit in course.units])
        if not isinstance(selected, list):
            raise HTTPException(status_code=400, detail=f"Invalid module selection for {level}.")
        selected_ids = {str(unit_id) for unit_id in selected}
        valid_ids = {unit.id for unit in course.units}
        if selected_ids - valid_ids:
            raise HTTPException(status_code=400, detail=f"Unknown module in {level}.")
        if level in requested_levels and not selected_ids:
            raise HTTPException(status_code=400, detail=f"Select at least one module before enabling {level}.")
        if (
            level in requested_levels
            and level != "A1"
            and get_current_course_review(level) is None
            and course.contentStatus != "published_unattested"
        ):
            raise HTTPException(status_code=409, detail=f"{level} is still unpublished. Record a current qualified-educator review attestation first.")
        if level in requested_levels:
            integrity_issues = validate_course(course)
            if integrity_issues:
                logger.error("Refusing to publish invalid %s course content: %s", level, integrity_issues[:10])
                raise HTTPException(status_code=409, detail=f"{level} course content failed integrity checks and cannot be published.")
        normalized_units[level] = [unit.id for unit in course.units if unit.id in selected_ids]

    previous = get_course_access_config()
    saved = {
        "enabled_levels": [level for level in COURSE_CATALOG if level in requested_levels],
        "enabled_units": normalized_units,
        "release_revision": COURSE_ACCESS_RELEASE_REVISION,
    }
    storage.set_setting("course_access", saved)
    storage.add_admin_audit(admin["username"], "course_publication_updated", {
        "enabled_levels": saved["enabled_levels"],
        "previous_enabled_levels": previous["enabled_levels"],
        "enabled_modules": {level: len(ids) for level, ids in normalized_units.items()},
    })
    return _admin_course_payload()


@app.get("/api/admin/audit", include_in_schema=False)
async def admin_audit(limit: int = 50, offset: int = 0, action: Optional[str] = None,
                      admin=Depends(require_admin)):
    """Filterable/paginateable audit export (JSON)."""
    return {
        "entries": storage.list_admin_audit(limit=limit, offset=offset, action=action),
        "limit": max(1, min(limit, 200)), "offset": max(0, offset), "action": action,
    }


@app.get("/api/admin/observability", include_in_schema=False)
async def admin_observability(admin=Depends(require_admin)):
    """Return bounded, sanitized metrics, alerts, SLOs, events, and trace spans."""
    return OBSERVABILITY.snapshot()


@app.get("/api/admin/health", include_in_schema=False)
async def admin_health(admin=Depends(require_admin)):
    database = "connected"
    database_started = time.perf_counter()
    try:
        with storage.engine.connect() as connection:
            connection.execute(db.text("SELECT 1"))
    except Exception as exc:
        logger.exception(
            "Admin dashboard database health check failed",
            extra={"event_name": "dependency.database.admin_probe_failed", "event_fields": {"error_type": type(exc).__name__}},
        )
        database = "unavailable"
    record_database_health(database == "connected", time.perf_counter() - database_started)
    active_ai = get_active_ai_config()
    return {
        "backend": "healthy" if database == "connected" else "degraded",
        "database": database,
        "active_provider": active_ai["provider"],
        "active_model": active_ai["model"],
        "provider_key_configured": bool(_provider_key(active_ai["provider"])),
    }


def _page_with_absolute_meta(template: str, canonical_path: str, request: Request) -> str:
    """Make canonical/og:url absolute using the deployed host."""
    url = f"{str(request.base_url).rstrip('/')}{canonical_path}"
    return (template
        .replace('<link rel="canonical" href="/">', f'<link rel="canonical" href="{url}">')
        .replace('<meta property="og:url" content="/">', f'<meta property="og:url" content="{url}">')
        .replace('<link rel="canonical" href="/login">', f'<link rel="canonical" href="{url}">')
        .replace('<meta property="og:url" content="/login">', f'<meta property="og:url" content="{url}">'))


@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    html = _page_with_absolute_meta(_LANDING_HTML, "/", request)
    return Response(content=html, media_type="text/html", headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/legal", response_class=HTMLResponse)
async def legal_page():
    """Versioned, lawyer-review-required legal and disclaimer templates."""
    return Response(content=_LEGAL_HTML, media_type="text/html", headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/checkout", response_class=HTMLResponse)
async def checkout_page():
    # Embed the plan catalog so the page renders even if the API fetch is
    # blocked or slow. The browser still uses the API for checkout creation.
    payload = json.dumps({
        "plans": [{"id": key, **value} for key, value in payments.PLANS.items()]
    }).replace("<", "\\u003c")
    html = _CHECKOUT_HTML.replace("__PLANS__", payload)
    return Response(content=html, media_type="text/html", headers={"Cache-Control": "no-cache"})


@app.get("/payment-result", response_class=HTMLResponse)
async def payment_result_page():
    payload = json.dumps({
        "plans": [{"id": key, **value} for key, value in payments.PLANS.items()]
    }).replace("<", "\\u003c")
    html = _CHECKOUT_HTML.replace("__PLANS__", payload)
    return Response(content=html, media_type="text/html", headers={"Cache-Control": "no-cache"})


@app.get("/learn/french-for-canada", response_class=HTMLResponse)
async def french_for_canada_guide():
    return Response(content=_GUIDE_HTML, media_type="text/html", headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    # Old marketing links used /login?mode=signup; keep them working with a
    # clean canonical URL instead of a query-string "signup page".
    if request.query_params.get("mode") == "signup":
        return RedirectResponse("/signup", status_code=308)
    html = _page_with_absolute_meta(_INDEX_HTML, "/login", request)
    return Response(content=html, media_type="text/html", headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/signup", response_class=HTMLResponse)
async def signup_page(request: Request):
    html = _page_with_absolute_meta(_INDEX_HTML, "/signup", request)
    return Response(content=html, media_type="text/html", headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/app", response_class=HTMLResponse)
async def app_shell(request: Request):
    """Canonical in-app URL after sign-in / sign-up."""
    html = _page_with_absolute_meta(_INDEX_HTML, "/app", request)
    return Response(content=html, media_type="text/html", headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


@app.get("/health")
async def health(response: Response):
    """Public health check including database connectivity."""
    db_ok = False
    database_started = time.perf_counter()
    try:
        with storage.engine.connect() as conn:
            conn.execute(db.text("SELECT 1"))
            db_ok = True
    except Exception as exc:
        logger.error(
            "Health check database connection failed",
            extra={"event_name": "dependency.database.probe_failed", "event_fields": {"error_type": type(exc).__name__}},
        )

    record_database_health(db_ok, time.perf_counter() - database_started)
    response.status_code = 200 if db_ok else 503
    return {
        "status": "healthy" if db_ok else "unhealthy",
        "database": "ok" if db_ok else "error",
    }


# ============================================================
# Authentication
# ============================================================

@app.post("/api/auth/signup")
@limiter.limit("5/minute")
async def signup(request: Request, req: SignupRequest, response: Response):
    """Create a new user account."""
    if not req.accept_terms:
        log_event("auth.signup.failure", logging.WARNING, outcome="failure", reason_code="terms_not_accepted")
        raise HTTPException(400, "Please read and accept the terms and disclaimers to create an account.")
    # Validate syntax without DNS/network dependency. This does NOT prove inbox ownership.
    try:
        email = validate_email(req.email.strip(), check_deliverability=False, allow_smtputf8=False).normalized.casefold()
    except EmailNotValidError:
        log_event("auth.signup.failure", logging.WARNING, outcome="failure", reason_code="invalid_email")
        raise HTTPException(400, "Please enter a valid email address")
    if len(email) > 254:
        log_event("auth.signup.failure", logging.WARNING, outcome="failure", reason_code="email_too_long")
        raise HTTPException(400, "Email address must be at most 254 characters")
    if storage.email_exists(email):
        log_event("auth.signup.failure", logging.INFO, outcome="failure", reason_code="email_exists")
        raise HTTPException(409, "Email address already registered. Please log in.")

    # Validate username
    if len(req.username) < 3:
        raise HTTPException(400, "Username must be at least 3 characters")
    if len(req.username) > 20:
        raise HTTPException(400, "Username must be at most 20 characters")
    if not req.username.isalnum():
        raise HTTPException(400, "Username must be alphanumeric")
    
    # Check if username exists
    if storage.username_exists(req.username):
        raise HTTPException(400, "Username already taken")
    
    # Validate password
    if len(req.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    
    if len(req.password.encode('utf-8')) > 72:
        raise HTTPException(400, "Password must be at most 72 UTF-8 bytes")

    # Hash password
    password_hash = bcrypt.hashpw(req.password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    
    # Create user
    try:
        user = storage.create_user(req.username, password_hash, req.name, email=email)
    except IntegrityError:
        # Unique DB constraints are authoritative if two requests race the prechecks.
        log_event("auth.signup.failure", logging.INFO, outcome="failure", reason_code="account_exists")
        raise HTTPException(409, "Username or email address already registered. Please log in.")

    user["referral_code"] = secrets.token_urlsafe(6).upper().replace("-", "X")[:8]
    ref_code = (req.ref or "").strip().upper()
    if ref_code and ref_code != user["referral_code"] and storage.find_user_by_referral_code(ref_code):
        user["referred_by"] = ref_code
    storage.save_user(user)

    log_event("auth.signup.success", logging.INFO, outcome="success", learner_level=user.get("level", "A1"))

    # Generate token
    token = create_token(user['id'], user.get('token_version', 1))
    
    # Set cookie
    response.set_cookie(
        key='token',
        value=token,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        max_age=TOKEN_EXPIRY_HOURS * 3600
    )

    return {
        "token": token,
        "user": {
            "id": user['id'],
            "username": user['username'],
            "name": user['name'],
            "level": user['level']
        }
    }

@app.post("/api/auth/login")
@limiter.limit("10/minute")
async def login(request: Request, req: LoginRequest, response: Response):
    """Log in an existing user."""
    user_id = storage.verify_user(req.username, req.password)
    if not user_id:
        log_event("auth.login.failure", logging.WARNING, outcome="failure", reason_code="credentials_rejected")
        raise HTTPException(401, "Invalid username or password")

    user = storage.get_user_by_id(user_id)
    log_event("auth.login.success", logging.INFO, outcome="success", learner_level=user.get("level", "A1"))
    token = create_token(user_id, user.get('token_version', 1))
    
    response.set_cookie(
        key='token',
        value=token,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        max_age=TOKEN_EXPIRY_HOURS * 3600
    )

    return {
        "token": token,
        "user": {
            "id": user['id'],
            "username": user['username'],
            "name": user['name'],
            "level": user['level']
        }
    }

@app.post("/api/auth/logout")
@limiter.limit("20/minute")
async def logout(request: Request, response: Response):
    """Log out the current user."""
    response.delete_cookie(key='token')
    log_event("auth.logout.success", logging.INFO, outcome="success")
    return {"ok": True}


@app.post("/api/auth/change-password")
@limiter.limit("5/minute")
async def change_password(request: Request, req: PasswordChangeRequest, response: Response, user=Depends(require_auth)):
    """Change the caller's password and revoke all existing sessions.

    Tokens are minted with the user's token_version; bumping it here
    invalidates every token issued before this call (Phase 4 / ALL-10).
    """
    if not storage.verify_user(user['username'], req.current_password):
        log_event("auth.password_change.rejected", logging.WARNING, outcome="failure", reason_code="password_mismatch")
        raise HTTPException(403, "Incorrect current password")
    new_password = req.new_password
    if len(new_password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    if len(new_password.encode('utf-8')) > 72:
        raise HTTPException(400, "Password must be at most 72 UTF-8 bytes")

    user['password_hash'] = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    user['token_version'] = int(user.get('token_version', 1)) + 1
    storage.save_user(user)

    token = create_token(user['id'], user['token_version'])
    response.set_cookie(
        key='token',
        value=token,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        max_age=TOKEN_EXPIRY_HOURS * 3600
    )
    log_event("auth.password_change.success", logging.INFO, outcome="success")
    return {"ok": True}

@app.get("/api/auth/me")
async def get_me(user=Depends(require_auth)):
    """Get current user info."""
    return {
        "id": user['id'],
        "username": user['username'],
        "name": user['name'],
        "level": user['level']
    }


@app.delete("/api/auth/me")
@limiter.limit("5/minute")
async def delete_account(request: Request, req: PasswordConfirm, response: Response, user=Depends(require_auth)):
    """Permanently delete the caller's account (Phase 4 / ALL-10).

    Requires the current password as re-confirmation. Deletion propagates
    to every table holding the user's data (see storage.delete_user).
    """
    if not storage.verify_user(user['username'], req.password):
        log_event("auth.account.delete_rejected", logging.WARNING, outcome="failure", reason_code="password_mismatch")
        raise HTTPException(403, "Incorrect password")
    storage.delete_user(user['id'])
    response.delete_cookie(key='token')
    log_event("auth.account.deleted", logging.INFO, outcome="success")
    return {"ok": True}


# --- Plans, payments and entitlements ---

@app.get("/api/plans")
async def get_plans():
    return {
        "plans": [
            {"id": key, **value} for key, value in payments.PLANS.items()
        ],
        "notice": "Prices are placeholders until confirmed and disclosed before launch.",
    }


@app.get("/api/payments/providers")
async def get_payment_providers():
    """Which gateways this deployment can actually use — the checkout UI
    renders only live options instead of buttons that always fail."""
    return {
        "providers": [
            p for p in ("esewa", "khalti", "paddle") if payments.provider_configured(p)
        ]
    }


@app.post("/api/payments/checkout")
async def create_checkout(data: dict, user=Depends(require_auth)):
    plan_id = str(data.get("plan_id") or "")
    provider = str(data.get("provider") or "khalti").strip().lower()
    if plan_id not in payments.PLANS or payments.PLANS[plan_id]["price_npr"] <= 0:
        raise HTTPException(status_code=400, detail="Unknown or free plan.")
    if provider not in {"khalti", "esewa", "paddle"}:
        raise HTTPException(status_code=400, detail="Unsupported payment provider.")
    attempt_id = payments.new_attempt_id()
    storage.create_payment_attempt(
        attempt_id, user["id"], plan_id, provider, payments.PLANS[plan_id]["price_npr"]
    )
    try:
        checkout = await payments.initiate(provider, attempt_id, plan_id)
    except payments.PaymentNotConfigured:
        raise HTTPException(status_code=503, detail="Payments are not configured on this deployment yet.")
    except (payments.PaymentVerificationFailed, httpx.HTTPError, ValueError) as exc:
        logger.error("Payment initiation failed: %s", exc)
        raise HTTPException(status_code=502, detail="Could not start checkout. Please try again.")
    storage.set_attempt_provider_ref(attempt_id, checkout.get("provider_ref") or attempt_id)
    return {"attempt_id": attempt_id, **checkout}


@app.get("/api/payments/attempt/{attempt_id}")
async def get_payment_attempt(attempt_id: str, user=Depends(require_auth)):
    attempt = storage.get_payment_attempt(attempt_id)
    if not attempt or attempt["user_id"] != user["id"]:
        raise HTTPException(status_code=404, detail="Payment attempt not found")
    return {
        "id": attempt["id"], "status": attempt["status"], "planId": attempt["plan_id"],
        "provider": attempt["provider"], "amountNpr": attempt["amount_npr"],
    }


@app.post("/api/payments/return/{provider}")
async def payment_return(provider: str, data: dict):
    """Provider callback. The browser result is a hint; verify server-side."""
    if provider not in {"khalti", "esewa"}:
        raise HTTPException(status_code=400, detail="Unsupported provider")
    attempt_ref = str(data.get("purchase_order_id") or data.get("pidx") or "")
    attempt = None
    if attempt_ref:
        candidate = storage.get_payment_attempt(attempt_ref)
        if candidate and candidate["provider"] == provider:
            attempt = candidate
    if attempt is None:
        esewa_data = data.get("data")
        if esewa_data:
            try:
                decoded = json.loads(base64.b64decode(esewa_data).decode())
                attempt = storage.get_payment_attempt(str(decoded.get("transaction_uuid") or ""))
            except (ValueError, UnicodeDecodeError):
                attempt = None
    attempt_id = attempt["id"] if attempt else ""
    if not attempt or attempt["status"] != "pending":
        return RedirectResponse(f"/payment-result?attempt={attempt_id}&ok=0&reason=unknown", status_code=303)
    try:
        verification = await payments.verify(provider, attempt, data)
    except payments.PaymentVerificationFailed as exc:
        log_event("payment.verification.failed", logging.WARNING, provider=provider, reason=str(exc)[:80])
        return RedirectResponse(f"/payment-result?attempt={attempt_id}&ok=0&reason=verification", status_code=303)
    result = payments.grant_from_attempt(storage, attempt, verification)
    log_event("payment.settled", logging.INFO, provider=provider, attempt_id=attempt["id"], settled=result["settled"])
    return RedirectResponse(
        f"/payment-result?attempt={attempt_id}&ok={1 if result['settled'] else 0}", status_code=303
    )


@app.get("/api/me/entitlements")
async def get_my_entitlements(user=Depends(require_auth)):
    entitlement = storage.get_entitlement(user["id"])
    days_remaining = None
    valid_until = entitlement.get("valid_until")
    if entitlement.get("status") == "active" and entitlement.get("plan") != "free" and valid_until:
        days_remaining = max(0, int(math.ceil((valid_until - time.time()) / 86400)))
    return {
        **entitlement,
        "days_remaining": days_remaining,
        "features": {
            feature: payments.has_entitlement(entitlement, feature)
            for feature in ("lessons", "chat", "flashcards", "exam_style", "extended_speaking")
        },
    }


@app.post("/api/admin/entitlements/{user_id}/cancel", include_in_schema=False)
async def admin_cancel_entitlement(user_id: str, admin=Depends(require_admin)):
    """Manual cancellation (no gateway supports automated subscription cancels)."""
    if not storage.set_entitlement_status(user_id, "cancelled"):
        raise HTTPException(status_code=404, detail="No entitlement for that user.")
    log_event("payment.entitlement.cancelled", logging.INFO, admin=admin["username"], user_id=user_id)
    return {"ok": True, "status": "cancelled"}


@app.post("/api/admin/entitlements/{user_id}/refund", include_in_schema=False)
async def admin_refund_entitlement(user_id: str, admin=Depends(require_admin)):
    """Manual refund record — the money itself is returned in the gateway's dashboard."""
    if not storage.set_entitlement_status(user_id, "refunded"):
        raise HTTPException(status_code=404, detail="No entitlement for that user.")
    log_event("payment.entitlement.refunded", logging.INFO, admin=admin["username"], user_id=user_id)
    return {"ok": True, "status": "refunded"}


@app.post("/api/events")
async def record_learning_event(data: dict, user=Depends(require_auth)):
    """Record a coarse funnel event. Free-text answers are never accepted."""
    name = str(data.get("name") or "")
    props = data.get("props") if isinstance(data.get("props"), dict) else {}
    try:
        storage.record_event(user["id"], name, props)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True}


@app.get("/api/experiments/{key}")
async def get_experiment(key: str, user=Depends(require_auth)):
    """Stable, deterministic A/B assignment for a named experiment."""
    experiment = key.strip()[:60]
    if not experiment:
        raise HTTPException(status_code=400, detail="Experiment key required.")
    return {"experiment": experiment, "variant": storage.assign_experiment(user["id"], experiment)}


@app.get("/api/admin/metrics/funnel", include_in_schema=False)
async def admin_funnel(admin=Depends(require_admin)):
    return {"counts": storage.funnel_counts()}


@app.post("/api/admin/payments/reconcile", include_in_schema=False)
async def admin_reconcile_payments(admin=Depends(require_admin)):
    """Re-check stale pending payments against the gateways (idempotent settlement)."""
    summary = await payments.reconcile_pending_attempts(storage)
    log_event("payment.reconcile", logging.INFO, admin=admin["username"], **summary)
    return summary


@app.post("/api/speaking/attempts")
async def save_speaking_attempt(data: dict, user=Depends(require_paid_feature("extended_speaking"))):
    """Save a speaking transcript and self-rating. No audio is stored."""
    scenario = str(data.get("scenario") or "")
    transcript = str(data.get("transcript") or "")
    if not scenario.strip() or not transcript.strip():
        raise HTTPException(status_code=400, detail="Scenario and transcript are required.")
    saved = storage.add_speaking_attempt(
        user["id"], scenario, transcript, int(data.get("self_rating") or 0)
    )
    storage.record_event(user["id"], "speaking_practice", {"source": "learn_shell"})
    return {"ok": True, **saved}


@app.get("/api/speaking/attempts")
async def get_speaking_attempts(user=Depends(require_auth)):
    return {"attempts": storage.list_speaking_attempts(user["id"])}


@app.get("/api/chat/facts")
async def get_chat_facts(user=Depends(require_auth)):
    return {"facts": storage.list_chat_facts(user["id"])}


@app.post("/api/chat/facts")
async def add_chat_fact(data: dict, user=Depends(require_auth)):
    fact = str(data.get("fact") or "")
    try:
        saved = storage.add_chat_fact(user["id"], fact)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    log_event("chat.fact.added", logging.INFO, outcome="success", source="learner")
    return saved


@app.get("/api/referrals/me")
async def my_referral(user=Depends(require_auth)):
    code = user.get("referral_code") or ""
    return {
        "code": code,
        "link": f"/signup?ref={code}" if code else None,
        "referredCount": storage.count_referrals(code) if code else 0,
        "reward": "A reward is granted when a referred learner completes their first lesson.",
    }


# --- Attributed mission-led curriculum (Phase D) ---

def _find_attributed_lesson(level: str, lesson_id: str):
    course = ATTRIBUTED_CATALOG.get(level.upper())
    if not course:
        return None, None, None
    for unit in course.units:
        for lesson in unit.lessons:
            if lesson.id == lesson_id:
                return course, unit, lesson
    return course, None, None


@app.get("/api/learn/courses/{level}/lessons/{lesson_id}/checkpoint")
async def get_lesson_checkpoint(level: str, lesson_id: str):
    course, unit, lesson = _find_attributed_lesson(level, lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")
    return {
        "lessonId": lesson.id,
        "questions": build_checkpoint(lesson, unit, course),
        "passPercent": PASS_PERCENT,
        "notice": "Practice checkpoint — not a CEFR/NCLC test, exam score, or certification.",
    }


@app.post("/api/learn/courses/{level}/lessons/{lesson_id}/checkpoint/submit")
async def submit_lesson_checkpoint(level: str, lesson_id: str, data: dict, user=Depends(require_auth)):
    course, unit, lesson = _find_attributed_lesson(level, lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")
    answers = data.get("answers") if isinstance(data.get("answers"), dict) else {}
    result = grade_checkpoint(lesson, unit, course, answers)
    progress = user.setdefault("progress", {})
    results = progress.setdefault("lesson_results", {})
    previous = results.get(lesson.id, {})
    results[lesson.id] = {
        "passed": bool(previous.get("passed")) or result["passed"],
        "score": max(int(previous.get("score") or 0), result["score"]),
        "total": result["total"],
        "percent": max(int(previous.get("percent") or 0), result["percent"]),
        "stars": max(int(previous.get("stars") or 0), result["stars"]),
    }
    storage.save_user(user)
    if result["passed"]:
        award_reward(storage, user, "lesson_complete", metadata={"lesson_id": lesson.id, "checkpoint": True})
        storage.save_user(user)
    return result


@app.get("/api/assessment/placement")
async def get_placement_check():
    return {
        "items": placement_items(),
        "notice": "Informal practice estimate only — not a CEFR/NCLC test or exam score.",
    }


@app.post("/api/assessment/placement/submit")
async def submit_placement_check(data: dict):
    answers = data.get("answers") or {}
    if not isinstance(answers, dict):
        raise HTTPException(status_code=400, detail="Invalid answers payload.")
    return evaluate_placement(answers)


@app.get("/api/learn/courses")
async def get_learn_courses():
    return {
        "levels": [
            {
                "level": level, "title": course.title,
                "description": course.description, "version": course.version,
                "contentStatus": course.contentStatus,
                "unitCount": len(course.units),
                "lessonCount": sum(len(unit.lessons) for unit in course.units),
                "lessonIds": [lesson.id for unit in course.units for lesson in unit.lessons],
                "provenance": {
                    "reviewState": course.provenance.review_state,
                    "attribution": course.provenance.attribution,
                    "sourceLinks": course.provenance.source_links,
                },
            }
            for level, course in ATTRIBUTED_CATALOG.items()
        ],
        "notice": "Practice pathways built from attributed published materials. Not CEFR/NCLC certification.",
    }


@app.get("/api/learn/courses/{level}")
async def get_learn_course(level: str):
    course = ATTRIBUTED_CATALOG.get(level.upper())
    if not course:
        raise HTTPException(status_code=404, detail="Course level not found")
    return {
        "level": course.level, "title": course.title, "description": course.description,
        "version": course.version, "contentStatus": course.contentStatus,
        "units": [{
            "id": u.id, "title": u.title, "titleFr": u.titleFr, "theme": u.theme,
            "description": u.description, "outcomes": u.outcomes, "capstone": u.capstone,
            "capstoneCriteria": u.capstoneCriteria, "descriptorIds": u.descriptor_ids,
            "modes": u.communicative_modes,
            "lessons": [{
                "id": l.id, "title": l.title, "titleFr": l.titleFr,
                "description": l.description, "objectives": l.objectives,
                "estimatedMinutes": l.estimatedMinutes, "skillTags": l.skillTags,
                "transferTask": l.transferTask, "selfCheck": l.selfCheck,
            } for l in u.lessons],
        } for u in course.units],
    }


@app.get("/api/learn/courses/{level}/lessons/{lesson_id}")
async def get_learn_lesson(level: str, lesson_id: str):
    course = ATTRIBUTED_CATALOG.get(level.upper())
    if not course:
        raise HTTPException(status_code=404, detail="Course level not found")
    for unit in course.units:
        for lesson in unit.lessons:
            if lesson.id == lesson_id:
                return {
                    **serialize_lesson(lesson, course, unit),
                    "descriptorIds": lesson.descriptor_ids,
                    "modes": lesson.communicative_modes,
                    "skillEvidence": lesson.skill_evidence,
                    "provenance": {
                        "reviewState": lesson.provenance.review_state,
                        "version": lesson.provenance.version,
                        "attribution": lesson.provenance.attribution,
                        "sourceLinks": lesson.provenance.source_links,
                    },
                }
    raise HTTPException(status_code=404, detail="Lesson not found")


# --- Course API ---

@app.get("/api/courses")
async def get_courses():
    return get_public_course_levels()

@app.get("/api/courses/{level}")
async def get_course_detail(level: str):
    course = require_public_course(level)
    return {
        'level': course.level, 'title': course.title, 'book': course.book,
        'description': course.description, 'cefrDescription': course.cefrDescription,
        'color': course.color, 'version': course.version,
        'contentStatus': course.contentStatus, 'levelOutcomes': course.levelOutcomes,
        'units': [{
            'id': u.id, 'title': u.title, 'titleFr': u.titleFr,
            'theme': u.theme, 'description': u.description,
            'outcomes': u.outcomes, 'skillTags': u.skillTags,
            'capstone': u.capstone, 'capstoneCriteria': u.capstoneCriteria,
            'lessons': [{
                'id': l.id, 'title': l.title, 'titleFr': l.titleFr,
                'description': l.description, 'objectives': l.objectives,
                'skillTags': l.skillTags, 'transferTask': l.transferTask,
                'selfCheck': l.selfCheck,
                'estimatedMinutes': l.estimatedMinutes,
                'hasVocabulary': bool(l.vocabulary),
                'hasGrammar': bool(l.grammar),
                'hasConjugation': l.conjugation is not None,
                'hasDialogue': bool(l.dialogue),
                'exerciseCount': len(l.exercises),
            } for l in u.lessons]
        } for u in course.units]
    }

@app.get("/api/courses/{level}/lessons/{lesson_id}")
async def get_lesson(level: str, lesson_id: str):
    course = require_public_course(level)
    for unit in course.units:
        for lesson in unit.lessons:
            if lesson.id == lesson_id:
                return {
                    'id': lesson.id, 'title': lesson.title, 'titleFr': lesson.titleFr,
                    'description': lesson.description, 'objectives': lesson.objectives,
                    'skillTags': lesson.skillTags, 'transferTask': lesson.transferTask,
                    'selfCheck': lesson.selfCheck,
                    'vocabulary': [{'fr': v.fr, 'en': v.en, 'ipa': v.ipa, 'example': v.example, 'exampleEn': v.exampleEn, 'category': v.category} for v in lesson.vocabulary],
                    'grammar': [{'title': g.title, 'explanation': g.explanation, 'examples': [{'fr': e.fr, 'en': e.en} for e in g.examples], 'table': {'headers': g.table.headers, 'rows': g.table.rows, 'caption': g.table.caption} if g.table else None, 'tip': g.tip} for g in lesson.grammar],
                    'conjugation': {
                        'verbs': [{'infinitive': v.infinitive, 'translation': v.translation, 'tense': v.tense, 'conjugations': v.conjugations, 'sentenceRule': v.sentenceRule, 'sentenceExamples': [{'fr': e.fr, 'en': e.en} for e in v.sentenceExamples]} for v in lesson.conjugation.verbs],
                        'practice': [{'id': e.id, 'type': e.type, 'prompt': e.prompt, 'promptFr': e.promptFr, 'options': e.options, 'answer': e.answer, 'explanation': e.explanation} for e in lesson.conjugation.practice],
                    } if lesson.conjugation else None,
                    'dialogue': [{'speaker': d.speaker, 'name': d.name, 'fr': d.fr, 'en': d.en} for d in lesson.dialogue],
                    'exercises': [{'id': e.id, 'type': e.type, 'prompt': e.prompt, 'promptFr': e.promptFr, 'options': e.options, 'answer': e.answer, 'explanation': e.explanation, 'pairs': e.pairs, 'wordBank': e.wordBank, 'words': e.words, 'audioText': e.audioText} for e in lesson.exercises],
                    'activities': [{'id': e.id, 'type': e.type, 'prompt': e.prompt, 'options': e.options, 'answer': e.answer, 'explanation': e.explanation, 'wordBank': e.wordBank, 'words': e.words, 'audioText': e.audioText} for e in lesson.activities],
                    'culturalNote': lesson.culturalNote,
                    'estimatedMinutes': lesson.estimatedMinutes,
                }
    raise HTTPException(404, "Lesson not found")


@app.get("/api/scenarios")
async def get_scenarios():
    return [{'id': s.id, 'label': s.label, 'labelFr': s.labelFr, 'description': s.description, 'icon': s.icon} for s in conversation_scenarios]


# --- User Settings ---

@app.get("/api/user")
async def get_user(user=Depends(require_auth)):
    level = user.get('level', 'A1')
    if not get_public_course(level):
        level = 'A1'
    return {"level": level, "name": user.get('name', ''), "username": user.get('username', '')}

@app.post("/api/user")
async def update_user(settings: UserSettings, user=Depends(require_auth)):
    if settings.level:
        requested_level = settings.level.upper()
        if not get_public_course(requested_level):
            raise HTTPException(status_code=400, detail="That course level is not currently available.")
        user['level'] = requested_level
    if settings.name: user['name'] = settings.name
    storage.save_user(user)
    return {"level": user.get('level', 'A1'), "name": user.get('name', ''), "username": user.get('username', '')}


# --- Conversations ---

@app.get("/api/conversations")
async def get_conversations(user=Depends(require_auth)):
    convs = user.get('conversations', {})
    return sorted(convs.values(), key=lambda x: x.get("updated", 0), reverse=True)

@app.post("/api/conversations")
async def create_conversation(conv: ConversationCreate, user=Depends(require_auth)):
    conv_id = str(uuid.uuid4())[:8]
    level = (conv.level or user.get('level', 'A1')).upper()
    if not get_public_course(level):
        if conv.level:
            raise HTTPException(status_code=400, detail="That course level is not currently available.")
        level = 'A1'
    user.setdefault('conversations', {})[conv_id] = {
        "id": conv_id, "title": conv.title or "New Chat",
        "level": level, "messages": [],
        "created": time.time(), "updated": time.time()
    }
    storage.save_user(user)
    return user['conversations'][conv_id]

@app.get("/api/conversations/{conv_id}")
async def get_conversation(conv_id: str, user=Depends(require_auth)):
    conv = user.get('conversations', {}).get(conv_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    return conv

@app.delete("/api/conversations/{conv_id}")
async def delete_conversation(conv_id: str, user=Depends(require_auth)):
    convs = user.get('conversations', {})
    if conv_id not in convs:
        raise HTTPException(404, "Conversation not found")
    del convs[conv_id]
    storage.save_user(user)
    return {"ok": True}


# --- Chat ---

def _trim_conversation(recent_messages, max_chars=24000, per_message_chars=6000):
    """Keep the newest messages that fit an approximate token budget.

    Character count is used as a cheap proxy (~4 chars/token). This prevents
    a few very long code-block replies from evicting all useful conversation
    history while keeping the prompt size predictable.
    """
    kept = []
    remaining = max_chars
    for item in reversed(list(recent_messages)):
        content = str(item.get("content", ""))
        if len(content) > per_message_chars:
            content = content[-per_message_chars:]
        if kept and len(content) > remaining:
            break
        remaining -= len(content)
        kept.append({"role": item.get("role", "user"), "content": content})
    return list(reversed(kept))


def _mid_turn_guidance(message: str) -> str:
    """Cheap, local check for confusion or off-topic drift (no extra LLM call)."""
    text = message.lower()
    if any(marker in text for marker in ("don't understand", "do not understand", "compris pas", "comprends pas", "répète", "repeat", "again", "trop difficile", "too hard")):
        return "\n\nSESSION CHECK: The learner may be confused. Slow down, repeat in simpler words, and offer one small step before continuing."
    if any(marker in text for marker in ("write code", "python", "math problem", "solve this equation")):
        return "\n\nSESSION CHECK: The message is off-topic. Politely redirect to French learning without scolding."
    return ""


def _prepare_chat(msg, user):
    """Reserve budget, validate input and build the provider message list."""
    check_daily_llm_budget(user)

    message = validate_user_text(msg.message, MAX_CHAT_MESSAGE_LENGTH, "message")
    level = (msg.level or user.get('level', 'A1')).upper()
    if not get_public_course(level):
        if msg.level:
            raise HTTPException(status_code=400, detail="That course level is not currently available.")
        level = 'A1'
    active_courses = get_enabled_courses()

    mode = msg.mode or detect_mode(message, level)

    lesson_ctx = None
    if msg.lesson_id:
        for course in active_courses:
            if course.level != level:
                continue
            for unit in course.units:
                for lesson in unit.lessons:
                    if lesson.id == msg.lesson_id:
                        lesson_ctx = {
                            'id': lesson.id, 'title': lesson.title, 'titleFr': lesson.titleFr,
                            'description': lesson.description, 'objectives': lesson.objectives,
                            'vocabulary': [{'fr': v.fr, 'en': v.en, 'ipa': v.ipa, 'example': v.example} for v in lesson.vocabulary] if lesson.vocabulary else [],
                            'grammar': [{'title': g.title, 'explanation': g.explanation, 'examples': [{'fr': e.fr, 'en': e.en} for e in g.examples]} for g in lesson.grammar] if lesson.grammar else [],
                            'dialogue': [{'speaker': d.speaker, 'name': d.name, 'fr': d.fr, 'en': d.en} for d in lesson.dialogue] if lesson.dialogue else [],
                            'culturalNote': lesson.culturalNote,
                        }
                        break
    elif mode == 'lesson':
        lesson_ctx = find_lesson_context(message, active_courses)

    scenario = None
    if msg.scenario_id:
        for s in conversation_scenarios:
            if s.id == msg.scenario_id:
                scenario = {'name': s.label, 'description': s.description}
                break

    weak_analysis = analyze_weak_areas(user.get('exercise_history', []), user.get('test_results', []))
    adjustments = get_difficulty_adjustments(level, weak_analysis)
    system_prompt = build_system_prompt(level=level, mode=mode, lesson_context=lesson_ctx, scenario=scenario)
    system_prompt += build_adaptive_prompt_addition(level, weak_analysis, adjustments)

    facts = storage.list_chat_facts(user["id"])
    if facts:
        system_prompt += (
            "\n\nLEARNER FACTS (shared by the learner — use them gently, never present as verified):\n"
            + "\n".join(f"- {fact}" for fact in facts)
        )
    system_prompt += _mid_turn_guidance(message)

    messages = [{"role": "system", "content": system_prompt}]
    conv = user.get('conversations', {}).get(msg.conv_id, {})
    messages.extend(_trim_conversation(conv.get("messages", [])[-15:]))
    messages.append({"role": "user", "content": message})
    return messages, message, mode, level


def _finalize_chat(user, msg, message, resp, mode, level):
    """Persist a successful exchange and return the client payload."""
    user_convs = user.get('conversations', {})
    if msg.conv_id and msg.conv_id in user_convs:
        user_convs[msg.conv_id]["messages"].append({"role": "user", "content": message})
        user_convs[msg.conv_id]["messages"].append({"role": "assistant", "content": resp})
        user_convs[msg.conv_id]["updated"] = time.time()
        if not user_convs[msg.conv_id].get("title_set"):
            user_convs[msg.conv_id]["title"] = message[:50]

    reward = award_reward(storage, user, "chat_message", metadata={"mode": mode, "level": level})
    storage.save_user(user)
    return {
        "response": resp,
        "mode": mode,
        "level": level,
        "xp_earned": reward["granted"],
        "total_xp": reward["total_xp"],
        "streak": reward["streak"],
    }


@app.post("/api/chat")
@limiter.limit("30/minute")
async def chat(request: Request, msg: ChatMessage, user=Depends(require_auth)):
    messages, message, mode, level = _prepare_chat(msg, user)
    try:
        r = await call_nvidia(messages, max_tokens=CHAT_MAX_TOKENS)
        resp = extract_assistant_text(r)
        resp, blocked = sanitize_output(resp)
        if blocked:
            log_event("ai.output.blocked", logging.WARNING, operation="chat", outcome="blocked")
    except ProviderResponseInvalid as exc:
        logger.error("Chat provider returned unusable content: %s", exc.reason)
        raise HTTPException(status_code=502, detail="The tutor produced an empty response. Please try again.")
    except HTTPException:
        raise
    except Exception:
        logger.exception("Chat LLM call failed")
        raise HTTPException(status_code=503, detail="The tutor is temporarily unavailable. Please try again.")
    return _finalize_chat(user, msg, message, resp, mode, level)


@app.post("/api/chat/stream")
@limiter.limit("30/minute")
async def chat_stream(request: Request, msg: ChatMessage, user=Depends(require_auth)):
    """SSE variant of /api/chat: emits delta events then a final done event."""
    messages, message, mode, level = _prepare_chat(msg, user)

    async def event_stream():
        chunks = []
        try:
            async for delta in stream_chat(messages, max_tokens=CHAT_MAX_TOKENS):
                chunks.append(delta)
                allowed, reason = check_output("".join(chunks))
                if not allowed:
                    log_event("ai.output.blocked", logging.WARNING, operation="chat_stream", reason=reason)
                    yield "data: " + json.dumps({"error": SAFE_REPLY}) + "\n\n"
                    return
                yield "data: " + json.dumps({"delta": delta}) + "\n\n"
            resp = "".join(chunks).strip()
            if not resp:
                raise ProviderResponseInvalid("empty completion")
            result = _finalize_chat(user, msg, message, resp, mode, level)
            yield "data: " + json.dumps({"done": True, **result}) + "\n\n"
        except ProviderResponseInvalid as exc:
            logger.error("Streaming chat returned unusable content: %s", exc.reason)
            yield "data: " + json.dumps({"error": "The tutor produced an empty response. Please try again."}) + "\n\n"
        except HTTPException as exc:
            yield "data: " + json.dumps({"error": exc.detail}) + "\n\n"
        except Exception:
            logger.exception("Streaming chat failed")
            yield "data: " + json.dumps({"error": "The tutor is temporarily unavailable. Please try again."}) + "\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# --- Exercise checking ---

@app.post("/api/check-exercise")
async def check_exercise(req: ExerciseCheck, user=Depends(require_auth)):
    exercise = req.exercise_data or {}
    is_correct, explanation = check_answer(exercise, req.answer)
    
    progress = user.setdefault('progress', {"xp": 0})
    if is_correct:
        award_reward(storage, user, "exercise_correct", metadata={"exercise_id": req.exercise_id})

    # Track exercise history
    history_entry = {
        'exercise_id': req.exercise_id,
        'type': exercise.get('type', 'unknown'),
        'answer': req.answer,
        'correct': is_correct,
        'explanation': explanation,
        'level': user.get('level', 'A1'),
        'timestamp': time.time(),
    }
    user.setdefault('exercise_history', []).append(history_entry)
    
    # Keep only last 500 entries
    if len(user['exercise_history']) > 500:
        user['exercise_history'] = user['exercise_history'][-500:]
    
    storage.save_user(user)
    
    return {
        "correct": is_correct,
        "explanation": explanation,
        "xp_earned": 10 if is_correct else 0,
        "total_xp": progress.get('xp', 0),
    }


# --- Exercise History ---

@app.get("/api/exercise-history")
async def get_exercise_history(limit: int = 50, user=Depends(require_auth)):
    return user.get('exercise_history', [])[-limit:]

@app.get("/api/exercise-stats")
async def get_exercise_stats(user=Depends(require_auth)):
    history = user.get('exercise_history', [])
    if not history:
        return {"total": 0, "correct": 0, "accuracy": 0, "by_type": {}, "weak_areas": []}
    
    total = len(history)
    correct = sum(1 for h in history if h.get('correct'))
    
    # Stats by exercise type
    by_type = {}
    for h in history:
        t = h.get('type', 'unknown')
        if t not in by_type:
            by_type[t] = {'total': 0, 'correct': 0}
        by_type[t]['total'] += 1
        if h.get('correct'):
            by_type[t]['correct'] += 1
    
    # Calculate accuracy by type and identify weak areas
    weak_areas = []
    for t, stats in by_type.items():
        accuracy = (stats['correct'] / stats['total'] * 100) if stats['total'] > 0 else 0
        stats['accuracy'] = round(accuracy)
        if accuracy < 60 and stats['total'] >= 3:
            weak_areas.append({'type': t, 'accuracy': round(accuracy), 'total': stats['total']})
    
    weak_areas.sort(key=lambda x: x['accuracy'])
    
    return {
        "total": total,
        "correct": correct,
        "accuracy": round((correct / total) * 100) if total > 0 else 0,
        "by_type": by_type,
        "weak_areas": weak_areas,
        "recent_accuracy": round((correct / total) * 100) if total > 0 else 0,
    }


# --- Progress ---

@app.get("/api/progress")
async def get_progress(user=Depends(require_auth)):
    return user.get('progress', {})

@app.post("/api/progress/complete-lesson")
async def complete_lesson(data: dict, user=Depends(require_auth)):
    lesson_id = data.get('lesson_id')
    score = data.get('score', 0)
    progress = user.setdefault('progress', {})
    if lesson_id and lesson_id not in progress.get('lessons_completed', []):
        progress.setdefault('lessons_completed', []).append(lesson_id)
        award_reward(storage, user, "lesson_complete", metadata={"lesson_id": lesson_id})
        ref_code = user.get("referred_by")
        if ref_code and not user.get("referral_rewarded"):
            referrer = storage.find_user_by_referral_code(ref_code)
            if referrer and referrer["id"] != user["id"]:
                award_reward(storage, referrer, "lesson_complete", metadata={"referral": user["id"]})
                storage.save_user(referrer)
            user["referral_rewarded"] = True
    storage.save_user(user)
    return progress

@app.get("/api/streaks")
async def get_streaks(user=Depends(require_auth)):
    """Return the current streak as stored. Read-only (Task 4.4): streak
    mutations live in /api/chat (and other action endpoints), not here.
    Calling GET twice in a row must NOT change stored state."""
    progress = user.get('progress', {})
    return {
        "current": progress.get("streak", 0),
        "best": progress.get("best_streak", 0),
        "last_active": progress.get("last_active"),
    }


@app.get("/api/rewards/summary")
async def get_reward_summary(user=Depends(require_auth)):
    """Authoritative reward state from the ledger, with badge definitions."""
    summary = storage.reward_summary(user["id"], reward_day())
    lesson_results = user.get("progress", {}).get("lesson_results", {})
    summary["totalStars"] = sum(int(item.get("stars") or 0) for item in lesson_results.values())
    summary["badgeDefinitions"] = [
        {"id": key, "description": value} for key, value in REWARD_BADGES.items()
    ]
    summary["dailyCap"] = DAILY_XP_CAP
    return summary


# --- Flashcards ---

@app.get("/api/flashcards")
async def get_all_flashcards(user=Depends(require_auth)):
    return list(user.get('flashcards', {}).values())

@app.get("/api/flashcards/due")
async def get_due_flashcards(user=Depends(require_auth)):
    cards = list(user.get('flashcards', {}).values())
    return get_due_cards(cards)

@app.get("/api/flashcards/stats")
async def get_flashcard_stats(user=Depends(require_auth)):
    cards = list(user.get('flashcards', {}).values())
    return get_review_stats(cards)

@app.post("/api/flashcards")
async def create_flashcard_endpoint(req: FlashcardCreate, user=Depends(require_auth)):
    card = create_flashcard(
        front=req.front, back=req.back, card_type=req.card_type,
        level=req.level or user.get('level', 'A1'),
        lesson_id=req.lesson_id, meta=req.meta
    )
    user.setdefault('flashcards', {})[card['id']] = card
    storage.save_user(user)
    return card

@app.post("/api/flashcards/bulk")
async def create_bulk_flashcards(cards: list[FlashcardCreate], user=Depends(require_auth)):
    created = []
    user_flashcards = user.setdefault('flashcards', {})
    for req in cards:
        card = create_flashcard(
            front=req.front, back=req.back, card_type=req.card_type,
            level=req.level or user.get('level', 'A1'),
            lesson_id=req.lesson_id, meta=req.meta
        )
        user_flashcards[card['id']] = card
        created.append(card)
    storage.save_user(user)
    return {"created": len(created), "cards": created}

@app.post("/api/flashcards/{card_id}/review")
async def review_flashcard_endpoint(card_id: str, req: FlashcardReview, user=Depends(require_auth)):
    user_flashcards = user.get('flashcards', {})
    if card_id not in user_flashcards:
        raise HTTPException(404, "Card not found")
    card = review_flashcard(user_flashcards[card_id], req.quality)
    user_flashcards[card_id] = card
    reward = award_reward(storage, user, "flashcard_review", metadata={"card_id": card_id})
    storage.save_user(user)
    return {"card": card, "xp_earned": reward["granted"], "total_xp": reward["total_xp"]}

@app.delete("/api/flashcards/{card_id}")
async def delete_flashcard(card_id: str, user=Depends(require_auth)):
    user_flashcards = user.get('flashcards', {})
    if card_id in user_flashcards:
        del user_flashcards[card_id]
        storage.save_user(user)
    return {"ok": True}

@app.delete("/api/flashcards")
async def clear_flashcards(user=Depends(require_auth)):
    user['flashcards'] = {}
    storage.save_user(user)
    return {"ok": True}


# --- Vocabulary Practice ---

@app.post("/api/practice/lesson/{level}/{lesson_id}")
async def lesson_practice(level: str, lesson_id: str):
    """Generate a full practice set from a lesson's exercises."""
    course = require_public_course(level)
    for unit in course.units:
        for lesson in unit.lessons:
            if lesson.id == lesson_id:
                exercises = []
                # Add lesson exercises
                for e in lesson.exercises:
                    ex = {'id': e.id, 'type': e.type, 'prompt': e.prompt, 'promptFr': e.promptFr,
                          'options': e.options, 'answer': e.answer, 'acceptable': e.acceptable,
                          'explanation': e.explanation, 'pairs': e.pairs, 'wordBank': e.wordBank,
                          'words': e.words, 'audioText': e.audioText, 'hint': e.hint}
                    exercises.append(ex)
                # Add activities
                for e in lesson.activities:
                    ex = {'id': e.id, 'type': e.type, 'prompt': e.prompt,
                          'options': e.options, 'answer': e.answer, 'acceptable': e.acceptable,
                          'explanation': e.explanation, 'wordBank': e.wordBank,
                          'words': e.words, 'audioText': e.audioText}
                    exercises.append(ex)
                # Add conjugation practice
                if lesson.conjugation and lesson.conjugation.practice:
                    for e in lesson.conjugation.practice:
                        ex = {'id': e.id, 'type': e.type, 'prompt': e.prompt, 'promptFr': e.promptFr,
                              'options': e.options, 'answer': e.answer, 'acceptable': e.acceptable,
                              'explanation': e.explanation}
                        exercises.append(ex)
                
                return {
                    'lesson': {'id': lesson.id, 'title': lesson.title, 'titleFr': lesson.titleFr},
                    'exercises': exercises,
                    'total': len(exercises),
                }
    raise HTTPException(404, "Lesson not found")


@app.post("/api/practice/vocab-quiz")
async def vocab_quiz(req: VocabQuizRequest):
    """Generate a vocabulary quiz from course data."""
    course = require_public_course(req.level)
    all_vocab = []
    
    if req.lesson_id:
        for unit in course.units:
            for lesson in unit.lessons:
                if lesson.id == req.lesson_id and lesson.vocabulary:
                    all_vocab.extend([{'fr': v.fr, 'en': v.en, 'ipa': v.ipa, 'example': v.example, 'exampleEn': v.exampleEn, 'category': v.category} for v in lesson.vocabulary])
    else:
        for unit in course.units:
            for lesson in unit.lessons:
                if lesson.vocabulary:
                    all_vocab.extend([{'fr': v.fr, 'en': v.en, 'ipa': v.ipa, 'example': v.example, 'exampleEn': v.exampleEn, 'category': v.category} for v in lesson.vocabulary])
    
    if not all_vocab:
        # Generate from AI if no course data
        return {"quiz": None, "message": "No vocabulary data available for this level yet. Ask the AI to teach you vocabulary!"}
    
    quiz = generate_vocab_quiz(all_vocab, n=req.count)
    return {"quiz": quiz}

@app.post("/api/practice/conj-quiz")
async def conj_quiz(req: VocabQuizRequest):
    """Generate a conjugation quiz from course data."""
    course = require_public_course(req.level)
    all_conj = None
    
    if req.lesson_id:
        for unit in course.units:
            for lesson in unit.lessons:
                if lesson.id == req.lesson_id and lesson.conjugation:
                    all_conj = {
                        'verbs': [{'infinitive': v.infinitive, 'translation': v.translation, 'tense': v.tense, 'conjugations': v.conjugations} for v in lesson.conjugation.verbs]
                    }
                    break
    else:
        for unit in course.units:
            for lesson in unit.lessons:
                if lesson.conjugation:
                    all_conj = {
                        'verbs': [{'infinitive': v.infinitive, 'translation': v.translation, 'tense': v.tense, 'conjugations': v.conjugations} for v in lesson.conjugation.verbs]
                    }
                    break
        if not all_conj:
            for unit in course.units:
                for lesson in unit.lessons:
                    if lesson.conjugation:
                        if not all_conj:
                            all_conj = {'verbs': []}
                        all_conj['verbs'].extend([{'infinitive': v.infinitive, 'translation': v.translation, 'tense': v.tense, 'conjugations': v.conjugations} for v in lesson.conjugation.verbs])
    
    if not all_conj or not all_conj.get('verbs'):
        return {"quiz": None, "message": "No conjugation data available. Ask the AI to teach you verb conjugation!"}
    
    quiz = generate_conj_quiz(all_conj, n=req.count)
    return {"quiz": quiz}

@app.post("/api/practice/fill-blank")
async def fill_blank_practice(req: VocabQuizRequest):
    """Generate fill-in-the-blank vocabulary exercises."""
    course = require_public_course(req.level)
    all_vocab = []
    
    for unit in course.units:
        for lesson in unit.lessons:
            if req.lesson_id and lesson.id != req.lesson_id:
                continue
            if lesson.vocabulary:
                all_vocab.extend([{'fr': v.fr, 'en': v.en, 'ipa': v.ipa} for v in lesson.vocabulary])
    
    if not all_vocab:
        return {"exercises": [], "message": "No vocabulary data available."}
    
    exercises = generate_fill_blank_vocab(all_vocab, n=req.count)
    return {"exercises": exercises}

@app.get("/api/exam/formats")
async def get_exam_formats():
    """Versioned, sourced exam-format reference (never a score prediction)."""
    return {
        "formats": {key: public_format(spec) for key, spec in EXAM_FORMATS.items()},
        "notice": "Original, unofficial practice. Verify current requirements with IRCC and the test owners.",
    }


@app.get("/api/exam/practice/{exam}/{skill}")
async def get_exam_practice(exam: str, skill: str):
    """Original, unofficial practice items (no answer key sent to the client)."""
    exam = exam.upper()
    if exam not in {"TEF", "TCF"} or skill.lower() not in {"reading", "listening"}:
        raise HTTPException(status_code=400, detail="Unknown practice mission.")
    return {
        "items": get_practice_items(exam, skill),
        "specSources": SPEC_SOURCES,
        "notice": "Original practice items written from published task descriptions. Not real or past exam questions.",
    }


@app.get("/api/exam/tasks/{exam}/{skill}")
async def get_exam_tasks(exam: str, skill: str):
    exam = exam.upper()
    if exam not in {"TEF", "TCF"} or skill.lower() not in {"writing", "speaking"}:
        raise HTTPException(status_code=400, detail="Unknown task type")
    return {
        "tasks": public_exam_tasks(exam, skill),
        "notice": "Original unofficial practice. Not an official score, CEFR/NCLC level, or exam certificate.",
    }


@app.post("/api/exam/tasks/check")
async def check_exam_task(data: dict):
    task_id = str(data.get("task_id") or "")
    text = str(data.get("response") or "")
    result = check_exam_response(task_id, text)
    if not result.get("found"):
        raise HTTPException(status_code=404, detail="Unknown task")
    return result


@app.post("/api/exam/tasks/attempt")
async def save_exam_task_attempt(data: dict, user=Depends(require_auth)):
    exam = str(data.get("exam") or "").upper()
    skill = str(data.get("skill") or "").lower()
    task_id = str(data.get("task_id") or "")
    response = str(data.get("response") or "")
    if exam not in {"TEF", "TCF"} or skill not in {"writing", "speaking"} or not task_id or not response.strip():
        raise HTTPException(status_code=400, detail="Invalid task attempt")
    check = check_exam_response(task_id, response)
    saved = storage.add_exam_task_attempt(
        user["id"], exam, skill, task_id, response,
        int(data.get("self_rating") or 0), check.get("wordCount", 0),
    )
    storage.record_event(user["id"], "exam_task_attempt", {"exam": exam, "skill": skill})
    return {"ok": True, **saved, **check}


@app.get("/api/practice/resources")
async def get_practice_resources():
    """Licence-aware registry of official samples and open question banks."""
    return {
        "resources": public_practice_resources(),
        "notice": "Official samples are linked only, never hosted. Open items may be adapted only where the licence allows commercial use and attribution is given.",
    }


@app.post("/api/exam/practice/grade")
async def grade_exam_practice(data: dict):
    exam = str(data.get("exam") or "").upper()
    skill = str(data.get("skill") or "").lower()
    answers = data.get("answers") or {}
    if exam not in {"TEF", "TCF"} or skill not in {"reading", "listening"} or not isinstance(answers, dict):
        raise HTTPException(status_code=400, detail="Invalid practice submission.")
    return grade_practice(exam, skill, answers)


@app.get("/api/mock-tests")
async def get_mock_tests():
    """List available mock tests."""
    return [{'type': t.type, 'name': t.name, 'fullName': t.fullName, 'description': t.description,
             'administeredBy': t.administeredBy, 'usedFor': t.usedFor, 'color': t.color,
             'formatSourceUrl': t.formatSourceUrl, 'practiceNotice': t.practiceNotice,
             'sections': [{'id': s.id, 'title': s.title, 'titleFr': s.titleFr, 'description': s.description,
                           'icon': s.icon, 'questionCount': s.questionCount, 'officialQuestionCount': s.officialQuestionCount,
                           'officialTaskCount': s.officialTaskCount, 'durationMinutes': s.durationMinutes,
                           'tasks': [asdict(task) for task in s.tasks]}
                          for s in t.sections]} for t in mock_tests]

@app.get("/api/mock-tests/{test_type}")
async def get_mock_test(test_type: str):
    """Get a mock test with all questions."""
    test = get_test(test_type)
    return {
        'type': test.type, 'name': test.name, 'fullName': test.fullName,
        'description': test.description, 'color': test.color,
        'administeredBy': test.administeredBy, 'usedFor': test.usedFor,
        'formatSourceUrl': test.formatSourceUrl, 'practiceNotice': test.practiceNotice,
        'sections': [{
            'id': s.id, 'title': s.title, 'titleFr': s.titleFr,
            'description': s.description, 'icon': s.icon,
            'questionCount': s.questionCount, 'officialQuestionCount': s.officialQuestionCount,
            'officialTaskCount': s.officialTaskCount, 'durationMinutes': s.durationMinutes,
            'tasks': [asdict(task) for task in s.tasks],
            'questions': [{'id': q.id, 'type': q.type, 'prompt': q.prompt, 'promptFr': q.promptFr,
                           'options': q.options, 'audioText': q.audioText, 'level': q.level}
                          for q in s.questions]
        } for s in test.sections]
    }

@app.get("/api/mock-tests/{test_type}/sections/{section_id}")
async def get_test_section(test_type: str, section_id: str):
    """Get a specific test section with questions."""
    test = get_test(test_type)
    for s in test.sections:
        if s.id == section_id:
            return {
                'id': s.id, 'title': s.title, 'titleFr': s.titleFr,
                'description': s.description, 'icon': s.icon,
                'questionCount': s.questionCount, 'officialQuestionCount': s.officialQuestionCount,
                'officialTaskCount': s.officialTaskCount, 'durationMinutes': s.durationMinutes,
                'tasks': [asdict(task) for task in s.tasks],
                'questions': [{'id': q.id, 'type': q.type, 'prompt': q.prompt, 'promptFr': q.promptFr,
                               'options': q.options, 'audioText': q.audioText, 'level': q.level}
                              for q in s.questions]
            }
    raise HTTPException(404, "Section not found")

@app.post("/api/mock-tests/{test_type}/submit")
async def submit_test(test_type: str, data: dict, user=Depends(require_auth)):
    """Submit test answers and get results."""
    answers = data.get('answers', {})  # {question_id: selected_index}
    section_id = data.get('section_id')
    duration_sec = data.get('duration_sec', 0)
    
    test = get_test(test_type)
    correct = 0
    total = 0
    details = []
    
    for s in test.sections:
        if section_id and s.id != section_id:
            continue
        for q in s.questions:
            total += 1
            user_answer = answers.get(q.id)
            is_correct = user_answer == q.answer
            if is_correct:
                correct += 1
            details.append({
                'question_id': q.id, 'correct': is_correct,
                'user_answer': user_answer, 'correct_answer': q.answer,
                'explanation': q.explanation
            })
    
    score = round((correct / total) * 100) if total > 0 else 0
    
    result = {
        'testType': test.type, 'section': section_id or 'all',
        'score': score, 'correct': correct, 'total': total,
        'durationSec': duration_sec,
        'scoreNote': 'Accuracy on included practice questions only; open writing/speaking tasks are not scored. This is not an official TEF/TCF score or CEFR/NCLC level estimate.',
        'takenAt': datetime.datetime.now().isoformat(),
        'details': details,
    }

    user.setdefault('test_results', []).append(result)
    # Cap test_results (Task 3.1): bounds blast radius of any lost-update, and
    # keeps the JSON blob size bounded for the whole save.
    if len(user['test_results']) > 500:
        user['test_results'] = user['test_results'][-500:]
    award_reward(storage, user, "exam_question_correct", multiplier=correct, metadata={"test_type": test_type})
    storage.save_user(user)

    return result

@app.get("/api/test-results")
async def get_test_results(limit: int = 20, user=Depends(require_auth)):
    results = user.get('test_results', [])[-max(1, min(limit, 100)):]
    return [{key: value for key, value in result.items() if key not in {'level', 'levelBreakdown'}} for result in results]

@app.get("/api/test-results/stats")
async def get_test_stats(user=Depends(require_auth)):
    results = user.get('test_results', [])
    if not results:
        return {'total': 0, 'by_type': {}, 'avg_score': 0, 'best_scores': {}}
    
    by_type = {}
    for r in results:
        t = r.get('testType', 'unknown')
        if t not in by_type:
            by_type[t] = {'total': 0, 'scores': []}
        by_type[t]['total'] += 1
        by_type[t]['scores'].append(r.get('score', 0))
    
    for t, stats in by_type.items():
        stats['avg_score'] = round(sum(stats['scores']) / len(stats['scores'])) if stats['scores'] else 0
        stats['best_score'] = max(stats['scores']) if stats['scores'] else 0
        del stats['scores']
    
    all_scores = [r.get('score', 0) for r in results]
    
    return {
        'total': len(results),
        'by_type': by_type,
        'avg_score': round(sum(all_scores) / len(all_scores)) if all_scores else 0,
        'best_scores': {t: stats.get('best_score', 0) for t, stats in by_type.items()},
    }


# ============================================================
# Exam Simulation Mode
# ============================================================

@app.get("/api/exam/sets/{test_type}")
async def get_exam_sets(test_type: str):
    """Get all practice sets for a test type."""
    test = get_test(test_type.upper())
    return {
        'type': test.type,
        'name': test.name,
        'fullName': test.fullName,
        'description': test.description,
        'administeredBy': test.administeredBy,
        'usedFor': test.usedFor,
        'color': test.color,
        'formatSourceUrl': test.formatSourceUrl,
        'practiceNotice': test.practiceNotice,
        'studyPlan': get_exam_study_plan(),
        'preparation': get_exam_preparation(test_type),
        'sections': get_all_section_sets(test_type),
    }

@app.get("/api/exam/sets/{test_type}/{section_id}")
async def get_section_detail(test_type: str, section_id: str):
    """Get section details with practice set list."""
    test = get_test(test_type.upper())
    for s in test.sections:
        if s.id == section_id:
            return {
                'id': s.id,
                'title': s.title,
                'titleFr': s.titleFr,
                'description': s.description,
                'icon': s.icon,
                'questionCount': s.officialQuestionCount,
                'taskCount': s.officialTaskCount,
                'practiceQuestionCount': get_short_practice_question_count(test_type, s.id),
                'practiceTaskCount': len(s.tasks),
                'durationMinutes': s.durationMinutes,
                'tasks': [asdict(task) for task in s.tasks],
                'sets': get_section_sets(test_type, section_id),
            }
    raise HTTPException(404, "Section not found")

@app.get("/api/exam/tasks/{test_type}/{section_id}/{task_id}")
async def get_exam_task(test_type: str, section_id: str, task_id: str):
    """Get an original, unscored writing or speaking practice task."""
    test = get_test(test_type.upper())
    task = get_task(test_type, section_id, task_id)
    if task is None:
        raise HTTPException(404, "Practice task not found")
    section = next((item for item in test.sections if item.id == section_id), None)
    return {
        'testType': test.type,
        'testName': test.name,
        'section': section_id,
        'sectionTitle': section.title if section else section_id,
        'sectionDurationMinutes': section.durationMinutes if section else None,
        'formatSourceUrl': test.formatSourceUrl,
        'practiceNotice': test.practiceNotice,
        'task': task,
    }

@app.get("/api/exam/questions/{test_type}/{section_id}/{set_num}")
@limiter.limit("30/minute")
async def get_exam_questions(request: Request, test_type: str, section_id: str, set_num: int):
    """Get questions for a specific practice set."""
    if set_num < 1 or set_num > PRACTICE_SETS_COUNT:
        raise HTTPException(400, f"Set number must be 1-{PRACTICE_SETS_COUNT}")
    
    questions = get_practice_set_questions(test_type, section_id, set_num)
    if not questions:
        return {"questions": [], "message": "No questions are available for this set. Return to the practice menu."}

    set_info = next((item for item in get_section_sets(test_type, section_id) if item['setNum'] == set_num), {})
    # Task 3.6 (S7 fix): strip answer+explanation so users can't read them in
    # the network tab. The submit endpoint returns them with grading.
    sanitized = [
        {k: v for k, v in q.items() if k not in ('answer', 'explanation')}
        for q in questions
    ]
    full_length = bool(set_info.get('fullLengthSimulation'))
    single_play_audio = full_length and test_type.upper() == 'TCF' and section_id == 'listening'
    return {
        "questions": sanitized,
        "total": len(sanitized),
        "timeLimitMinutes": set_info.get('timeLimitMinutes'),
        "fullLengthSimulation": full_length,
        "reusesShortPracticeItems": bool(set_info.get('reusesShortPracticeItems')),
        "singlePlayAudio": single_play_audio,
    }

@app.post("/api/exam/submit/{test_type}/{section_id}/{set_num}")
@limiter.limit("20/minute")
async def submit_exam(request: Request, test_type: str, section_id: str, set_num: int, data: dict, user=Depends(require_auth)):
    """Submit exam answers and get results with level estimation."""
    answers = data.get('answers', {})
    duration_sec = data.get('duration_sec', 0)
    
    questions = get_practice_set_questions(test_type, section_id, set_num)
    if not questions:
        raise HTTPException(400, "No questions for this set")
    
    correct = 0
    total = len(questions)
    details = []
    
    for q in questions:
        user_answer = answers.get(q['id'])
        is_correct = user_answer == q['answer']
        if is_correct:
            correct += 1
        details.append({
            'question_id': q['id'],
            'correct': is_correct,
            'user_answer': user_answer,
            'correct_answer': q['answer'],
            'prompt': q.get('prompt', '')[:100],
            'explanation': q.get('explanation', ''),
        })
    
    score = round((correct / total) * 100) if total > 0 else 0
    
    set_info = next((item for item in get_section_sets(test_type, section_id) if item['setNum'] == set_num), {})
    result = {
        'testType': test_type.upper(),
        'section': section_id,
        'setNum': set_num,
        'fullLengthSimulation': bool(set_info.get('fullLengthSimulation')),
        'score': score,
        'correct': correct,
        'total': total,
        'durationSec': duration_sec,
        'scoreNote': 'Practice-item accuracy only; this is not an official TEF/TCF score or CEFR/NCLC level estimate.',
        'takenAt': datetime.datetime.now().isoformat(),
        'details': details,
    }

    user.setdefault('test_results', []).append(result)
    # Cap test_results (Task 3.1): bounds blast radius of any lost-update, and
    # keeps the JSON blob size bounded for the whole save.
    if len(user['test_results']) > 500:
        user['test_results'] = user['test_results'][-500:]
    award_reward(storage, user, "exam_question_correct", multiplier=correct, metadata={"test_type": test_type})
    storage.save_user(user)

    return result

@app.get("/api/exam/history/{test_type}")
async def get_exam_history(test_type: str, user=Depends(require_auth)):
    """Get practice history without legacy, unsupported level estimates."""
    results = user.get('test_results', [])
    return [
        {key: value for key, value in result.items() if key not in {'level', 'levelBreakdown'}}
        for result in results
        if result.get('testType') == test_type.upper()
    ]

@app.get("/api/adaptive/analysis")
async def get_adaptive_analysis(user=Depends(require_auth)):
    """Get adaptive difficulty analysis for the current user."""
    user_history = user.get('exercise_history', [])
    user_test_results = user.get('test_results', [])
    level = user.get('level', 'A1')
    
    analysis = analyze_weak_areas(user_history, user_test_results)
    adjustments = get_difficulty_adjustments(level, analysis)
    
    return {
        'analysis': analysis,
        'adjustments': adjustments,
        'level': level,
        'levelName': LEVEL_NAMES.get(level, 'A1'),
    }


class ContentIngestRequest(BaseModel):
    text: str
    level: Optional[str] = None

class WritingCorrectionRequest(BaseModel):
    text: str
    level: Optional[str] = None

@app.post("/api/writing/correct")
async def correct_writing(req: WritingCorrectionRequest, user=Depends(require_auth)):
    """Correct French writing with inline annotations."""
    # Task 3.9: per-user daily LLM budget.
    check_daily_llm_budget(user)

    text = validate_user_text(req.text, MAX_WRITING_TEXT_LENGTH, "text")
    level = (req.level or user.get('level', 'A1')).upper()
    if not get_public_course(level):
        if req.level:
            raise HTTPException(status_code=400, detail="That course level is not currently available.")
        level = 'A1'
    system_prompt = build_writing_correction_prompt(text, level)
    
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"Please correct this French text:\n\n{text}"}
    ]
    
    try:
        r = await call_nvidia(messages, operation="writing_correction")
        resp = extract_assistant_text(r)
        resp, blocked = sanitize_output(resp)
        if blocked:
            log_event("ai.output.blocked", logging.WARNING, operation="writing_correction", outcome="blocked")
    except ProviderResponseInvalid as exc:
        logger.error("Writing correction provider returned unusable content: %s", exc.reason)
        raise HTTPException(
            status_code=502,
            detail="The writing coach produced an empty response. Please try again.",
        )
    except HTTPException:
        raise
    except Exception:
        logger.exception("Writing correction AI call failed")
        raise HTTPException(status_code=503, detail="AI service is temporarily unavailable. Please try again.")

    # Parse structured correction
    correction = parse_correction_response(resp)
    
    # Format for display
    formatted = format_correction_for_display(correction)
    
    reward = award_reward(storage, user, "writing_correction", metadata={"level": level})
    storage.save_user(user)

    return {
        "response": resp,
        "correction": correction,
        "formatted": formatted,
        "xp_earned": reward["granted"],
        "total_xp": reward["total_xp"],
    }


@app.post("/api/content/ingest")
async def ingest_content(req: ContentIngestRequest, user=Depends(require_auth)):
    """Process French text content to extract vocabulary, flashcards, and quizzes."""
    level = req.level or user.get('level', 'A1')
    result = process_french_content(req.text, level)
    
    # Auto-create flashcards from extracted vocabulary
    if result['flashcards']:
        user_flashcards = user.setdefault('flashcards', {})
        for card_data in result['flashcards']:
            card = create_flashcard(
                front=card_data['front'], back=card_data['back'],
                card_type=card_data['card_type'], level=card_data['level'],
                meta=card_data.get('meta', {})
            )
            user_flashcards[card['id']] = card
        storage.save_user(user)
    
    return {
        'vocabulary': result['vocabulary'],
        'flashcards_count': len(result['flashcards']),
        'quiz': result['quiz'],
        'summary': result['summary'],
    }


@app.get("/api/exam/stats/{test_type}")
async def get_exam_stats(test_type: str, user=Depends(require_auth)):
    """Get detailed stats for a test type."""
    results = [r for r in user.get('test_results', []) if r.get('testType') == test_type.upper()]
    
    if not results:
        return {'total': 0, 'avg_score': 0, 'best_score': 0, 'by_section': {}, 'recent': [],
                'scoreNote': 'Practice-item accuracy only; not an official TEF/TCF score or CEFR/NCLC level estimate.'}
    
    scores = [r.get('score', 0) for r in results]
    
    by_section = {}
    for r in results:
        s = r.get('section', 'unknown')
        if s not in by_section:
            by_section[s] = {'total': 0, 'scores': []}
        by_section[s]['total'] += 1
        by_section[s]['scores'].append(r.get('score', 0))
    
    for s, stats in by_section.items():
        stats['avg_score'] = round(sum(stats['scores']) / len(stats['scores'])) if stats['scores'] else 0
        stats['best_score'] = max(stats['scores']) if stats['scores'] else 0
        del stats['scores']
    
    recent = [
        {key: value for key, value in result.items() if key not in {'level', 'levelBreakdown'}}
        for result in results[-5:]
    ]
    return {
        'total': len(results),
        'avg_score': round(sum(scores) / len(scores)),
        'best_score': max(scores),
        'by_section': by_section,
        'recent': recent,
        'scoreNote': 'Practice-item accuracy only; not an official TEF/TCF score or CEFR/NCLC level estimate.',
    }


@app.get("/api/practice/word-of-day")
async def word_of_day(user=Depends(require_auth)):
    course = get_public_course(user.get('level', 'A1')) or require_public_course('A1')
    all_vocab = []
    for unit in course.units:
        for lesson in unit.lessons:
            if lesson.vocabulary:
                all_vocab.extend([{'fr': v.fr, 'en': v.en, 'ipa': v.ipa, 'example': v.example, 'exampleEn': v.exampleEn} for v in lesson.vocabulary])
    
    word = get_word_of_day(all_vocab)
    return {"word": word, "level": user.get('level', 'A1')}

@app.get("/api/practice/vocab-categories")
async def vocab_categories(level: str = "A1"):
    """Get vocabulary grouped by category."""
    course = require_public_course(level)
    all_vocab = []
    for unit in course.units:
        for lesson in unit.lessons:
            if lesson.vocabulary:
                all_vocab.extend([{'fr': v.fr, 'en': v.en, 'ipa': v.ipa, 'example': v.example, 'category': v.category} for v in lesson.vocabulary])
    
    categories = categorize_vocabulary(all_vocab)
    return {cat: words for cat, words in categories.items()}


# ============================================================
# Phase 4: Collaboration — Comments, Share, Export
# ============================================================

class CommentCreate(BaseModel):
    conv_id: str
    message: str
    author: str = "You"

class CommentDelete(BaseModel):
    conv_id: str
    comment_id: str

class ShareCreate(BaseModel):
    conv_id: str

class ExportRequest(BaseModel):
    conv_id: str
    format: str = "markdown"  # "markdown" or "json"

@app.post("/api/comments")
async def add_comment(req: CommentCreate, user=Depends(require_auth)):
    # Ownership check (fixes IDOR S4): only the conversation owner can comment on it.
    if req.conv_id not in user.get("conversations", {}):
        raise HTTPException(status_code=404, detail="Conversation not found")

    comment = {
        "id": str(uuid.uuid4())[:8],
        "message": req.message,
        "author": user.get('name', user.get('username', 'User')),
        "user_id": user['id'],
        "created_at": time.time()
    }
    storage.add_comment(req.conv_id, comment)
    return comment

@app.get("/api/comments/{conv_id}")
async def get_comments(conv_id: str, user=Depends(require_auth)):
    # Ownership check (fixes IDOR S4): don't leak comments on conversations
    # the caller doesn't own.
    if conv_id not in user.get("conversations", {}):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return storage.get_comments(conv_id)

@app.delete("/api/comments/{conv_id}/{comment_id}")
async def delete_comment(conv_id: str, comment_id: str, user=Depends(require_auth)):
    # Ownership check (fixes IDOR S4): caller must own the conversation.
    # We also restrict to comments authored by the caller, so users can't
    # delete each other's comments even on their own thread.
    if conv_id not in user.get("conversations", {}):
        raise HTTPException(status_code=404, detail="Conversation not found")
    existing = storage.get_comments(conv_id)
    target = next((c for c in existing if c.get("id") == comment_id), None)
    if not target or target.get("user_id") != user["id"]:
        raise HTTPException(status_code=404, detail="Comment not found")
    storage.delete_comment(conv_id, comment_id)
    return {"ok": True}

@app.post("/api/share")
async def create_share(req: ShareCreate, user=Depends(require_auth)):
    user_convs = user.get('conversations', {})
    if req.conv_id not in user_convs:
        raise HTTPException(status_code=404, detail="Conversation not found")

    conv = user_convs[req.conv_id]
    share_id = secrets.token_urlsafe(32)  # unguessable; fixes S6 (32-bit IDOR via enumeration)

    data = {
        "id": share_id,
        "conv_id": req.conv_id,
        "user_id": user['id'],
        "title": conv.get("title", "Shared Chat"),
        "messages": conv.get("messages", []),
        "created_at": time.time(),
        "include_files": True,
        "format": "markdown"
    }
    storage.create_shared(share_id, data)

    return {
        "share_id": share_id,
        "url": f"/share/{share_id}",
        "title": conv.get("title", "Shared Chat")
    }

@app.get("/api/share/{share_id}")
async def get_shared(share_id: str):
    shared = storage.get_shared(share_id)
    if not shared:
        raise HTTPException(status_code=404, detail="Shared conversation not found")
    return shared

@app.get("/api/shared")
async def list_shared(user=Depends(require_auth)):
    return storage.list_shared_by_user(user['id'])

@app.delete("/api/share/{share_id}")
async def delete_share(share_id: str, user=Depends(require_auth)):
    # Ownership check (fixes IDOR S5): only the share's creator may delete it.
    # 404 (not 403) to avoid disclosing that the share exists.
    share = storage.get_shared(share_id)
    if not share or share.get("user_id") != user["id"]:
        raise HTTPException(status_code=404, detail="Not found")
    storage.delete_shared(share_id)
    return {"ok": True}

@app.post("/api/export")
async def export_conversation(req: ExportRequest, user=Depends(require_auth)):
    user_convs = user.get('conversations', {})
    if req.conv_id not in user_convs:
        raise HTTPException(status_code=404, detail="Conversation not found")
    
    conv = user_convs[req.conv_id]
    messages = conv.get("messages", [])
    title = conv.get("title", "Chat")
    level = conv.get("level", "A1")
    created = conv.get("created_at", time.time())
    
    if req.format == "json":
        return {
            "format": "json",
            "title": title,
            "level": level,
            "created_at": created,
            "messages": messages,
            "comments": storage.get_comments(req.conv_id)
        }
    
    # Markdown format
    md_lines = [
        f"# {title}",
        "",
        f"**Level:** {level} | **Created:** {datetime.datetime.fromtimestamp(created).strftime('%Y-%m-%d %H:%M')}",
        "",
        "---",
        ""
    ]
    
    for msg in messages:
        role = msg.get("role", "unknown")
        content = msg.get("content", "")
        timestamp = msg.get("timestamp", 0)
        time_str = datetime.datetime.fromtimestamp(timestamp).strftime('%H:%M') if timestamp else ""
        
        if role == "user":
            md_lines.append(f"### 👤 You {f'({time_str})' if time_str else ''}")
        else:
            md_lines.append(f"### 🤖 Allo {f'({time_str})' if time_str else ''}")
        
        md_lines.append(content)
        md_lines.append("")
    
    # Add comments if any
    comments = storage.get_comments(req.conv_id)
    if comments:
        md_lines.append("---")
        md_lines.append("")
        md_lines.append("## Notes & Comments")
        md_lines.append("")
        for c in comments:
            author = c.get("author", "You")
            msg = c.get("message", "")
            created_at = datetime.datetime.fromtimestamp(c.get("created_at", 0)).strftime('%Y-%m-%d %H:%M')
            md_lines.append(f"**{author}** ({created_at}): {msg}")
            md_lines.append("")
    
    return {
        "format": "markdown",
        "content": "\n".join(md_lines),
        "title": title
    }

@app.get("/api/export/{conv_id}")
async def export_conversation_get(conv_id: str, format: str = "markdown", user=Depends(require_auth)):
    """Export a conversation via GET (for download)."""
    req = ExportRequest(conv_id=conv_id, format=format)
    return await export_conversation(req, user)


# --- TTS ---

@app.post("/api/tts")
@limiter.limit("30/minute")
async def text_to_speech(request: Request, req: TTSRequest, user=Depends(require_auth)):
    if not req.text.strip() or len(req.text) > 3000:
        raise HTTPException(400, "Text must be between 1 and 3000 characters")
    if req.lang not in {"fr", "en", "es", "de", "it"}:
        req.lang = "fr"

    chunks = split_text_into_chunks(req.text)
    if not chunks:
        raise HTTPException(400, "No text to speak")

    async with httpx.AsyncClient(timeout=30.0) as client:
        async def fetch_chunk(chunk: str) -> bytes:
            url = (
                "https://translate.google.com/translate_tts"
                f"?ie=UTF-8&client=tw-ob&tl={req.lang}&q={urllib.parse.quote(chunk)}"
            )
            started = time.perf_counter()
            span = None
            try:
                with get_tracer().start_as_current_span(
                    "tts.provider.request",
                    kind=SpanKind.CLIENT,
                    attributes={"allo.provider": "google_translate_tts", "allo.operation": "tts"},
                    record_exception=False,
                    set_status_on_exception=False,
                ) as span:
                    r = await client.get(url, headers={"User-Agent": "Mozilla/5.0"})
                    span.set_attribute("http.response.status_code", r.status_code)
                    if r.status_code != 200:
                        span.set_status(Status(StatusCode.ERROR))
                        raise HTTPException(502, f"TTS provider returned status {r.status_code}")
                    if not r.content or not r.headers.get("content-type", "").lower().startswith("audio/"):
                        span.set_status(Status(StatusCode.ERROR))
                        raise HTTPException(502, "TTS provider did not return valid audio")
                    audio = r.content
            except Exception as exc:
                if span is not None:
                    span.set_attribute("allo.error_type", type(exc).__name__[:80])
                    span.set_status(Status(StatusCode.ERROR))
                duration = max(0.0, time.perf_counter() - started)
                observe_ai_call(
                    provider="google_translate_tts",
                    operation="tts",
                    outcome="failure",
                    duration_seconds=duration,
                )
                log_event(
                    "tts.provider.request.failed",
                    logging.WARNING,
                    provider="google_translate_tts",
                    operation="tts",
                    outcome="failure",
                    error_type=type(exc).__name__,
                    duration_ms=round(duration * 1000, 2),
                )
                raise

            duration = max(0.0, time.perf_counter() - started)
            observe_ai_call(
                provider="google_translate_tts",
                operation="tts",
                outcome="success",
                duration_seconds=duration,
            )
            log_event(
                "tts.provider.request.completed",
                logging.INFO,
                provider="google_translate_tts",
                operation="tts",
                outcome="success",
                duration_ms=round(duration * 1000, 2),
            )
            return audio

        try:
            # Download chunks concurrently; MP3 frames can be concatenated byte-wise.
            audio_parts = await asyncio.gather(*[fetch_chunk(c) for c in chunks])
        except HTTPException:
            raise
        except Exception as exc:
            logger.exception(
                "TTS generation failed",
                extra={"event_name": "tts.generation.failed", "event_fields": {"error_type": type(exc).__name__}},
            )
            raise HTTPException(500, "TTS generation failed") from exc

    if not any(audio_parts):
        raise HTTPException(502, "No audio generated")

    async def audio_stream():
        for part in audio_parts:
            yield part

    return StreamingResponse(audio_stream(), media_type="audio/mpeg")



# --- Clear ---

def resolve_forwarded_allow_ips() -> str:
    """Trusted-proxy peers allowed to set X-Forwarded-For (Phase 4).

    Defaults to loopback only so a backend reachable without going through
    the reverse proxy cannot have its rate-limit buckets poisoned by
    spoofed forwarded headers. Deployments behind a known proxy set
    FORWARDED_ALLOW_IPS to that proxy's address or container network.
    """
    return os.getenv("FORWARDED_ALLOW_IPS", "127.0.0.1,::1").strip() or "127.0.0.1,::1"


@app.delete("/api/history")
async def clear_history(user=Depends(require_auth)):
    user['conversations'] = {}
    storage.save_user(user)
    return {"ok": True}


# Keep this wrapper outside FastAPI's ServerErrorMiddleware so request IDs are
# present even on framework-generated internal-server-error responses.
app = ResponseCorrelationMiddleware(app)


if __name__ == "__main__":
    import uvicorn
    # Task 3.2: SQLite + the in-memory rate limiter (main.storage.session /
    # app.state.limiter) are per-process. Do NOT set workers>1 without
    # first migrating storage to Postgres and switching the limiter to a
    # shared backend (e.g. Redis). See docker-compose.prod.yml for the
    # single-replica constraint.
    #
    # Task 3.7 / Phase 4: behind Caddy we must trust the proxy so slowapi's
    # key_func=get_remote_address sees the real client IP, not Caddy's
    # container IP (otherwise every user shares one rate-limit bucket).
    # Trust is NOT a wildcard: only peers listed in FORWARDED_ALLOW_IPS
    # may set X-Forwarded-For. Loopback is the safe default for direct
    # local development; production deployments set the variable to the
    # reverse-proxy's address or container network (e.g. 172.16.0.0/12).
    uvicorn.run(
        app,
        # Intentional: inside the container the server must bind all
        # interfaces to be reachable through the Docker network; exposure is
        # controlled by the network and the reverse proxy, not this bind.
        host="0.0.0.0",  # nosec B104 — containerized entrypoint, see above
        port=8000,
        proxy_headers=True,
        forwarded_allow_ips=resolve_forwarded_allow_ips(),
    )
