"""Bridge between Clerk authentication and Neuro SAN OpenFGA authorization.

Maps Clerk user IDs from JWT claims to OpenFGA actor identities, enabling
the existing OpenFGA authorization plugin to gate access based on
Clerk-authenticated users.

Issue #95: Connect Clerk authentication with Neuro SAN OpenFGA authorization.
"""

import logging
import os

logger = logging.getLogger(__name__)

# OpenFGA environment configuration
OPENFGA_ENABLED = os.environ.get("CRUSE_OPENFGA_ENABLED", "false").lower() == "true"


async def check_network_access(user_id: str, agent_network: str) -> bool:
    """Check if a Clerk-authenticated user is authorized to access an agent network.

    Uses the Neuro SAN OpenFGA Authorizer when CRUSE_OPENFGA_ENABLED=true.
    When disabled, all authenticated users have access (development mode).

    :param user_id: The Clerk user ID (from JWT 'sub' claim).
    :param agent_network: The agent network name to check access for.
    :return: True if authorized, False otherwise.
    """
    if not OPENFGA_ENABLED:
        return True

    try:
        from neuro_san.internals.authorization.factory.authorizer_factory import AuthorizerFactory

        resource_type = os.environ.get("AGENT_AUTHORIZER_RESOURCE_KEY", "AgentNetwork")
        actor_type = os.environ.get("AGENT_AUTHORIZER_ACTOR_KEY", "User")
        action = os.environ.get("AGENT_AUTHORIZER_ALLOW_ACTION", "read")

        authorizer = AuthorizerFactory.create_authorizer()
        actor = {"type": actor_type, "id": user_id}
        resource = {"type": resource_type, "id": agent_network}

        async with authorizer as auth:
            is_authorized = await auth.check(actor, action, resource)

        logger.info(
            "OpenFGA check: user=%s network=%s action=%s result=%s",
            user_id, agent_network, action, is_authorized,
        )
        return is_authorized

    except ImportError:
        logger.error("OpenFGA enabled but authorizer not available — denying access. Install neuro-san.")
        return False
    except Exception:
        logger.exception("OpenFGA authorization check failed for user=%s network=%s", user_id, agent_network)
        # Fail CLOSED by default — deny access when authorization service is unavailable
        fail_open = os.environ.get("CRUSE_OPENFGA_FAIL_OPEN", "false").lower() == "true"
        return fail_open


def get_clerk_user_id_for_openfga(clerk_user_id: str) -> str:
    """Map a Clerk user ID to the format expected by OpenFGA.

    By default, the Clerk user ID (e.g. 'user_2abc123') is used directly
    as the OpenFGA actor ID. Override this function if your OpenFGA model
    uses a different identifier format.

    :param clerk_user_id: The Clerk user ID from JWT claims.
    :return: The OpenFGA actor ID.
    """
    return clerk_user_id
