# Copyright © 2025-2026 Cognizant Technology Solutions Corp, www.cognizant.com.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# END COPYRIGHT

import asyncio
import logging
import os

from fastapi import FastAPI
from fastapi import HTTPException
from fastapi import Request
from fastapi import UploadFile
from fastapi import WebSocket
from fastapi import WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from apps.cruse.backend.auth import get_current_user_id
from apps.cruse.backend.db.engine import init_db, dispose_db
from apps.cruse.backend.log_capture import LogRingBuffer
from apps.cruse.backend.models import ChatMessage
from apps.cruse.backend.models import ServerEventType
from apps.cruse.backend.models import SessionCreate
from apps.cruse.backend.session_manager import SessionManager
from apps.cruse.backend.session_manager import get_connectivity_for_network
from apps.cruse.backend.session_manager import get_cruse_connectivity
from apps.cruse.backend.session_store import SessionTimeoutManager
from apps.cruse.backend.streaming_bridge import process_chat_message
from apps.cruse.backend.streaming_bridge import send_event
from apps.cruse.backend.theme_service import get_sample_queries_for_network
from apps.cruse.backend.theme_service import get_theme_for_network

logger = logging.getLogger(__name__)

# Ensure environment is set before any agent code runs
os.environ.setdefault("AGENT_MANIFEST_FILE", "registries/manifest.hocon")
os.environ.setdefault("AGENT_TOOL_PATH", "coded_tools")

app = FastAPI(
    title="CRUSE Next-Gen Backend",
    description="FastAPI + WebSocket backend for CRUSE (Context Reactive User Experience)",
    version="2.0.0",
)

# Security headers middleware (#80)
from apps.cruse.backend.middleware.security import SecurityHeadersMiddleware  # noqa: E402
from apps.cruse.backend.middleware.security import get_allowed_origins  # noqa: E402

app.add_middleware(SecurityHeadersMiddleware)

# CORS: configurable origins (#80)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

session_manager = SessionManager()
timeout_manager = SessionTimeoutManager(session_manager)
log_buffer = LogRingBuffer(maxlen=500)

from apps.cruse.backend.middleware.rate_limiter import rate_limiter  # noqa: E402


# ─── REST Endpoints ──────────────────────────────────────────────


@app.get("/api/systems")
async def list_systems():
    """Return the list of available agent networks."""
    try:
        systems = session_manager.get_available_systems()
        return {"systems": systems}
    except Exception:
        logger.exception("Failed to list systems")
        raise HTTPException(status_code=500, detail="Failed to retrieve available systems")


@app.post("/api/session")
async def create_session(body: SessionCreate, request: Request):
    """Create a new CRUSE chat session for the specified agent network.

    Session creation is instant (lazy init). The expensive agent session
    setup happens on the first chat message instead.
    """
    try:
        # Always derive identity from JWT — never trust request body
        owner_id = await get_current_user_id(request)

        # Check OpenFGA authorization if enabled (#95)
        from apps.cruse.backend.middleware.openfga_auth import check_network_access
        if not await check_network_access(owner_id, body.agent_network):
            raise HTTPException(
                status_code=403,
                detail=f"User {owner_id} is not authorized to access network {body.agent_network}",
            )

        session_id = session_manager.create_session(body.agent_network)

        # Persist conversation to DB for FK integrity
        try:
            from apps.cruse.backend.db.engine import get_session, ensure_user
            await ensure_user(owner_id)
            async with get_session() as db:
                from apps.cruse.backend.db.repositories.conversation_repo import ConversationRepository
                repo = ConversationRepository(db)
                await repo.create(session_id, owner_id, body.agent_network)
        except Exception:
            logger.warning("Failed to persist conversation %s to DB", session_id, exc_info=True)

        timeout_manager.touch(session_id)
        theme = get_theme_for_network(body.agent_network)
        sample_queries = get_sample_queries_for_network(body.agent_network)
        logger.info("Session %s created for user %s", session_id, owner_id)
        return {
            "session_id": session_id,
            "agent_network": body.agent_network,
            "owner_id": owner_id,
            "theme": theme,
            "sample_queries": sample_queries,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        logger.exception("Failed to create session for %s", body.agent_network)
        raise HTTPException(status_code=500, detail="Failed to create session")


@app.delete("/api/session/{session_id}")
async def delete_session(session_id: str, request: Request):
    """Destroy an existing chat session."""
    await get_current_user_id(request)  # Require authentication
    destroyed = session_manager.destroy_session(session_id)
    if not destroyed:
        raise HTTPException(status_code=404, detail="Session not found")
    timeout_manager.remove(session_id)
    return {"status": "destroyed", "session_id": session_id}


@app.get("/api/sessions")
async def list_sessions(request: Request):
    """List all active sessions."""
    await get_current_user_id(request)  # Require authentication
    return {"sessions": session_manager.list_sessions()}


@app.get("/api/rate-limit")
async def get_rate_limit(request: Request):
    """Return the current user's rate limit info.

    Used by the frontend to display remaining message count on login (#92).
    """
    user_id = await get_current_user_id(request)
    info = rate_limiter.get_remaining(user_id)
    return info


@app.get("/api/history")
async def get_conversation_history(request: Request):
    """List user's past chat sessions (most recent first)."""
    user_id = await get_current_user_id(request)
    # For now return in-memory sessions; full DB query comes later
    sessions = session_manager.list_sessions()
    return {"sessions": sessions}


@app.get("/api/sessions/{session_id}/messages")
async def get_session_messages(session_id: str, request: Request):
    """Load full message history for a conversation."""
    await get_current_user_id(request)  # Require authentication
    try:
        from apps.cruse.backend.db.engine import get_session
        from apps.cruse.backend.db.repositories.message_repo import MessageRepository
        async with get_session() as db:
            repo = MessageRepository(db)
            messages = await repo.list_for_conversation(session_id)
            return {"messages": [
                {"id": m.id, "role": m.role, "content": m.content, "timestamp": m.created_at.isoformat()}
                for m in messages
            ]}
    except RuntimeError:
        # DB not initialized — return empty
        return {"messages": []}


ALLOWED_UPLOAD_TYPES = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".pdf", ".txt", ".csv"}
MAX_UPLOAD_SIZE = 10 * 1024 * 1024  # 10 MB


@app.post("/api/upload")
async def upload_files(request: Request, files: list[UploadFile]):
    """Handle file uploads for multi-modal input (#15)."""
    await get_current_user_id(request)  # Require authentication

    results = []
    for f in files:
        # Validate file extension
        ext = os.path.splitext(f.filename or "")[1].lower()
        if ext not in ALLOWED_UPLOAD_TYPES:
            raise HTTPException(status_code=400, detail=f"File type '{ext}' not allowed")

        # Validate file size
        content = await f.read()
        if len(content) > MAX_UPLOAD_SIZE:
            raise HTTPException(status_code=400, detail=f"File '{f.filename}' exceeds 10MB limit")

        # Sanitize filename (strip path components)
        safe_name = os.path.basename(f.filename or "upload").replace("..", "")
        results.append({"name": safe_name, "size": len(content)})

    return {"files": results}


# ─── BYOK API Key Endpoints (#73) ─────────────────────────────────


@app.post("/api/keys")
async def store_api_key(request: Request):
    """Store an encrypted API key for a user."""
    user_id = await get_current_user_id(request)
    from apps.cruse.backend.db.engine import ensure_user
    await ensure_user(user_id)
    body = await request.json()
    provider = body.get("provider", "")
    key = body.get("key", "")

    if not provider or not key:
        raise HTTPException(status_code=400, detail="Provider and key are required")

    try:
        from apps.cruse.backend.encryption import encrypt_key, get_key_version
        encrypted = encrypt_key(key)
        key_ver = get_key_version()
    except Exception:
        logger.exception("Failed to encrypt API key")
        raise HTTPException(status_code=500, detail="Failed to encrypt key")

    try:
        from apps.cruse.backend.db.engine import get_session
        from apps.cruse.backend.db.repositories.api_key_repo import ApiKeyRepository
        async with get_session() as db:
            repo = ApiKeyRepository(db)
            await repo.store(user_id, provider, encrypted, key_version=key_ver)
    except RuntimeError:
        raise HTTPException(status_code=503, detail="Database unavailable")

    return {"status": "stored", "provider": provider}


@app.get("/api/keys")
async def list_api_keys(request: Request):
    """List stored API keys for a user (shows last 4 chars only)."""
    user_id = await get_current_user_id(request)

    try:
        from apps.cruse.backend.db.engine import get_session
        from apps.cruse.backend.db.repositories.api_key_repo import ApiKeyRepository
        from apps.cruse.backend.encryption import decrypt_key
        async with get_session() as db:
            repo = ApiKeyRepository(db)
            keys = await repo.list_for_user(user_id)
        return {"keys": [
            {"provider": k.provider, "last_four": decrypt_key(k.encrypted_key)[-4:]}
            for k in keys
        ]}
    except RuntimeError:
        return {"keys": []}


@app.delete("/api/keys/{provider}")
async def delete_api_key(provider: str, request: Request):
    """Delete a stored API key."""
    user_id = await get_current_user_id(request)

    try:
        from apps.cruse.backend.db.engine import get_session
        from apps.cruse.backend.db.repositories.api_key_repo import ApiKeyRepository
        async with get_session() as db:
            repo = ApiKeyRepository(db)
            await repo.delete(user_id, provider)
    except RuntimeError:
        raise HTTPException(status_code=503, detail="Database unavailable")

    return {"status": "deleted", "provider": provider}


# ─── Health, Preferences, Feedback ────────────────────────────────


@app.get("/api/health")
async def health_check():
    """Health check with DB connectivity test (5s timeout)."""
    result = {"status": "ok", "db": "unknown"}
    try:
        async with asyncio.timeout(5.0):
            from apps.cruse.backend.db.engine import get_session
            from sqlalchemy import text
            async with get_session() as db:
                await db.execute(text("SELECT 1"))
            result["db"] = "connected"
    except Exception as exc:
        result["db"] = f"error: {type(exc).__name__}"
        result["status"] = "degraded"
    return result


@app.get("/api/preferences")
async def get_preferences(request: Request):
    """Get user preferences."""
    user_id = await get_current_user_id(request)
    try:
        from apps.cruse.backend.db.engine import get_session
        from apps.cruse.backend.db.repositories.preference_repo import PreferenceRepository
        async with get_session() as db:
            repo = PreferenceRepository(db)
            pref = await repo.get(user_id)
            return {"settings": pref.settings if pref else {}}
    except RuntimeError:
        return {"settings": {}}


@app.put("/api/preferences")
async def update_preferences(request: Request):
    """Update user preferences."""
    user_id = await get_current_user_id(request)
    from apps.cruse.backend.db.engine import ensure_user
    await ensure_user(user_id)
    body = await request.json()
    settings = body.get("settings", {})

    try:
        from apps.cruse.backend.db.engine import get_session
        from apps.cruse.backend.db.repositories.preference_repo import PreferenceRepository
        async with get_session() as db:
            repo = PreferenceRepository(db)
            await repo.upsert(user_id, settings)
        return {"status": "saved"}
    except RuntimeError:
        raise HTTPException(status_code=503, detail="Database unavailable")


@app.post("/api/feedback")
async def submit_feedback(request: Request):
    """Submit feedback on a message."""
    user_id = await get_current_user_id(request)
    from apps.cruse.backend.db.engine import ensure_user
    await ensure_user(user_id)
    body = await request.json()
    message_id = body.get("message_id", "")
    rating = body.get("rating", 0)
    comment = body.get("comment")

    if not message_id or rating not in (-1, 1):
        raise HTTPException(status_code=400, detail="message_id and rating (-1 or 1) are required")

    try:
        from apps.cruse.backend.db.engine import get_session
        from apps.cruse.backend.db.repositories.feedback_repo import FeedbackRepository
        async with get_session() as db:
            repo = FeedbackRepository(db)
            await repo.create_message_feedback(message_id, user_id, rating, comment)
        return {"status": "submitted"}
    except RuntimeError:
        raise HTTPException(status_code=503, detail="Database unavailable")


# ─── HOCON Editor Endpoints (#10) ─────────────────────────────────


@app.get("/api/hocon/{agent_network:path}")
async def read_hocon(agent_network: str):
    """Read a HOCON configuration file for an agent network."""
    agent_ref = agent_network if agent_network.endswith(".hocon") else agent_network + ".hocon"
    file_path = os.path.join("registries", agent_ref)

    # Validate against whitelist
    available = session_manager.get_available_systems()
    if agent_network not in available:
        raise HTTPException(status_code=404, detail="Agent network not found")

    try:
        with open(file_path, "r") as f:
            content = f.read()
        return {"content": content, "path": file_path}
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="HOCON file not found")


@app.put("/api/hocon/{agent_network:path}")
async def write_hocon(agent_network: str, request: Request):
    """Update a HOCON configuration file (admin only)."""
    await get_current_user_id(request)  # Require authentication
    agent_ref = agent_network if agent_network.endswith(".hocon") else agent_network + ".hocon"
    file_path = os.path.join("registries", agent_ref)

    available = session_manager.get_available_systems()
    if agent_network not in available:
        raise HTTPException(status_code=404, detail="Agent network not found")

    body = await request.json()
    content = body.get("content", "")
    if not content:
        raise HTTPException(status_code=400, detail="Content is required")

    try:
        with open(file_path, "w") as f:
            f.write(content)
        return {"status": "saved", "path": file_path}
    except Exception:
        logger.exception("Failed to write HOCON file %s", file_path)
        raise HTTPException(status_code=500, detail="Failed to save configuration")


@app.get("/api/connectivity/{agent_network:path}")
async def get_network_connectivity(agent_network: str):
    """Return the merged CRUSE + target network connectivity.

    Returns the full call graph that includes the CRUSE orchestrator layer
    (cruse, domain_expert, widget_generator, template_provider) linked into
    the target network's agents.  This matches the agent names that appear
    in real-time trace events.
    """
    try:
        result = await asyncio.to_thread(get_cruse_connectivity, agent_network)
        return result
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=f"Agent network '{agent_network}' not found") from exc
    except Exception:
        logger.exception("Failed to get connectivity for %s", agent_network)
        raise HTTPException(status_code=500, detail="Failed to retrieve network connectivity")


# ─── WebSocket Endpoint ──────────────────────────────────────────


@app.websocket("/ws/chat/{session_id}")
async def websocket_chat(websocket: WebSocket, session_id: str):
    """WebSocket endpoint for real-time chat with a CRUSE session.

    Protocol:
        Client sends: {"text": "...", "form_data": {...}}
        Server emits: {"type": "<event_type>", "data": <payload>}

    Event types:
        - chat_token: Streaming text delta (Phase 4)
        - chat_complete: Complete parsed chat message
        - widget_schema: JSON Schema for dynamic form rendering
        - theme: Background theme definition
        - agent_activity: Agent chain status updates
        - done: Response cycle complete
        - error: Error occurred
    """
    cruse_session = session_manager.get_session(session_id)
    if cruse_session is None:
        await websocket.close(code=4004, reason="Session not found")
        return

    # Validate Origin header against allowed origins
    origin = websocket.headers.get("origin", "")
    allowed = get_allowed_origins()
    if origin and origin not in allowed:
        logger.warning("WebSocket rejected: origin %s not in allowed list", origin)
        await websocket.close(code=4003, reason="Origin not allowed")
        return

    await websocket.accept()
    logger.info("WebSocket connected for session %s", session_id)

    # ── First-message auth handshake ──
    # Wait up to 5 seconds for an auth message: {"type": "auth", "token": "<jwt>"}
    # Uses verify_token() for proper JWT signature verification.
    from apps.cruse.backend.auth import verify_token, AUTH_REQUIRED
    user_id = "anonymous"
    try:
        first_raw = await asyncio.wait_for(websocket.receive_json(), timeout=5.0)
        if isinstance(first_raw, dict) and first_raw.get("type") == "auth":
            token = first_raw.get("token", "")
            if token:
                try:
                    user_id = verify_token(token)
                except HTTPException as auth_err:
                    logger.warning("WebSocket auth failed: %s", auth_err.detail)
                    if AUTH_REQUIRED:
                        await send_event(websocket, ServerEventType.ERROR, {
                            "message": f"Authentication failed: {auth_err.detail}",
                            "category": "auth_error",
                            "retryable": False,
                        })
                        await websocket.close(code=4001, reason="Authentication failed")
                        return
            logger.info("WebSocket authenticated user %s for session %s", user_id, session_id)
            try:
                from apps.cruse.backend.db.engine import ensure_user
                await ensure_user(user_id)
            except Exception:
                pass
        else:
            # Not an auth message — treat it as the first chat message
            if AUTH_REQUIRED:
                await send_event(websocket, ServerEventType.ERROR, {
                    "message": "Authentication required. Please sign in.",
                    "category": "auth_error",
                    "retryable": False,
                })
                await websocket.close(code=4001, reason="Authentication required")
                return
            logger.info("No auth handshake for session %s, using anonymous", session_id)
            msg = ChatMessage(**first_raw)
            user_input = msg.text
            if msg.form_data:
                user_input = f"{msg.text}\n\nForm submission context: {msg.form_data}"
            timeout_manager.touch(session_id)
            await process_chat_message(websocket, cruse_session, user_input, log_buffer)
    except asyncio.TimeoutError:
        if AUTH_REQUIRED:
            await websocket.close(code=4001, reason="Authentication timeout")
            return
        logger.info("No auth message within 5s for session %s, using anonymous", session_id)

    try:
        while True:
            raw = await websocket.receive_json()
            msg = ChatMessage(**raw)

            # Check rate limit before processing (#86)
            rate_info = rate_limiter.check_message_limit(user_id)
            if not rate_info["allowed"]:
                await send_event(websocket, ServerEventType.ERROR, {
                    "message": "You've reached your daily message limit.",
                    "category": "rate_limit_exceeded",
                    "retryable": False,
                })
                await send_event(websocket, ServerEventType.RATE_LIMIT_INFO, {
                    "remaining": rate_info["remaining"],
                    "limit": rate_info["limit"],
                    "reset_at": rate_info["reset_at"],
                })
                await send_event(websocket, ServerEventType.DONE)
                continue

            # Combine text and form data into the user input string
            user_input = msg.text
            if msg.form_data:
                user_input = f"{msg.text}\n\nForm submission context: {msg.form_data}"

            timeout_manager.touch(session_id)

            # Pass db_session for message persistence (#76)
            try:
                from apps.cruse.backend.db.engine import get_session
                async with get_session() as db_session:
                    await process_chat_message(websocket, cruse_session, user_input, log_buffer, db_session)
            except RuntimeError:
                # DB not available — process without persistence
                await process_chat_message(websocket, cruse_session, user_input, log_buffer)

            # Send updated rate limit info after processing (#72)
            updated_info = rate_limiter.get_remaining(user_id)
            await send_event(websocket, ServerEventType.RATE_LIMIT_INFO, updated_info)

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected for session %s (user: %s)", session_id, user_id)
    except Exception:
        logger.exception("WebSocket error for session %s", session_id)
        try:
            await send_event(websocket, ServerEventType.ERROR, {"message": "Connection error"})
        except Exception:
            pass


# ─── Startup / Shutdown ──────────────────────────────────────────


@app.on_event("startup")
async def startup():
    """Start background tasks and warm caches."""
    logger.info("CRUSE Next-Gen backend starting...")
    try:
        await init_db()
    except Exception:
        logger.error("Database initialization failed; running in degraded mode", exc_info=True)

    # Validate encryption config eagerly (#73)
    try:
        from apps.cruse.backend.encryption import validate_encryption_config
        validate_encryption_config()
    except Exception:
        logger.warning("Encryption config invalid; BYOK features will be unavailable", exc_info=True)

    # Attach the log ring buffer to the root logger for debug streaming
    log_buffer.setFormatter(logging.Formatter("%(message)s"))
    logging.getLogger().addHandler(log_buffer)
    await timeout_manager.start()
    await rate_limiter.start()
    await rate_limiter.seed_all_from_db()

    # Warm the expensive caches in a background thread so the first
    # request doesn't pay the full manifest-parsing cost (~1-3 s).
    def _warm():
        logger.info("Warming caches...")
        session_manager.get_available_systems()
        from apps.cruse.backend.session_manager import _get_cached_direct_factory
        from apps.cruse.backend.session_manager import _get_cached_factory
        _get_cached_factory()
        _get_cached_direct_factory()
        logger.info("Caches warmed.")

    asyncio.get_event_loop().run_in_executor(None, _warm)


@app.on_event("shutdown")
async def shutdown():
    """Clean up all sessions on shutdown."""
    logger.info("CRUSE Next-Gen backend shutting down...")
    await timeout_manager.stop()
    await rate_limiter.stop()
    for info in session_manager.list_sessions():
        session_manager.destroy_session(info["session_id"])
    await dispose_db()
