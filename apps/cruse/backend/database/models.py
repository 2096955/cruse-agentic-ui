"""SQLAlchemy ORM models for CRUSE persistent storage."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    """Base class for all ORM models."""
    pass


class User(Base):
    """A CRUSE user, keyed by their Clerk user ID."""
    __tablename__ = "users"

    id = Column(String(255), primary_key=True)  # Clerk user ID
    email = Column(String(320), unique=True, nullable=True)
    display_name = Column(String(255), nullable=True)
    role = Column(String(50), default="user")  # "user" or "admin"
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    preferences = Column(JSON, default=dict)

    sessions = relationship("ChatSession", back_populates="user", cascade="all, delete-orphan")
    api_keys = relationship("ApiKey", back_populates="user", cascade="all, delete-orphan")
    rate_limits = relationship("RateLimitRecord", back_populates="user", cascade="all, delete-orphan")


class ChatSession(Base):
    """A chat session between a user and an agent network."""
    __tablename__ = "chat_sessions"

    id = Column(String(36), primary_key=True)  # UUID
    user_id = Column(String(255), ForeignKey("users.id"), nullable=True)
    agent_network = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    is_active = Column(Boolean, default=True)

    user = relationship("User", back_populates="sessions")
    messages = relationship("Message", back_populates="session", cascade="all, delete-orphan", order_by="Message.timestamp")


class Message(Base):
    """A single message in a chat session."""
    __tablename__ = "messages"

    id = Column(String(36), primary_key=True)  # UUID
    session_id = Column(String(36), ForeignKey("chat_sessions.id"), nullable=False)
    role = Column(String(20), nullable=False)  # "user" or "assistant"
    content = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    metadata_ = Column("metadata", JSON, default=dict)  # widget_schema, form_data, etc.

    session = relationship("ChatSession", back_populates="messages")


class ApiKey(Base):
    """An encrypted API key stored by a user for BYOK."""
    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(255), ForeignKey("users.id"), nullable=False)
    provider = Column(String(50), nullable=False)  # "openai", "anthropic", etc.
    encrypted_key = Column(Text, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    last_used_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="api_keys")


class RateLimitRecord(Base):
    """Tracks request counts for rate limiting."""
    __tablename__ = "rate_limits"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(255), ForeignKey("users.id"), nullable=False)
    request_count = Column(Integer, default=0)
    window_start = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    window_type = Column(String(20), default="daily")  # "daily", "hourly"
    max_requests = Column(Integer, default=50)

    user = relationship("User", back_populates="rate_limits")
