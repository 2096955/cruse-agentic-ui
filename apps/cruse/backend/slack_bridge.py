"""Bridge between Slack/Teams messaging and the CRUSE agent pipeline.

Issue #18: Build Slack and Teams bot.

This module allows the existing apps/slack/ application to reuse the CRUSE
backend's session management and response parsing infrastructure instead of
maintaining a separate agent connection flow.

Usage:
    from apps.cruse.backend.slack_bridge import process_slack_message

    response = await process_slack_message(
        agent_network="basic/hello_world",
        user_input="Hello, what can you do?",
        user_id="U12345",
    )
"""

import logging

from apps.cruse.backend.response_parser import parse_response_blocks
from apps.cruse.backend.session_manager import SessionManager

logger = logging.getLogger(__name__)

_session_manager: SessionManager | None = None


def get_session_manager() -> SessionManager:
    """Get the shared session manager (lazy-initialized, same instance as main app)."""
    global _session_manager
    if _session_manager is None:
        _session_manager = SessionManager()
    return _session_manager


def set_session_manager(manager: SessionManager) -> None:
    """Set the session manager instance (called by main app to share state)."""
    global _session_manager
    _session_manager = manager


async def process_slack_message(
    agent_network: str,
    user_input: str,
    user_id: str,
    session_id: str | None = None,
) -> dict:
    """Process a message from Slack/Teams through the CRUSE agent pipeline.

    Creates or reuses a session, runs the message through the agent network,
    and returns structured response blocks for rendering in messaging platforms.

    :param agent_network: The agent network to route the message to.
    :param user_input: The user's message text.
    :param user_id: The messaging platform user ID.
    :param session_id: Optional existing session ID to reuse.
    :return: Dict with 'text' (say blocks) and 'widgets' (gui blocks).
    """
    import asyncio

    # Create or get session
    if session_id is None:
        session_id = get_session_manager().create_session(agent_network)

    cruse_session = get_session_manager().get_session(session_id)
    if cruse_session is None:
        return {"text": "Session not found. Please start a new conversation.", "widgets": [], "session_id": None}

    try:
        # Run chat in thread pool (CruseSession.chat is synchronous)
        response = await asyncio.to_thread(cruse_session.chat, user_input)
    except Exception:
        logger.exception("Slack bridge: error processing message for user %s", user_id)
        return {
            "text": "Sorry, something went wrong processing your message.",
            "widgets": [],
            "session_id": session_id,
        }

    if not response:
        return {"text": "No response from agent.", "widgets": [], "session_id": session_id}

    # Parse into structured blocks
    blocks = parse_response_blocks(response)
    text_parts = []
    widget_parts = []

    for kind, content in blocks:
        if kind == "say":
            text_parts.append(content)
        elif kind == "gui_json":
            widget_parts.append(content)
        elif kind == "gui_html":
            text_parts.append("[Widget content available in web UI]")

    return {
        "text": "\n\n".join(text_parts) if text_parts else "No text response.",
        "widgets": widget_parts,
        "session_id": session_id,
    }
