"""SQLAlchemy ORM models for CRUSE persistent storage.

9 tables covering users, conversations, rate limiting, API keys,
preferences, feedback, and request logging.
"""

from datetime import date, datetime, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from apps.cruse.backend.db.base import Base


# ---------------------------------------------------------------------------
# Helper: use JSONB on PostgreSQL, fallback to JSON on SQLite
# ---------------------------------------------------------------------------
try:
    from sqlalchemy import JSON as FallbackJSON
except ImportError:
    FallbackJSON = None

# We use JSONB in column definitions. SQLAlchemy renders it as JSON on SQLite.
JSONType = JSONB().with_variant(FallbackJSON, "sqlite") if FallbackJSON else JSONB()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _uuid() -> str:
    return str(uuid4())


# ---------------------------------------------------------------------------
# User
# ---------------------------------------------------------------------------
class User(Base):
    """A CRUSE user, keyed by their Clerk user ID."""

    __tablename__ = "users"

    clerk_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    email: Mapped[Optional[str]] = mapped_column(String(320), unique=True, nullable=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(String(50), default="user")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, server_default=func.now()
    )
    # Relationships
    user_preference: Mapped[Optional["UserPreference"]] = relationship(back_populates="user", cascade="all, delete-orphan", uselist=False)
    daily_usage: Mapped[list["DailyUsage"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    api_keys: Mapped[list["ApiKey"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    conversations: Mapped[list["Conversation"]] = relationship(back_populates="user", cascade="all, delete-orphan")


# ---------------------------------------------------------------------------
# DailyUsage (rate limiting)
# ---------------------------------------------------------------------------
class DailyUsage(Base):
    """Per-user per-day request counter for rate limiting."""

    __tablename__ = "daily_usage"
    __table_args__ = (
        UniqueConstraint("user_clerk_id", "usage_date", name="uq_daily_usage_user_date"),
        Index("ix_daily_usage_user_clerk_id", "user_clerk_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_clerk_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("users.clerk_id", ondelete="CASCADE"), nullable=False
    )
    usage_date: Mapped[date] = mapped_column(Date, default=_today, nullable=False)
    request_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_requests: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, server_default=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="daily_usage")


# ---------------------------------------------------------------------------
# ApiKey (BYOK)
# ---------------------------------------------------------------------------
class ApiKey(Base):
    """An encrypted API key stored by a user for Bring Your Own Key."""

    __tablename__ = "api_keys"
    __table_args__ = (
        UniqueConstraint("user_clerk_id", "provider", name="uq_api_keys_user_provider"),
        Index("ix_api_keys_user_clerk_id", "user_clerk_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_clerk_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("users.clerk_id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    encrypted_key: Mapped[str] = mapped_column(Text, nullable=False)
    key_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    label: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_valid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, server_default=func.now()
    )
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="api_keys")


# ---------------------------------------------------------------------------
# UserPreference
# ---------------------------------------------------------------------------
class UserPreference(Base):
    """User-specific preferences (theme, provider selection, etc.)."""

    __tablename__ = "user_preferences"
    __table_args__ = (
        UniqueConstraint("user_clerk_id", name="uq_user_preferences_user"),
        Index("ix_user_preferences_user_clerk_id", "user_clerk_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_clerk_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("users.clerk_id", ondelete="CASCADE"), nullable=False
    )
    settings: Mapped[Optional[dict]] = mapped_column(JSONType, default=dict, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, server_default=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="user_preference")


# ---------------------------------------------------------------------------
# Conversation (replaces old ChatSession)
# ---------------------------------------------------------------------------
class Conversation(Base):
    """A conversation between a user and an agent network."""

    __tablename__ = "conversations"
    __table_args__ = (
        Index("ix_conversations_user_clerk_id", "user_clerk_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_clerk_id: Mapped[Optional[str]] = mapped_column(
        String(255), ForeignKey("users.clerk_id", ondelete="SET NULL"), nullable=True
    )
    agent_network: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, server_default=func.now()
    )

    user: Mapped[Optional["User"]] = relationship(back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="Message.created_at"
    )


# ---------------------------------------------------------------------------
# Message
# ---------------------------------------------------------------------------
class Message(Base):
    """A single message in a conversation."""

    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_conversation_id", "conversation_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_: Mapped[Optional[dict]] = mapped_column("metadata", JSONType, default=dict, nullable=True)
    token_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")
    feedback: Mapped[list["MessageFeedback"]] = relationship(
        back_populates="message", cascade="all, delete-orphan"
    )


# ---------------------------------------------------------------------------
# MessageFeedback
# ---------------------------------------------------------------------------
class MessageFeedback(Base):
    """User feedback (thumbs up/down, comment) on a message."""

    __tablename__ = "message_feedback"
    __table_args__ = (
        Index("ix_message_feedback_message_id", "message_id"),
        Index("ix_message_feedback_user_clerk_id", "user_clerk_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    message_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("messages.id", ondelete="CASCADE"), nullable=False
    )
    user_clerk_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("users.clerk_id", ondelete="CASCADE"), nullable=False
    )
    rating: Mapped[int] = mapped_column(Integer, nullable=False)  # 1 = thumbs up, -1 = thumbs down
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )

    message: Mapped["Message"] = relationship(back_populates="feedback")


# ---------------------------------------------------------------------------
# FeedbackReport (aggregation)
# ---------------------------------------------------------------------------
class FeedbackReport(Base):
    """Aggregated feedback report for analytics."""

    __tablename__ = "feedback_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    report_date: Mapped[date] = mapped_column(Date, nullable=False, unique=True)
    total_feedback: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    avg_rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    context: Mapped[Optional[dict]] = mapped_column(JSONType, default=dict, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )


# ---------------------------------------------------------------------------
# RequestLog
# ---------------------------------------------------------------------------
class RequestLog(Base):
    """Per-request log for analytics and debugging."""

    __tablename__ = "request_log"
    __table_args__ = (
        Index("ix_request_log_user_clerk_id", "user_clerk_id"),
        Index("ix_request_log_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_clerk_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    endpoint: Mapped[str] = mapped_column(String(255), nullable=False)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    conversation_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )
