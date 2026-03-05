"""Tests for CRUSE database repositories.

All tests use an in-memory SQLite database via the fixtures in conftest.py.
Repositories that use dialect-aware upserts (pg_insert / sqlite_insert) are
exercised through the SQLite code path.
"""
import uuid

import pytest
import pytest_asyncio

from apps.cruse.backend.db.repositories.user_repo import UserRepository
from apps.cruse.backend.db.repositories.usage_repo import UsageRepository
from apps.cruse.backend.db.repositories.api_key_repo import ApiKeyRepository
from apps.cruse.backend.db.repositories.message_repo import MessageRepository
from apps.cruse.backend.db.repositories.conversation_repo import ConversationRepository


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _clerk_id() -> str:
    """Generate a unique Clerk-style user ID for test isolation."""
    return f"user_{uuid.uuid4().hex[:12]}"


def _conv_id() -> str:
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# UserRepository
# ---------------------------------------------------------------------------

class TestUserRepository:
    @pytest.mark.asyncio
    async def test_upsert_creates_user(self, db_session):
        repo = UserRepository(db_session)
        clerk_id = _clerk_id()

        user = await repo.upsert(clerk_id, email="alice@example.com", display_name="Alice")

        assert user is not None
        assert user.clerk_id == clerk_id
        assert user.email == "alice@example.com"
        assert user.display_name == "Alice"

    @pytest.mark.asyncio
    async def test_upsert_updates_on_conflict(self, db_session):
        repo = UserRepository(db_session)
        clerk_id = _clerk_id()

        await repo.upsert(clerk_id, email="v1@example.com")
        user = await repo.upsert(clerk_id, email="v2@example.com")

        assert user.email == "v2@example.com"

    @pytest.mark.asyncio
    async def test_get_returns_none_for_nonexistent(self, db_session):
        repo = UserRepository(db_session)

        result = await repo.get("nonexistent_clerk_id")

        assert result is None

    @pytest.mark.asyncio
    async def test_count(self, db_session):
        repo = UserRepository(db_session)
        assert await repo.count() == 0

        await repo.upsert(_clerk_id(), email="a@example.com")
        await repo.upsert(_clerk_id(), email="b@example.com")

        assert await repo.count() == 2


# ---------------------------------------------------------------------------
# UsageRepository
# ---------------------------------------------------------------------------

class TestUsageRepository:
    @pytest.mark.asyncio
    async def test_increment_and_check_allows_under_limit(self, db_session):
        """First request for a user should be allowed."""
        # Need a user first (FK constraint)
        user_repo = UserRepository(db_session)
        clerk_id = _clerk_id()
        await user_repo.upsert(clerk_id)

        repo = UsageRepository(db_session)
        allowed, remaining = await repo.increment_and_check(clerk_id, max_requests=5)

        assert allowed is True
        assert remaining == 4  # 5 - 1

    @pytest.mark.asyncio
    async def test_increment_and_check_blocks_at_limit(self, db_session):
        """Once limit is reached, further requests should be blocked."""
        user_repo = UserRepository(db_session)
        clerk_id = _clerk_id()
        await user_repo.upsert(clerk_id)

        repo = UsageRepository(db_session)
        max_req = 3

        # Use up all requests
        for _ in range(max_req):
            allowed, _ = await repo.increment_and_check(clerk_id, max_requests=max_req)
            assert allowed is True

        # Next request should be blocked
        allowed, remaining = await repo.increment_and_check(clerk_id, max_requests=max_req)
        assert allowed is False
        assert remaining == 0

    @pytest.mark.asyncio
    async def test_get_remaining_no_usage(self, db_session):
        """A user with no usage today should have full remaining quota."""
        user_repo = UserRepository(db_session)
        clerk_id = _clerk_id()
        await user_repo.upsert(clerk_id)

        repo = UsageRepository(db_session)
        remaining, limit = await repo.get_remaining(clerk_id, max_requests=10)

        assert remaining == 10
        assert limit == 10

    @pytest.mark.asyncio
    async def test_get_remaining_after_usage(self, db_session):
        """Remaining count should decrease after each increment."""
        user_repo = UserRepository(db_session)
        clerk_id = _clerk_id()
        await user_repo.upsert(clerk_id)

        repo = UsageRepository(db_session)
        await repo.increment_and_check(clerk_id, max_requests=10)
        await repo.increment_and_check(clerk_id, max_requests=10)

        remaining, limit = await repo.get_remaining(clerk_id, max_requests=10)
        assert remaining == 8
        assert limit == 10


# ---------------------------------------------------------------------------
# ApiKeyRepository
# ---------------------------------------------------------------------------

class TestApiKeyRepository:
    @pytest.mark.asyncio
    async def test_store_creates_key(self, db_session):
        user_repo = UserRepository(db_session)
        clerk_id = _clerk_id()
        await user_repo.upsert(clerk_id)

        repo = ApiKeyRepository(db_session)
        key = await repo.store(
            user_clerk_id=clerk_id,
            provider="openai",
            encrypted_key="enc_abc123",
            key_version=1,
            label="My OpenAI Key",
        )

        assert key is not None
        assert key.provider == "openai"
        assert key.encrypted_key == "enc_abc123"
        assert key.label == "My OpenAI Key"
        assert key.is_valid is True

    @pytest.mark.asyncio
    async def test_list_for_user_returns_only_that_users_keys(self, db_session):
        user_repo = UserRepository(db_session)
        clerk_a = _clerk_id()
        clerk_b = _clerk_id()
        await user_repo.upsert(clerk_a)
        await user_repo.upsert(clerk_b)

        repo = ApiKeyRepository(db_session)
        await repo.store(clerk_a, "openai", "enc_1")
        await repo.store(clerk_a, "anthropic", "enc_2")
        await repo.store(clerk_b, "openai", "enc_3")

        keys_a = await repo.list_for_user(clerk_a)
        keys_b = await repo.list_for_user(clerk_b)

        assert len(keys_a) == 2
        assert len(keys_b) == 1
        assert all(k.user_clerk_id == clerk_a for k in keys_a)
        assert keys_b[0].user_clerk_id == clerk_b

    @pytest.mark.asyncio
    async def test_delete_removes_key(self, db_session):
        user_repo = UserRepository(db_session)
        clerk_id = _clerk_id()
        await user_repo.upsert(clerk_id)

        repo = ApiKeyRepository(db_session)
        await repo.store(clerk_id, "openai", "enc_xyz")

        deleted = await repo.delete(clerk_id, "openai")
        assert deleted is True

        result = await repo.get(clerk_id, "openai")
        assert result is None

    @pytest.mark.asyncio
    async def test_delete_nonexistent_returns_false(self, db_session):
        user_repo = UserRepository(db_session)
        clerk_id = _clerk_id()
        await user_repo.upsert(clerk_id)

        repo = ApiKeyRepository(db_session)
        deleted = await repo.delete(clerk_id, "openai")
        assert deleted is False


# ---------------------------------------------------------------------------
# ConversationRepository & MessageRepository
# ---------------------------------------------------------------------------

class TestConversationRepository:
    @pytest.mark.asyncio
    async def test_create_and_get(self, db_session):
        user_repo = UserRepository(db_session)
        clerk_id = _clerk_id()
        await user_repo.upsert(clerk_id)

        repo = ConversationRepository(db_session)
        conv_id = _conv_id()
        conv = await repo.create(
            conversation_id=conv_id,
            user_clerk_id=clerk_id,
            agent_network="defra-network",
            title="Test Conversation",
        )

        assert conv.id == conv_id
        assert conv.agent_network == "defra-network"
        assert conv.title == "Test Conversation"
        assert conv.is_active is True

        fetched = await repo.get(conv_id)
        assert fetched is not None
        assert fetched.id == conv_id

    @pytest.mark.asyncio
    async def test_get_nonexistent_returns_none(self, db_session):
        repo = ConversationRepository(db_session)
        result = await repo.get("nonexistent-conv-id")
        assert result is None

    @pytest.mark.asyncio
    async def test_list_for_user(self, db_session):
        user_repo = UserRepository(db_session)
        clerk_id = _clerk_id()
        await user_repo.upsert(clerk_id)

        repo = ConversationRepository(db_session)
        await repo.create(_conv_id(), clerk_id, "net-a", "Conv 1")
        await repo.create(_conv_id(), clerk_id, "net-b", "Conv 2")

        convs = await repo.list_for_user(clerk_id)
        assert len(convs) == 2

    @pytest.mark.asyncio
    async def test_deactivate(self, db_session):
        user_repo = UserRepository(db_session)
        clerk_id = _clerk_id()
        await user_repo.upsert(clerk_id)

        repo = ConversationRepository(db_session)
        conv_id = _conv_id()
        await repo.create(conv_id, clerk_id, "net-a")

        await repo.deactivate(conv_id)

        # Deactivated conversations should not appear in list_for_user
        convs = await repo.list_for_user(clerk_id)
        assert len(convs) == 0

        # But get should still return it
        conv = await repo.get(conv_id)
        assert conv is not None
        assert conv.is_active is False


class TestMessageRepository:
    @pytest.mark.asyncio
    async def test_create_and_list_for_conversation(self, db_session):
        user_repo = UserRepository(db_session)
        clerk_id = _clerk_id()
        await user_repo.upsert(clerk_id)

        conv_repo = ConversationRepository(db_session)
        conv_id = _conv_id()
        await conv_repo.create(conv_id, clerk_id, "test-network")

        msg_repo = MessageRepository(db_session)
        msg1 = await msg_repo.create(conv_id, role="user", content="Hello")
        msg2 = await msg_repo.create(conv_id, role="assistant", content="Hi there!")

        assert msg1.role == "user"
        assert msg1.content == "Hello"
        assert msg2.role == "assistant"

        messages = await msg_repo.list_for_conversation(conv_id)
        assert len(messages) == 2
        # Should be ordered by created_at ascending
        assert messages[0].content == "Hello"
        assert messages[1].content == "Hi there!"

    @pytest.mark.asyncio
    async def test_list_for_conversation_empty(self, db_session):
        user_repo = UserRepository(db_session)
        clerk_id = _clerk_id()
        await user_repo.upsert(clerk_id)

        conv_repo = ConversationRepository(db_session)
        conv_id = _conv_id()
        await conv_repo.create(conv_id, clerk_id, "test-network")

        msg_repo = MessageRepository(db_session)
        messages = await msg_repo.list_for_conversation(conv_id)
        assert messages == []

    @pytest.mark.asyncio
    async def test_messages_isolated_per_conversation(self, db_session):
        user_repo = UserRepository(db_session)
        clerk_id = _clerk_id()
        await user_repo.upsert(clerk_id)

        conv_repo = ConversationRepository(db_session)
        conv_a = _conv_id()
        conv_b = _conv_id()
        await conv_repo.create(conv_a, clerk_id, "net")
        await conv_repo.create(conv_b, clerk_id, "net")

        msg_repo = MessageRepository(db_session)
        await msg_repo.create(conv_a, "user", "Message in A")
        await msg_repo.create(conv_b, "user", "Message in B")

        msgs_a = await msg_repo.list_for_conversation(conv_a)
        msgs_b = await msg_repo.list_for_conversation(conv_b)

        assert len(msgs_a) == 1
        assert len(msgs_b) == 1
        assert msgs_a[0].content == "Message in A"
        assert msgs_b[0].content == "Message in B"
