"""
SQLite-backed storage for Allo.

This module replaces the previous JSON-file storage with SQLite while keeping
the same nested data structures (users, shared links, comments) as JSON columns.
The Storage class is now stateless: every read or write hits the database so
multiple worker processes stay consistent and can be scaled horizontally.
"""

import os
import json
import math
import time
import datetime
import bcrypt
from typing import Optional
from sqlalchemy import create_engine, Column, String, Text, JSON, Integer, Float, text, inspect, Index, func
from sqlalchemy.orm import declarative_base, sessionmaker

Base = declarative_base()


def _default_database_url() -> str:
    """Return the default SQLite database URL when DATABASE_URL is not set."""
    data_dir = os.path.join(os.path.dirname(__file__), "data")
    os.makedirs(data_dir, exist_ok=True)
    db_path = os.path.join(data_dir, "allo.db")
    return f"sqlite:///{db_path}"


def get_database_url() -> str:
    """Return the configured database URL, supporting Postgres/SQLite."""
    url = os.getenv("DATABASE_URL", _default_database_url())
    # Render/Heroku style postgres:// URLs need to be converted for SQLAlchemy.
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True)
    username = Column(String, unique=True, nullable=False, index=True)
    email = Column(String(254), nullable=True)
    password_hash = Column(Text, nullable=False)
    data = Column(JSON, nullable=False, default=dict)
    # Normalized profile fields (Phase 1). `data` remains only for legacy/unknown keys.
    name = Column(String(120), nullable=True)
    level = Column(String(8), nullable=True)
    created_at = Column(Float, nullable=True)
    last_active = Column(String(16), nullable=True)
    referral_code = Column(String(32), nullable=True, index=True)
    referred_by = Column(String(32), nullable=True)
    normalized = Column(Integer, nullable=False, default=0)
    # Optimistic-concurrency version, bumped on profile/progress writes (Phase 1).
    version = Column(Integer, nullable=False, default=1)


# NULL permits pre-email accounts; a unique index also protects concurrent signup.
USER_EMAIL_INDEX = Index("ix_users_email", User.email, unique=True)


class SharedLink(Base):
    __tablename__ = "shared_links"
    id = Column(String, primary_key=True)
    data = Column(JSON, nullable=False, default=dict)


class CommentGroup(Base):
    __tablename__ = "comments"
    conv_id = Column(String, primary_key=True)
    data = Column(JSON, nullable=False, default=list)


class SystemSetting(Base):
    """Persistent runtime settings managed by trusted server-side controls."""
    __tablename__ = "system_settings"
    key = Column(String, primary_key=True)
    value = Column(JSON, nullable=False)
    updated_at = Column(Float, nullable=False)


class AdminAudit(Base):
    """Small, non-sensitive audit trail for privileged administrative actions."""
    __tablename__ = "admin_audit"
    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String, nullable=False)
    action = Column(String, nullable=False)
    details = Column(JSON, nullable=False, default=dict)
    created_at = Column(Float, nullable=False)


class AdminSession(Base):
    """Short-lived server-side admin sessions, revocable on logout."""
    __tablename__ = "admin_sessions"
    id = Column(String, primary_key=True)
    username = Column(String, nullable=False)
    expires_at = Column(Float, nullable=False, index=True)


class AdminAccount(Base):
    """Named admin accounts with roles. The env account is seeded as owner."""
    __tablename__ = "admin_accounts"
    username = Column(String, primary_key=True)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False, default="viewer")
    active = Column(Integer, nullable=False, default=1)
    created_at = Column(Float, nullable=False)


class LlmUsage(Base):
    """Atomic per-user, per-UTC-day LLM request counter.

    Kept in its own typed table instead of the user JSON blob so concurrent
    requests cannot lose updates and failed calls still consume budget.
    """
    __tablename__ = "llm_usage"
    user_id = Column(String, primary_key=True)
    day = Column(String, primary_key=True)
    count = Column(Integer, nullable=False, default=0)
    updated_at = Column(Float, nullable=False)


class RewardEvent(Base):
    """Idempotency record for one learning action."""
    __tablename__ = "reward_events"
    event_id = Column(String, primary_key=True)
    user_id = Column(String, nullable=False, index=True)
    event_type = Column(String, nullable=False)
    payload = Column(JSON, nullable=False, default=dict)
    created_at = Column(Float, nullable=False)


class XpLedger(Base):
    """Append-only XP entries; the sum is the authoritative total."""
    __tablename__ = "xp_ledger"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, nullable=False, index=True)
    delta = Column(Integer, nullable=False)
    reason = Column(String, nullable=False)
    event_id = Column(String, nullable=False, index=True)
    day = Column(String, nullable=False, index=True)
    created_at = Column(Float, nullable=False)


class StreakState(Base):
    __tablename__ = "streak_states"
    user_id = Column(String, primary_key=True)
    current = Column(Integer, nullable=False, default=0)
    best = Column(Integer, nullable=False, default=0)
    last_day = Column(String, nullable=True)
    freezes = Column(Integer, nullable=False, default=2)
    frozen_dates = Column(JSON, nullable=False, default=list)


class UserBadge(Base):
    __tablename__ = "user_badges"
    user_id = Column(String, nullable=False, primary_key=True)
    badge_id = Column(String, primary_key=True)
    earned_at = Column(Float, nullable=False)


class PaymentAttempt(Base):
    __tablename__ = "payment_attempts"
    id = Column(String, primary_key=True)
    user_id = Column(String, nullable=False, index=True)
    plan_id = Column(String, nullable=False)
    provider = Column(String, nullable=False)
    amount_npr = Column(Integer, nullable=False)
    status = Column(String, nullable=False, default="initiated")
    provider_ref = Column(String, nullable=True)
    checkout_url = Column(Text, nullable=True)
    created_at = Column(Float, nullable=False)
    updated_at = Column(Float, nullable=False)


class Entitlement(Base):
    __tablename__ = "entitlements"
    user_id = Column(String, primary_key=True)
    plan = Column(String, nullable=False)
    status = Column(String, nullable=False, default="active")
    valid_until = Column(Float, nullable=True)
    provider = Column(String, nullable=True)
    provider_ref = Column(String, nullable=True)
    updated_at = Column(Float, nullable=False)


class PaymentEvent(Base):
    """Idempotency inbox for provider callbacks / webhooks."""
    __tablename__ = "payment_events"
    id = Column(String, primary_key=True)
    provider = Column(String, nullable=False)
    event_type = Column(String, nullable=False)
    payload = Column(JSON, nullable=False, default=dict)
    created_at = Column(Float, nullable=False)


class LearningEvent(Base):
    """Privacy-safe funnel event: name + coarse properties, no text answers."""
    __tablename__ = "learning_events"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, nullable=False, index=True)
    name = Column(String, nullable=False, index=True)
    props = Column(JSON, nullable=False, default=dict)
    created_at = Column(Float, nullable=False)


class ExamTaskAttempt(Base):
    __tablename__ = "exam_task_attempts"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, nullable=False, index=True)
    exam = Column(String, nullable=False)
    skill = Column(String, nullable=False)
    task_id = Column(String, nullable=False)
    response = Column(Text, nullable=False)
    self_rating = Column(Integer, nullable=False, default=0)
    word_count = Column(Integer, nullable=False, default=0)
    created_at = Column(Float, nullable=False)


class SpeakingAttempt(Base):
    """A saved speaking practice turn. No audio is stored by default."""
    __tablename__ = "speaking_attempts"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, nullable=False, index=True)
    scenario = Column(String, nullable=False)
    transcript = Column(Text, nullable=False)
    self_rating = Column(Integer, nullable=False, default=0)
    created_at = Column(Float, nullable=False)


class ChatFact(Base):
    """Small, user-visible memory of learning preferences and goals."""
    __tablename__ = "chat_facts"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, nullable=False, index=True)
    fact = Column(String(300), nullable=False)
    source = Column(String, nullable=False, default="learner")
    created_at = Column(Float, nullable=False)


class ExperimentAssignment(Base):
    __tablename__ = "experiment_assignments"
    user_id = Column(String, nullable=False, primary_key=True)
    experiment = Column(String, nullable=False, primary_key=True)
    variant = Column(String, nullable=False)
    assigned_at = Column(Float, nullable=False)


class Conversation(Base):
    """Normalized conversation metadata; message rows live in chat_messages."""
    __tablename__ = "conversations"
    id = Column(String, primary_key=True)
    user_id = Column(String, nullable=False, index=True)
    title = Column(String(200), nullable=True)
    created_at = Column(Float, nullable=False)
    updated_at = Column(Float, nullable=False)


class ChatMessage(Base):
    """Append-only chat turn row; never rewritten by blob saves."""
    __tablename__ = "chat_messages"
    id = Column(Integer, primary_key=True, autoincrement=True)
    conv_id = Column(String, nullable=False, index=True)
    user_id = Column(String, nullable=False, index=True)
    role = Column(String(16), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(Float, nullable=False)


class UserFlashcard(Base):
    """One SRS flashcard owned by a user, upserted by card id."""
    __tablename__ = "user_flashcards"
    card_id = Column(String, primary_key=True)
    user_id = Column(String, nullable=False, index=True)
    card = Column(JSON, nullable=False, default=dict)
    updated_at = Column(Float, nullable=False)


class ExerciseEvent(Base):
    """One exercise-check history entry (append-only)."""
    __tablename__ = "exercise_events"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, nullable=False, index=True)
    entry = Column(JSON, nullable=False, default=dict)
    created_at = Column(Float, nullable=False)


class UserTestResult(Base):
    """One practice-test result (append-only)."""
    __tablename__ = "test_results"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, nullable=False, index=True)
    result = Column(JSON, nullable=False, default=dict)
    created_at = Column(Float, nullable=False)


class LessonCompletion(Base):
    """Idempotent per-lesson completion record."""
    __tablename__ = "lesson_completions"
    user_id = Column(String, primary_key=True)
    lesson_id = Column(String, primary_key=True)
    completed_at = Column(Float, nullable=False)


class TokenUsage(Base):
    """Token-based metering ledger for one user and UTC day.

    `reserved` holds the in-flight reservation estimate; `settled` holds
    actual provider-reported tokens. Budget check:
    settled + reserved + new_estimate <= daily limit.
    """
    __tablename__ = "token_usage"
    user_id = Column(String, primary_key=True)
    day = Column(String, primary_key=True)
    reserved = Column(Integer, nullable=False, default=0)
    settled = Column(Integer, nullable=False, default=0)
    requests = Column(Integer, nullable=False, default=0)
    updated_at = Column(Float, nullable=False)


class Storage:
    """Stateless SQLite-backed storage with the same interface as the old JSON Storage."""

    def __init__(self, database_url: Optional[str] = None):
        self.database_url = database_url or get_database_url()
        self.engine = create_engine(
            self.database_url,
            connect_args={"check_same_thread": False} if self.database_url.startswith("sqlite") else {},
            json_serializer=lambda obj: json.dumps(obj, ensure_ascii=False),
            json_deserializer=lambda text: json.loads(text) if text else {},
        )
        self._enable_wal()
        Base.metadata.create_all(self.engine)
        self._migrate_user_email()
        from migrations import run_migrations
        run_migrations(self.engine)
        self.Session = sessionmaker(bind=self.engine)

    def _migrate_user_email(self):
        """Add nullable email to existing databases without changing legacy accounts.

        Run startup migrations with a single app instance during deployment.
        create_all() alone does not add columns to an existing table.
        """
        if "email" not in {column["name"] for column in inspect(self.engine).get_columns("users")}:
            with self.engine.begin() as conn:
                conn.execute(text("ALTER TABLE users ADD COLUMN email VARCHAR(254)"))
        USER_EMAIL_INDEX.create(self.engine, checkfirst=True)

    def _enable_wal(self):
        """Enable WAL mode for SQLite only."""
        if not self.database_url.startswith("sqlite"):
            return
        with self.engine.connect() as conn:
            conn.execute(text("PRAGMA journal_mode=WAL"))
            conn.execute(text("PRAGMA synchronous=NORMAL"))

    @staticmethod
    def _user_from_row(row: User) -> dict:
        data = row.data or {}
        return {"id": row.id, "username": row.username, "password_hash": row.password_hash, **data, "email": row.email}

    # ------------------------------------------------------------------
    # Users
    # ------------------------------------------------------------------

    def create_user(self, username: str, password_hash: str, name: Optional[str] = None, email: Optional[str] = None) -> dict:
        import uuid
        import time
        user_id = str(uuid.uuid4())[:8]
        user = {
            "id": user_id,
            "username": username,
            "email": email,
            "password_hash": password_hash,
            "name": name or username,
            "level": "A1",
            "created_at": time.time(),
            "conversations": {},
            "progress": {
                "xp": 0,
                "streak": 0,
                "best_streak": 0,
                "lessons_completed": [],
                "tests_taken": [],
                "level": "A1",
                "last_active": None,
            },
            "flashcards": {},
            "exercise_history": [],
            "test_results": [],
        }
        data = {k: v for k, v in user.items() if k not in ("id", "username", "password_hash", "email")}
        with self.Session() as session:
            with session.begin():
                session.add(User(id=user_id, username=username, email=email, password_hash=password_hash, data=data))
        return user

    def get_user_by_id(self, user_id: str) -> Optional[dict]:
        with self.Session() as session:
            row = session.query(User).filter_by(id=user_id).first()
            return self._user_from_row(row) if row else None

    def find_user_by_referral_code(self, code: str) -> Optional[dict]:
        """Find the account that owns a referral code (small-scale scan)."""
        with self.Session() as session:
            for row in session.query(User).all():
                if (row.data or {}).get("referral_code") == code:
                    return self._user_from_row(row)
        return None

    def count_referrals(self, code: str) -> int:
        with self.Session() as session:
            return sum(
                1 for row in session.query(User).all()
                if (row.data or {}).get("referred_by") == code
            )

    def get_user_by_username(self, username: str) -> Optional[dict]:
        with self.Session() as session:
            row = session.query(User).filter_by(username=username).first()
            return self._user_from_row(row) if row else None

    def username_exists(self, username: str) -> bool:
        with self.Session() as session:
            return session.query(User.id).filter_by(username=username).first() is not None

    def get_user_by_email(self, email: str) -> Optional[dict]:
        normalized = str(email or "").strip().casefold()
        if not normalized:
            return None
        with self.Session() as session:
            row = session.query(User).filter(func.lower(User.email) == normalized).first()
            return self._user_from_row(row) if row else None

    def get_user_by_login(self, identifier: str) -> Optional[dict]:
        """Accept a username or an email address at sign-in."""
        value = str(identifier or "").strip()
        return self.get_user_by_username(value) or self.get_user_by_email(value)

    def email_exists(self, email: str) -> bool:
        with self.Session() as session:
            return session.query(User.id).filter_by(email=email).first() is not None

    def count_users(self) -> int:
        with self.Session() as session:
            return session.query(func.count(User.id)).scalar() or 0

    def list_admin_users(self, limit: int = 25, offset: int = 0) -> dict:
        """Return a paginated, privacy-limited directory for authenticated admins."""
        with self.Session() as session:
            total = session.query(func.count(User.id)).scalar() or 0
            rows = (
                session.query(
                    User.username,
                    User.email,
                    User.data["name"].as_string(),
                    User.data["level"].as_string(),
                    User.data["progress"]["level"].as_string(),
                    User.data["created_at"].as_string(),
                    User.data["progress"]["last_active"].as_string(),
                )
                .order_by(User.username.asc())
                .offset(offset)
                .limit(limit)
                .all()
            )

        users = []
        for username, email, name, level, progress_level, raw_registered_at, last_active in rows:
            if not isinstance(name, str) or not name.strip():
                name = username
            if not isinstance(level, str) or not level.strip():
                level = progress_level
            if not isinstance(level, str) or not level.strip():
                level = "A1"
            try:
                registered_at = None if isinstance(raw_registered_at, bool) else float(raw_registered_at)
                if registered_at is not None and (not math.isfinite(registered_at) or registered_at <= 0):
                    registered_at = None
            except (TypeError, ValueError):
                registered_at = None
            if not isinstance(last_active, str) or not last_active.strip():
                last_active = None

            users.append({
                "name": name,
                "username": username,
                "email": email if isinstance(email, str) and email.strip() else None,
                "level": level,
                "registered_at": registered_at,
                "last_active": last_active,
            })

        return {"total": total, "users": users, "limit": limit, "offset": offset}

    def verify_user(self, username: str, password: str) -> Optional[str]:
        user = self.get_user_by_login(username)
        if not user:
            return None
        stored = user.get("password_hash", "").encode("utf-8")
        if bcrypt.checkpw(password.encode("utf-8"), stored):
            return user["id"]
        return None

    def delete_user(self, user_id: str) -> None:
        """Delete an account and propagate the deletion to every table that
        holds the user's data (Phase 4 / ALL-10).

        One transaction: the user row, all normalized per-user tables,
        shared links owned via the JSON blob, and authored comments are
        removed. Conversation rows and chat messages are normalized tables
        keyed by user_id. Payment attempts and entitlements are removed too:
        this product keeps no invoicing obligation that outlives the account
        (provider-side records remain the financial source of truth).
        """
        with self.Session() as session:
            with session.begin():
                session.query(User).filter_by(id=user_id).delete()
                session.query(LlmUsage).filter_by(user_id=user_id).delete()
                session.query(TokenUsage).filter_by(user_id=user_id).delete()
                session.query(RewardEvent).filter_by(user_id=user_id).delete()
                session.query(XpLedger).filter_by(user_id=user_id).delete()
                session.query(StreakState).filter_by(user_id=user_id).delete()
                session.query(UserBadge).filter_by(user_id=user_id).delete()
                session.query(UserFlashcard).filter_by(user_id=user_id).delete()
                session.query(ExerciseEvent).filter_by(user_id=user_id).delete()
                session.query(UserTestResult).filter_by(user_id=user_id).delete()
                session.query(LessonCompletion).filter_by(user_id=user_id).delete()
                session.query(PaymentAttempt).filter_by(user_id=user_id).delete()
                session.query(Entitlement).filter_by(user_id=user_id).delete()
                session.query(LearningEvent).filter_by(user_id=user_id).delete()
                session.query(ExamTaskAttempt).filter_by(user_id=user_id).delete()
                session.query(SpeakingAttempt).filter_by(user_id=user_id).delete()
                session.query(ChatFact).filter_by(user_id=user_id).delete()
                session.query(ExperimentAssignment).filter_by(user_id=user_id).delete()
                session.query(Conversation).filter_by(user_id=user_id).delete()
                session.query(ChatMessage).filter_by(user_id=user_id).delete()

                # Shared links carry their owner inside the JSON blob.
                for row in session.query(SharedLink).all():
                    if row.data and row.data.get("user_id") == user_id:
                        session.delete(row)

                # Comments embed the author inside each group's JSON list.
                for row in session.query(CommentGroup).all():
                    comments = list(row.data or [])
                    kept = [c for c in comments if c.get("user_id") != user_id]
                    if len(kept) != len(comments):
                        if kept:
                            row.data = kept
                        else:
                            session.delete(row)

    def save_user(self, user: dict) -> None:
        user_id = user["id"]
        username = user["username"]
        password_hash = user["password_hash"]
        data = {k: v for k, v in user.items() if k not in ("id", "username", "password_hash", "email")}
        with self.Session() as session:
            with session.begin():
                row = session.query(User).filter_by(id=user_id).first()
                if row:
                    row.username = username
                    row.password_hash = password_hash
                    row.data = data
                else:
                    session.add(User(id=user_id, username=username, email=user.get("email"), password_hash=password_hash, data=data))

    # ------------------------------------------------------------------
    # LLM budget (atomic, UTC-day keyed)
    # ------------------------------------------------------------------

    def consume_llm_budget(self, user_id: str, day: str, limit: int) -> int:
        """Atomically reserve one LLM request for (user, UTC day).

        Returns the new count, or -1 when the daily limit is already reached.
        The whole check-and-increment runs inside one transaction so parallel
        requests cannot both read the same count and overrun the budget.
        """
        with self.Session() as session:
            with session.begin():
                row = session.query(LlmUsage).filter_by(user_id=user_id, day=day).first()
                if row is None:
                    session.add(LlmUsage(user_id=user_id, day=day, count=1, updated_at=time.time()))
                    return 1
                if row.count >= limit:
                    return -1
                row.count += 1
                row.updated_at = time.time()
                return row.count

    # ------------------------------------------------------------------
    # Rewards: idempotent events, append-only XP ledger, streaks, badges
    # ------------------------------------------------------------------

    def award_event(self, user_id, event_type, points, event_id, day, daily_cap, metadata=None):
        """Atomically record a learning event and grant capped XP.

        Returns None when the event was already recorded (idempotent replay),
        otherwise a summary used to keep the legacy progress blob in sync.
        """
        now = time.time()
        with self.Session() as session:
            with session.begin():
                if session.query(RewardEvent).filter_by(event_id=event_id).first():
                    return None
                session.add(RewardEvent(
                    event_id=event_id, user_id=user_id, event_type=event_type,
                    payload=metadata or {}, created_at=now,
                ))

                used = session.query(func.coalesce(func.sum(XpLedger.delta), 0)).filter(
                    XpLedger.user_id == user_id, XpLedger.day == day
                ).scalar() or 0
                granted = max(0, min(int(points), int(daily_cap) - int(used)))
                session.add(XpLedger(
                    user_id=user_id, delta=granted, reason=event_type,
                    event_id=event_id, day=day, created_at=now,
                ))

                streak = session.query(StreakState).filter_by(user_id=user_id).first()
                if streak is None:
                    streak = StreakState(user_id=user_id, current=1, best=1, last_day=day,
                                         freezes=2, frozen_dates=[])
                    session.add(streak)
                elif streak.last_day != day:
                    yesterday = (datetime.date.fromisoformat(day) - datetime.timedelta(days=1)).isoformat()
                    if streak.last_day == yesterday:
                        streak.current += 1
                    elif streak.freezes > 0:
                        streak.freezes -= 1
                        dates = list(streak.frozen_dates or [])
                        dates.append(streak.last_day or day)
                        streak.frozen_dates = dates
                    else:
                        streak.current = 1
                    streak.best = max(streak.best, streak.current)
                    streak.last_day = day

                total = session.query(func.coalesce(func.sum(XpLedger.delta), 0)).filter(
                    XpLedger.user_id == user_id
                ).scalar() or 0
                today_xp = int(used) + granted
                return {
                    "granted": granted,
                    "total_xp": int(total),
                    "today_xp": today_xp,
                    "daily_cap": int(daily_cap),
                    "streak": streak.current,
                    "best_streak": streak.best,
                    "freezes": streak.freezes,
                }

    def award_badge(self, user_id, badge_id):
        with self.Session() as session:
            with session.begin():
                exists = session.query(UserBadge).filter_by(user_id=user_id, badge_id=badge_id).first()
                if exists:
                    return False
                session.add(UserBadge(user_id=user_id, badge_id=badge_id, earned_at=time.time()))
                return True

    def reward_summary(self, user_id, day, limit=20):
        with self.Session() as session:
            streak = session.query(StreakState).filter_by(user_id=user_id).first()
            total = session.query(func.coalesce(func.sum(XpLedger.delta), 0)).filter(
                XpLedger.user_id == user_id
            ).scalar() or 0
            today = session.query(func.coalesce(func.sum(XpLedger.delta), 0)).filter(
                XpLedger.user_id == user_id, XpLedger.day == day
            ).scalar() or 0
            badges = [row.badge_id for row in session.query(UserBadge.badge_id).filter_by(user_id=user_id)]
            events = (
                session.query(XpLedger)
                .filter_by(user_id=user_id)
                .order_by(XpLedger.created_at.desc())
                .limit(limit)
                .all()
            )
        return {
            "total_xp": int(total),
            "today_xp": int(today),
            "streak": streak.current if streak else 0,
            "best_streak": streak.best if streak else 0,
            "freezes": streak.freezes if streak else 2,
            "badges": sorted(badges),
            "ledger": [
                {"reason": e.reason, "delta": e.delta, "day": e.day, "created_at": e.created_at}
                for e in events
            ],
        }

    # ------------------------------------------------------------------
    # Payments and entitlements
    # ------------------------------------------------------------------

    def create_payment_attempt(self, attempt_id, user_id, plan_id, provider, amount_npr, checkout_url=None):
        now = time.time()
        with self.Session() as session:
            with session.begin():
                session.add(PaymentAttempt(
                    id=attempt_id, user_id=user_id, plan_id=plan_id, provider=provider,
                    amount_npr=amount_npr, status="initiated", checkout_url=checkout_url,
                    created_at=now, updated_at=now,
                ))

    def get_payment_attempt(self, attempt_id):
        with self.Session() as session:
            row = session.query(PaymentAttempt).filter_by(id=attempt_id).first()
            return {
                "id": row.id, "user_id": row.user_id, "plan_id": row.plan_id,
                "provider": row.provider, "amount_npr": row.amount_npr,
                "status": row.status, "provider_ref": row.provider_ref,
                "checkout_url": row.checkout_url, "created_at": row.created_at,
            } if row else None

    def set_attempt_provider_ref(self, attempt_id, provider_ref):
        with self.Session() as session:
            with session.begin():
                row = session.query(PaymentAttempt).filter_by(id=attempt_id).first()
                if row:
                    row.provider_ref = provider_ref
                    row.status = "pending"
                    row.updated_at = time.time()

    def mark_attempt_paid(self, attempt_id):
        """Atomic transition pending -> paid. Returns False if already settled."""
        with self.Session() as session:
            with session.begin():
                row = session.query(PaymentAttempt).filter_by(id=attempt_id).first()
                if not row or row.status != "pending":
                    return False
                row.status = "paid"
                row.updated_at = time.time()
                return True

    def mark_attempt_failed(self, attempt_id):
        """Atomic transition pending -> failed. Returns False if already settled."""
        with self.Session() as session:
            with session.begin():
                row = session.query(PaymentAttempt).filter_by(id=attempt_id).first()
                if not row or row.status != "pending":
                    return False
                row.status = "failed"
                row.updated_at = time.time()
                return True

    def list_payment_attempts(self, status=None, older_than=None):
        """Attempts in a given status, optionally only those created before older_than."""
        with self.Session() as session:
            query = session.query(PaymentAttempt)
            if status is not None:
                query = query.filter_by(status=status)
            if older_than is not None:
                query = query.filter(PaymentAttempt.created_at < older_than)
            return [
                {
                    "id": row.id, "user_id": row.user_id, "plan_id": row.plan_id,
                    "provider": row.provider, "amount_npr": row.amount_npr,
                    "status": row.status, "provider_ref": row.provider_ref,
                    "checkout_url": row.checkout_url, "created_at": row.created_at,
                }
                for row in query.order_by(PaymentAttempt.created_at.asc()).all()
            ]

    def claim_payment_event(self, event_id, provider, event_type, payload):
        with self.Session() as session:
            with session.begin():
                if session.query(PaymentEvent).filter_by(id=event_id).first():
                    return False
                session.add(PaymentEvent(
                    id=event_id, provider=provider, event_type=event_type,
                    payload=payload, created_at=time.time(),
                ))
                return True

    def set_entitlement(self, user_id, plan, status, valid_until, provider, provider_ref):
        with self.Session() as session:
            with session.begin():
                row = session.query(Entitlement).filter_by(user_id=user_id).first()
                if row is None:
                    session.add(Entitlement(
                        user_id=user_id, plan=plan, status=status, valid_until=valid_until,
                        provider=provider, provider_ref=provider_ref, updated_at=time.time(),
                    ))
                else:
                    row.plan, row.status, row.valid_until = plan, status, valid_until
                    row.provider, row.provider_ref, row.updated_at = provider, provider_ref, time.time()

    def settle_payment(self, *, event_id, provider, event_type, payload, attempt_id,
                       user_id, plan_id, duration_days):
        """Settle a payment atomically: claim the idempotency event, transition the
        attempt pending -> paid and grant/extend the entitlement in ONE transaction.

        Returns {"valid_until": ts} on success, or None when the event was already
        claimed or the attempt is not pending. A crash mid-grant rolls everything
        back, so the grant can simply be retried.
        """
        now = time.time()
        with self.Session() as session:
            with session.begin():
                # Read checks first — a plain return inside session.begin() would
                # commit, so every refusal must be decided before any write.
                if session.query(PaymentEvent).filter_by(id=event_id).first():
                    return None
                attempt = session.query(PaymentAttempt).filter_by(id=attempt_id).first()
                if not attempt or attempt.status != "pending":
                    return None
                session.add(PaymentEvent(
                    id=event_id, provider=provider, event_type=event_type,
                    payload=payload, created_at=now,
                ))
                attempt.status = "paid"
                attempt.updated_at = now
                # Renewals extend from the later of now / current expiry, so a user
                # renewing early does not forfeit the days already paid for.
                entitlement = session.query(Entitlement).filter_by(user_id=user_id).first()
                base = now
                if entitlement and entitlement.valid_until and entitlement.valid_until > now:
                    base = entitlement.valid_until
                valid_until = base + duration_days * 86400
                if entitlement is None:
                    session.add(Entitlement(
                        user_id=user_id, plan=plan_id, status="active", valid_until=valid_until,
                        provider=provider, provider_ref=event_id, updated_at=now,
                    ))
                else:
                    entitlement.plan, entitlement.status, entitlement.valid_until = plan_id, "active", valid_until
                    entitlement.provider, entitlement.provider_ref, entitlement.updated_at = provider, event_id, now
                return {"valid_until": valid_until}

    def get_entitlement(self, user_id):
        with self.Session() as session:
            row = session.query(Entitlement).filter_by(user_id=user_id).first()
            if not row:
                return {"plan": "free", "status": "active", "valid_until": None}
            return {
                "plan": row.plan, "status": row.status, "valid_until": row.valid_until,
                "provider": row.provider, "updated_at": row.updated_at,
            }

    def set_entitlement_status(self, user_id, status):
        """Manual lifecycle change (cancel/refund). Returns False if no entitlement row."""
        with self.Session() as session:
            with session.begin():
                row = session.query(Entitlement).filter_by(user_id=user_id).first()
                if not row:
                    return False
                row.status = status
                row.updated_at = time.time()
                return True

    # ------------------------------------------------------------------
    # Privacy-safe learning events and A/B assignment
    # ------------------------------------------------------------------

    def add_exam_task_attempt(self, user_id: str, exam: str, skill: str, task_id: str,
                              response: str, self_rating: int, word_count: int) -> dict:
        with self.Session() as session:
            with session.begin():
                row = ExamTaskAttempt(
                    user_id=user_id, exam=exam, skill=skill, task_id=task_id,
                    response=" ".join(str(response).split())[:6000],
                    self_rating=max(0, min(5, int(self_rating or 0))),
                    word_count=max(0, int(word_count or 0)), created_at=time.time(),
                )
                session.add(row)
                session.flush()
                return {"id": row.id, "created_at": row.created_at}

    def list_exam_task_attempts(self, user_id: str, limit: int = 10) -> list[dict]:
        with self.Session() as session:
            rows = (
                session.query(ExamTaskAttempt)
                .filter_by(user_id=user_id)
                .order_by(ExamTaskAttempt.id.desc())
                .limit(max(1, min(limit, 50)))
                .all()
            )
            return [
                {"exam": r.exam, "skill": r.skill, "taskId": r.task_id,
                 "wordCount": r.word_count, "selfRating": r.self_rating, "createdAt": r.created_at}
                for r in rows
            ]

    def add_speaking_attempt(self, user_id: str, scenario: str, transcript: str, self_rating: int) -> dict:
        with self.Session() as session:
            with session.begin():
                row = SpeakingAttempt(
                    user_id=user_id, scenario=" ".join(str(scenario).split())[:200],
                    transcript=" ".join(str(transcript).split())[:2000],
                    self_rating=max(0, min(5, int(self_rating or 0))), created_at=time.time(),
                )
                session.add(row)
                session.flush()
                return {"id": row.id, "created_at": row.created_at}

    def list_speaking_attempts(self, user_id: str, limit: int = 10) -> list[dict]:
        with self.Session() as session:
            rows = (
                session.query(SpeakingAttempt)
                .filter_by(user_id=user_id)
                .order_by(SpeakingAttempt.id.desc())
                .limit(max(1, min(limit, 50)))
                .all()
            )
            return [
                {"scenario": r.scenario, "transcript": r.transcript,
                 "self_rating": r.self_rating, "created_at": r.created_at}
                for r in rows
            ]

    def add_chat_fact(self, user_id: str, fact: str, source: str = "learner") -> dict:
        clean = " ".join(str(fact).split())[:300]
        if not clean:
            raise ValueError("Fact cannot be empty")
        with self.Session() as session:
            with session.begin():
                existing = session.query(ChatFact).filter_by(user_id=user_id, fact=clean).first()
                if existing:
                    return {"id": existing.id, "fact": clean, "source": existing.source}
                row = ChatFact(user_id=user_id, fact=clean, source=source[:40], created_at=time.time())
                session.add(row)
                session.flush()
                return {"id": row.id, "fact": clean, "source": row.source}

    def list_chat_facts(self, user_id: str, limit: int = 12) -> list[str]:
        with self.Session() as session:
            rows = (
                session.query(ChatFact.fact)
                .filter_by(user_id=user_id)
                .order_by(ChatFact.id.desc())
                .limit(max(1, min(limit, 30)))
                .all()
            )
            return [row[0] for row in rows]

    def record_event(self, user_id: str, name: str, props: Optional[dict] = None):
        allowed = {"lesson_start", "lesson_complete", "exam_mission_start", "exam_mission_submit",
                   "exam_task_attempt", "placement_submit", "coach_request", "share_progress",
                   "speaking_practice"}
        if name not in allowed:
            raise ValueError(f"Unsupported event: {name}")
        safe = {k: v for k, v in (props or {}).items() if k in {"level", "exam", "skill", "variant", "source"}}
        with self.Session() as session:
            with session.begin():
                session.add(LearningEvent(user_id=user_id, name=name, props=safe, created_at=time.time()))

    def funnel_counts(self) -> dict[str, int]:
        with self.Session() as session:
            rows = session.query(LearningEvent.name, func.count(LearningEvent.id)).group_by(LearningEvent.name).all()
            return {name: count for name, count in rows}

    def assign_experiment(self, user_id: str, experiment: str, variants=("control", "variant")) -> str:
        import hashlib
        with self.Session() as session:
            with session.begin():
                row = session.query(ExperimentAssignment).filter_by(user_id=user_id, experiment=experiment).first()
                if row:
                    return row.variant
                digest = hashlib.sha256(f"{user_id}:{experiment}".encode()).hexdigest()
                variant = variants[int(digest[:8], 16) % len(variants)]
                session.add(ExperimentAssignment(
                    user_id=user_id, experiment=experiment, variant=variant, assigned_at=time.time(),
                ))
                return variant

    # ------------------------------------------------------------------
    # Runtime settings and administrator audit trail
    # ------------------------------------------------------------------

    def get_setting(self, key: str, default=None):
        with self.Session() as session:
            row = session.query(SystemSetting).filter_by(key=key).first()
            return row.value if row else default

    def set_setting(self, key: str, value):
        self.set_settings({key: value})
        return value

    def set_settings(self, settings: dict):
        import time
        updated_at = time.time()
        with self.Session() as session:
            with session.begin():
                for key, value in settings.items():
                    row = session.query(SystemSetting).filter_by(key=key).first()
                    if row:
                        row.value = value
                        row.updated_at = updated_at
                    else:
                        session.add(SystemSetting(key=key, value=value, updated_at=updated_at))

    def delete_setting(self, key: str) -> None:
        with self.Session() as session:
            with session.begin():
                session.query(SystemSetting).filter_by(key=key).delete(synchronize_session=False)

    def seed_admin_account(self, username: str, password_hash: str, role: str = "owner") -> None:
        with self.Session() as session:
            with session.begin():
                if session.query(AdminAccount).filter_by(username=username).first():
                    return
                session.add(AdminAccount(
                    username=username, password_hash=password_hash, role=role,
                    active=1, created_at=time.time(),
                ))

    def get_admin_account(self, username: str) -> Optional[dict]:
        with self.Session() as session:
            row = session.query(AdminAccount).filter_by(username=username).first()
            if not row:
                return None
            return {
                "username": row.username, "password_hash": row.password_hash,
                "role": row.role, "active": bool(row.active), "created_at": row.created_at,
            }

    def list_admin_accounts(self) -> list[dict]:
        with self.Session() as session:
            return [
                {"username": r.username, "role": r.role, "active": bool(r.active), "created_at": r.created_at}
                for r in session.query(AdminAccount).order_by(AdminAccount.username).all()
            ]

    def create_admin_account(self, username: str, password_hash: str, role: str) -> dict:
        with self.Session() as session:
            with session.begin():
                if session.query(AdminAccount).filter_by(username=username).first():
                    raise ValueError("Account already exists")
                if role not in {"owner", "editor", "viewer"}:
                    raise ValueError("Invalid role")
                session.add(AdminAccount(
                    username=username, password_hash=password_hash, role=role,
                    active=1, created_at=time.time(),
                ))
        return {"username": username, "role": role, "active": True}

    def set_admin_account(self, username: str, *, role=None, active=None) -> bool:
        with self.Session() as session:
            with session.begin():
                row = session.query(AdminAccount).filter_by(username=username).first()
                if not row:
                    return False
                if role is not None:
                    if role not in {"owner", "editor", "viewer"}:
                        raise ValueError("Invalid role")
                    row.role = role
                if active is not None:
                    row.active = 1 if active else 0
                return True

    def delete_admin_account(self, username: str) -> bool:
        with self.Session() as session:
            with session.begin():
                deleted = session.query(AdminAccount).filter_by(username=username).delete(synchronize_session=False)
                return bool(deleted)

    def create_admin_session(self, session_id: str, username: str, expires_at: float) -> None:
        import time
        with self.Session() as session:
            with session.begin():
                session.query(AdminSession).filter(AdminSession.expires_at <= time.time()).delete(synchronize_session=False)
                session.add(AdminSession(id=session_id, username=username, expires_at=expires_at))

    def admin_session_is_active(self, session_id: str, username: str) -> bool:
        import time
        with self.Session() as session:
            return session.query(AdminSession.id).filter(
                AdminSession.id == session_id,
                AdminSession.username == username,
                AdminSession.expires_at > time.time(),
            ).first() is not None

    def revoke_admin_session(self, session_id: str) -> bool:
        with self.Session() as session:
            with session.begin():
                deleted = session.query(AdminSession).filter_by(id=session_id).delete(synchronize_session=False)
                return bool(deleted)

    def list_admin_sessions(self) -> list[dict]:
        with self.Session() as session:
            rows = session.query(AdminSession).order_by(AdminSession.expires_at.desc()).all()
            return [
                {"id": row.id, "username": row.username, "expires_at": row.expires_at}
                for row in rows
            ]

    def revoke_all_admin_sessions(self, username: str) -> None:
        """Revoke all active admin sessions after an authentication-factor change."""
        with self.Session() as session:
            with session.begin():
                session.query(AdminSession).filter_by(username=username).delete(synchronize_session=False)

    def add_admin_audit(self, username: str, action: str, details: Optional[dict] = None):
        import time
        with self.Session() as session:
            with session.begin():
                session.add(AdminAudit(
                    username=username,
                    action=action,
                    details=details or {},
                    created_at=time.time(),
                ))
                stale_ids = [
                    row[0]
                    for row in session.query(AdminAudit.id)
                    .order_by(AdminAudit.id.desc())
                    .offset(1000)
                    .all()
                ]
                if stale_ids:
                    session.query(AdminAudit).filter(AdminAudit.id.in_(stale_ids)).delete(synchronize_session=False)
        # Keep logs useful without duplicating admin usernames or sensitive audit details.
        from observability import log_event
        log_event("admin.audit.recorded", action=action, actor_type="admin")

    @staticmethod
    def _audit_summary(action: str, details: dict) -> str:
        """Human-readable one-line diff for the admin change log."""
        details = details or {}
        if action == "course_publication_updated":
            previous = ", ".join(details.get("previous_enabled_levels", [])) or "none"
            current = ", ".join(details.get("enabled_levels", [])) or "none"
            modules = ", ".join(f"{level}={count}" for level, count in details.get("enabled_modules", {}).items())
            return f"Enabled levels: {current} (was {previous}); modules: {modules or 'unchanged'}"
        if action == "ai_config_updated":
            return (
                f"AI: {details.get('previous_provider', '?')} / {details.get('previous_model', '?')} → "
                f"{details.get('provider', '?')} / {details.get('model', '?')}"
            )
        if action == "admin_account_created":
            return f"Created {details.get('username', 'account')} with role {details.get('role', '?')}"
        if action == "admin_account_updated":
            return f"Updated account {details.get('username', '?')}"
        if action == "admin_account_deleted":
            return f"Deleted account {details.get('username', '?')}"
        if action == "course_review_attested":
            return f"Recorded review for {details.get('level', '?')}"
        if action.startswith("admin_mfa"):
            return action.replace("admin_mfa_", "MFA ").replace("_", " ")
        if not details:
            return "No additional details"
        return "; ".join(f"{key.replace('_', ' ')}: {value}" for key, value in details.items())

    def list_admin_audit(self, limit: int = 100, offset: int = 0, action: Optional[str] = None) -> list[dict]:
        bounded_limit = max(1, min(int(limit), 200))
        bounded_offset = max(0, int(offset))
        with self.Session() as session:
            query = session.query(AdminAudit)
            if action:
                query = query.filter(AdminAudit.action == action[:80])
            rows = (
                query.order_by(AdminAudit.id.desc())
                .offset(bounded_offset)
                .limit(bounded_limit)
                .all()
            )
            return [
                {
                    "id": row.id,
                    "username": row.username,
                    "action": row.action,
                    "details": row.details or {},
                    "summary": self._audit_summary(row.action, row.details or {}),
                    "created_at": row.created_at,
                }
                for row in rows
            ]

    # ------------------------------------------------------------------
    # Shared links
    # ------------------------------------------------------------------

    def create_shared(self, share_id: str, data: dict) -> dict:
        with self.Session() as session:
            with session.begin():
                session.add(SharedLink(id=share_id, data=data))
        return data

    def get_shared(self, share_id: str) -> Optional[dict]:
        with self.Session() as session:
            row = session.query(SharedLink).filter_by(id=share_id).first()
            if row and row.data:
                return {**row.data, "id": row.id}
            return None

    def list_shared_by_user(self, user_id: str) -> list:
        with self.Session() as session:
            rows = session.query(SharedLink).all()
            return [
                {**row.data, "id": row.id}
                for row in rows
                if row.data and row.data.get("user_id") == user_id
            ]

    def delete_shared(self, share_id: str) -> bool:
        with self.Session() as session:
            with session.begin():
                row = session.query(SharedLink).filter_by(id=share_id).first()
                if row:
                    session.delete(row)
                    return True
                return False

    # ------------------------------------------------------------------
    # Comments
    # ------------------------------------------------------------------

    def get_comments(self, conv_id: str) -> list:
        with self.Session() as session:
            row = session.query(CommentGroup).filter_by(conv_id=conv_id).first()
            return list(row.data) if row and row.data else []

    def _upsert_comment_group(self, session, conv_id: str, comments: list) -> None:
        row = session.query(CommentGroup).filter_by(conv_id=conv_id).first()
        if row:
            row.data = comments
        else:
            session.add(CommentGroup(conv_id=conv_id, data=comments))

    def add_comment(self, conv_id: str, comment: dict) -> dict:
        with self.Session() as session:
            with session.begin():
                row = session.query(CommentGroup).filter_by(conv_id=conv_id).first()
                comments = list(row.data) if row and row.data else []
                comments.append(comment)
                self._upsert_comment_group(session, conv_id, comments)
        return comment

    def delete_comment(self, conv_id: str, comment_id: str) -> bool:
        with self.Session() as session:
            with session.begin():
                row = session.query(CommentGroup).filter_by(conv_id=conv_id).first()
                if not row or not row.data:
                    return False
                comments = [c for c in row.data if c.get("id") != comment_id]
                if len(comments) == len(row.data):
                    return False
                self._upsert_comment_group(session, conv_id, comments)
                return True

    def set_comments(self, conv_id: str, comments: list):
        """Replace all comments for a conversation (used by migration)."""
        with self.Session() as session:
            with session.begin():
                self._upsert_comment_group(session, conv_id, list(comments))

    def purge_old_payment_events(self, older_than: float) -> int:
        """Delete idempotency-inbox rows older than the cutoff timestamp.

        Phase 4 follow-up 7: the webhook inbox exists only for callback
        idempotency and holds no personal data (payloads carry just the
        attempt id and amount), so it can be aged out on a rolling window
        without affecting any user-facing record.
        """
        with self.Session() as session:
            with session.begin():
                deleted = (
                    session.query(PaymentEvent)
                    .filter(PaymentEvent.created_at < older_than)
                    .delete(synchronize_session=False)
                )
                return int(deleted)

    def export_user_data(self, user_id: str) -> Optional[dict]:
        """Assemble every user-keyed record into one portable document.

        Phase 4 follow-up 3: /api/account/export serves this payload so a
        learner can download everything stored with their account in a
        single JSON file (portability right). Returns None for unknown users.
        """
        with self.Session() as session:
            user = session.query(User).filter_by(id=user_id).first()
            if user is None:
                return None
            data = user.data or {}

            conversations = []
            for conv in (
                session.query(Conversation)
                .filter_by(user_id=user_id)
                .order_by(Conversation.created_at.asc())
                .all()
            ):
                messages = (
                    session.query(ChatMessage)
                    .filter_by(conv_id=conv.id)
                    .order_by(ChatMessage.id.asc())
                    .all()
                )
                conversations.append({
                    "id": conv.id,
                    "title": conv.title,
                    "created_at": conv.created_at,
                    "updated_at": conv.updated_at,
                    "messages": [
                        {"role": m.role, "content": m.content, "created_at": m.created_at}
                        for m in messages
                    ],
                })

            # Authored comments live inside per-conversation JSON groups.
            comments = [
                comment
                for row in session.query(CommentGroup).all()
                for comment in (row.data or [])
                if isinstance(comment, dict) and comment.get("user_id") == user_id
            ]

            return {
                "exported_at": time.time(),
                "format_version": 1,
                "account": {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "name": data.get("name"),
                    "level": data.get("level"),
                    "created_at": data.get("created_at"),
                    "referral_code": data.get("referral_code"),
                    "referred_by": data.get("referred_by"),
                    "progress": data.get("progress"),
                },
                "conversations": conversations,
                "comments": comments,
                "flashcards": [
                    {"card": row.card or {}, "updated_at": row.updated_at}
                    for row in session.query(UserFlashcard).filter_by(user_id=user_id).all()
                ],
                "exercise_history": [
                    row.entry for row in session.query(ExerciseEvent)
                    .filter_by(user_id=user_id).order_by(ExerciseEvent.id.asc()).all()
                ],
                "test_results": [
                    row.result for row in session.query(UserTestResult)
                    .filter_by(user_id=user_id).order_by(UserTestResult.id.asc()).all()
                ],
                "lesson_completions": [
                    {"lesson_id": row.lesson_id, "completed_at": row.completed_at}
                    for row in session.query(LessonCompletion).filter_by(user_id=user_id).all()
                ],
                "exam_task_attempts": [
                    {"exam": r.exam, "skill": r.skill, "task_id": r.task_id,
                     "response": r.response, "self_rating": r.self_rating,
                     "word_count": r.word_count, "created_at": r.created_at}
                    for r in session.query(ExamTaskAttempt).filter_by(user_id=user_id).all()
                ],
                "speaking_attempts": [
                    {"scenario": r.scenario, "transcript": r.transcript,
                     "self_rating": r.self_rating, "created_at": r.created_at}
                    for r in session.query(SpeakingAttempt).filter_by(user_id=user_id).all()
                ],
                "chat_facts": [
                    {"fact": r.fact, "source": r.source, "created_at": r.created_at}
                    for r in session.query(ChatFact).filter_by(user_id=user_id).all()
                ],
                "learning_events": [
                    {"name": r.name, "props": r.props or {}, "created_at": r.created_at}
                    for r in session.query(LearningEvent).filter_by(user_id=user_id).all()
                ],
                "xp_ledger": [
                    {"delta": r.delta, "reason": r.reason, "day": r.day, "created_at": r.created_at}
                    for r in session.query(XpLedger).filter_by(user_id=user_id).all()
                ],
                "badges": [
                    {"badge_id": r.badge_id, "earned_at": r.earned_at}
                    for r in session.query(UserBadge).filter_by(user_id=user_id).all()
                ],
                "streak": (
                    {"current": s.current, "best": s.best, "last_day": s.last_day,
                     "freezes": s.freezes, "frozen_dates": s.frozen_dates or []}
                    if (s := session.query(StreakState).filter_by(user_id=user_id).first())
                    else None
                ),
                "payments": {
                    "attempts": [
                        {"id": a.id, "plan_id": a.plan_id, "provider": a.provider,
                         "amount_npr": a.amount_npr, "status": a.status,
                         "created_at": a.created_at, "updated_at": a.updated_at}
                        for a in session.query(PaymentAttempt).filter_by(user_id=user_id).all()
                    ],
                    "entitlement": (
                        {"plan": e.plan, "status": e.status, "valid_until": e.valid_until,
                         "provider": e.provider, "updated_at": e.updated_at}
                        if (e := session.query(Entitlement).filter_by(user_id=user_id).first())
                        else None
                    ),
                },
                "shared_links": self.list_shared_by_user(user_id),
            }

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def close(self):
        self.engine.dispose()
