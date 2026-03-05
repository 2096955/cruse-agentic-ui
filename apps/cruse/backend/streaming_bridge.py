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
import time

from starlette.websockets import WebSocket

from apps.cruse.backend.log_capture import LogRingBuffer
from apps.cruse.backend.models import ServerEventType
from apps.cruse.backend.response_parser import parse_response_blocks
from apps.cruse.backend.session_manager import CruseSession

logger = logging.getLogger(__name__)


async def send_event(websocket: WebSocket, event_type: ServerEventType, data=None):
    """Send a typed JSON event over the WebSocket.

    :param websocket: The WebSocket connection.
    :param event_type: The event type enum value.
    :param data: Optional data payload.
    """
    await websocket.send_json({"type": event_type.value, "data": data})


async def _drain_debug_events(websocket: WebSocket, cruse_session: CruseSession, log_buffer: LogRingBuffer | None):
    """Drain debug processor and log buffer queues and emit events over WebSocket.

    :param websocket: The WebSocket connection.
    :param cruse_session: The active CRUSE session (has debug_processor).
    :param log_buffer: Optional log ring buffer to drain.
    """
    for entry in cruse_session.debug_processor.drain():
        await send_event(websocket, ServerEventType.AGENT_TRACE, entry)
    if log_buffer is not None:
        for entry in log_buffer.drain():
            await send_event(websocket, ServerEventType.SERVER_LOG, entry)


async def process_chat_message(
    websocket: WebSocket,
    cruse_session: CruseSession,
    user_input: str,
    log_buffer: LogRingBuffer | None = None,
    db_session=None,
):
    """Process a user message through the CRUSE agent and stream results to the WebSocket.

    Uses CruseSession.chat() which internally calls StreamingInputProcessor.process_once().
    Runs in a thread to avoid blocking the event loop. After the full response is available,
    it parses the response into say/gui blocks and emits structured events.

    :param websocket: The WebSocket connection to send events on.
    :param cruse_session: The active CRUSE session.
    :param user_input: The user's message text.
    :param log_buffer: Optional log ring buffer for server log streaming.
    :param db_session: Optional async DB session for persisting messages.
    """
    await send_event(websocket, ServerEventType.AGENT_ACTIVITY, {"status": "thinking", "agents": ["cruse"]})

    # ── Persist user message to DB ──
    if db_session is not None:
        try:
            from apps.cruse.backend.db.repositories.message_repo import MessageRepository
            repo = MessageRepository(db_session)
            await repo.create(cruse_session.session_id, "user", user_input)
        except Exception:
            logger.warning("Failed to persist user message for session %s", cruse_session.session_id, exc_info=True)

    try:
        # Run the synchronous chat call in a thread pool.
        # Send periodic keepalive pings and drain debug queues every 2 seconds
        # to provide real-time visibility during long agent processing chains.
        t_bridge_start = time.time()
        logger.debug("process_chat_message: dispatching to thread pool")
        chat_task = asyncio.ensure_future(asyncio.to_thread(cruse_session.chat, user_input))

        poll_count = 0
        while not chat_task.done():
            await asyncio.sleep(2)
            poll_count += 1
            elapsed = time.time() - t_bridge_start
            logger.debug("poll #%d, elapsed=%.1fs, task.done=%s", poll_count, elapsed, chat_task.done())
            if not chat_task.done():
                await _drain_debug_events(websocket, cruse_session, log_buffer)
                await send_event(
                    websocket,
                    ServerEventType.AGENT_ACTIVITY,
                    {"status": "thinking", "agents": ["cruse"]},
                )

        response = chat_task.result()
        logger.debug("process_chat_message: chat completed in %.2fs", time.time() - t_bridge_start)

        # Final drain to catch any remaining debug messages
        await _drain_debug_events(websocket, cruse_session, log_buffer)

        if not response:
            await send_event(websocket, ServerEventType.ERROR, {"message": "No response from agent"})
            await send_event(websocket, ServerEventType.DONE)
            return

        # Parse the response into structured blocks
        blocks = parse_response_blocks(response)
        has_gui_block = any(kind in ("gui_json", "gui_html") for kind, _ in blocks)

        for kind, content in blocks:
            if kind == "say":
                await send_event(websocket, ServerEventType.CHAT_COMPLETE, content)
            elif kind == "gui_json":
                await send_event(websocket, ServerEventType.WIDGET_SCHEMA, content)
            elif kind == "gui_html":
                # Legacy HTML fallback - send as widget with raw HTML marker
                await send_event(websocket, ServerEventType.WIDGET_SCHEMA, {"_html": content})

        # If no gui block was emitted, explicitly clear any stale widget (#90)
        if not has_gui_block:
            await send_event(websocket, ServerEventType.WIDGET_SCHEMA, {"display": False})

        # ── Persist assistant message to DB ──
        if db_session is not None:
            try:
                # Reconstruct full assistant text from say blocks
                assistant_text = "\n".join(content for kind, content in blocks if kind == "say")
                if assistant_text:
                    from apps.cruse.backend.db.repositories.message_repo import MessageRepository
                    repo = MessageRepository(db_session)
                    widget_meta = None
                    for kind, content in blocks:
                        if kind == "gui_json":
                            widget_meta = content
                            break
                    await repo.create(
                        cruse_session.session_id, "assistant", assistant_text,
                        metadata={"widget_schema": widget_meta} if widget_meta else None,
                    )
            except Exception:
                logger.warning("Failed to persist assistant message for session %s",
                               cruse_session.session_id, exc_info=True)

    except asyncio.TimeoutError:
        logger.warning("Chat message timed out for session %s", cruse_session.session_id)
        await send_event(websocket, ServerEventType.ERROR, {
            "message": "The AI agent took too long to respond. Please try again.",
            "category": "llm_timeout",
            "retryable": True,
        })
    except Exception as exc:
        logger.exception("Error processing chat message")
        category = "unknown"
        message = "An error occurred processing your message"
        retryable = True
        exc_str = str(exc).lower()
        if "token" in exc_str or "context length" in exc_str or "context_length" in exc_str:
            category = "token_limit"
            message = "The conversation is too long. Please start a new chat."
            retryable = False
        elif "timeout" in exc_str or "timed out" in exc_str:
            category = "llm_timeout"
            message = "The AI agent took too long to respond. Please try again."
        await send_event(websocket, ServerEventType.ERROR, {
            "message": message,
            "category": category,
            "retryable": retryable,
        })

    await send_event(websocket, ServerEventType.DONE)
