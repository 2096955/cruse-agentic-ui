# Environment Variables Best Practices

## Current Environment Variable Usage

The project uses environment variables for LLM provider credentials, service
configuration, and runtime tuning. See `.env.example` at the repository root
for the full catalogue. Key categories include:

| Category | Example variables |
|---|---|
| Neuro SAN server | `NEURO_SAN_SERVER_HOST`, `NEURO_SAN_SERVER_CONNECTION`, `NEURO_SAN_SERVER_HTTP_PORT` |
| LLM API keys | `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY`, `AWS_ACCESS_KEY_ID` |
| Azure OpenAI | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_DEPLOYMENT_NAME` |
| Agent runtime | `AGENT_MANIFEST_FILE`, `AGENT_TOOL_PATH`, `THINKING_FILE` |
| CRUSE database | `CRUSE_DATABASE_URL` (defaults to SQLite for local development) |
| Observability | `PHOENIX_ENABLED`, `PHOENIX_HOST`, `PHOENIX_PORT`, `LOGBRIDGE_ENABLED` |

## Recommended Naming Conventions

- **Prefix CRUSE-specific variables with `CRUSE_`** to avoid collisions with
  Neuro SAN or third-party variables. Examples: `CRUSE_DATABASE_URL`,
  `CRUSE_SESSION_TIMEOUT`, `CRUSE_RATE_LIMIT_MAX`.
- Use `SCREAMING_SNAKE_CASE` consistently.
- Group related variables with a shared prefix (e.g., `SERVICENOW_*`,
  `AGENTFORCE_*`).

## Secret Management

### Local development
- Store secrets in a `.env` file that is listed in `.gitignore`.
- Never commit `.env` files containing real credentials.

### Production deployments
- Use a dedicated secrets manager such as **HashiCorp Vault**,
  **AWS Secrets Manager**, **Azure Key Vault**, or **GCP Secret Manager**.
- Inject secrets at deploy time via environment variables or mounted files,
  never bake them into container images.
- Rotate credentials on a regular cadence and audit access logs.

### BYOK (Bring Your Own Key) keys
- User-provided API keys are stored encrypted in the database
  (`api_keys` table). The encryption key itself should be managed through
  a secrets manager, not hard-coded.

## Startup Validation Pattern

Validate required environment variables at application startup and fail fast
with a clear error message when critical values are missing. This prevents
confusing runtime errors minutes after boot.

```python
import os
import sys

REQUIRED_VARS = [
    "OPENAI_API_KEY",   # At least one LLM key is required
]

def validate_env():
    """Fail fast if required environment variables are missing."""
    missing = [v for v in REQUIRED_VARS if not os.environ.get(v)]
    if missing:
        print(
            f"FATAL: Missing required environment variables: {', '.join(missing)}. "
            "See .env.example for reference.",
            file=sys.stderr,
        )
        sys.exit(1)
```

Call `validate_env()` at the top of your startup sequence (before expensive
initialisation) so operators see the error immediately.
