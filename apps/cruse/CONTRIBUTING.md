# Contributing to CRUSE

Thank you for your interest in contributing to CRUSE (Context Reactive User Experience)! This guide covers everything you need to get started.

## Project Structure

```
apps/cruse/
├── backend/                # FastAPI + WebSocket server
│   ├── main.py             # App entry point, REST + WS endpoints
│   ├── session_manager.py  # Multi-session management with eager init
│   ├── streaming_bridge.py # Bridges sync agent calls to async WebSocket
│   ├── response_parser.py  # Parses say:/gui: response blocks
│   ├── theme_service.py    # Maps HOCON metadata to background themes
│   ├── models.py           # Pydantic models and event types
│   ├── session_store.py    # Session timeout cleanup (30-min TTL)
│   ├── log_capture.py      # Ring buffer for server log streaming
│   └── debug_message_processor.py  # Inter-agent trace capture
├── frontend/               # Next.js 14 + MUI 5 + TypeScript
│   └── src/
│       ├── app/            # Next.js app router pages
│       ├── components/     # React components
│       ├── hooks/          # Custom hooks (useWebSocket, useSessionPersistence)
│       ├── store/          # Zustand state management
│       └── types/          # TypeScript type definitions
└── docker-compose.yml      # Local development with Docker
```

## Development Setup

### Prerequisites
- Node.js >= 20.0.0
- Python >= 3.12
- npm >= 10.0.0

### Backend
```bash
# From the repository root
pip install -r requirements.txt
uvicorn apps.cruse.backend.main:app --host 0.0.0.0 --port 5001 --reload
```

### Frontend
```bash
cd apps/cruse/frontend
npm install
npm run dev    # Starts on http://localhost:3000
```

## Architecture Conventions

### State Management
- **Single Zustand store** at `store/cruseStore.ts` — no Redux, no React Context for app state
- Flat state with domain-organized sections (session, chat, widget, theme, connection, debug)
- All state mutations happen through store actions

### Styling
- **MUI `sx` prop** for all component styling — no CSS modules, no Tailwind
- Use MUI theme tokens (`primary.main`, `background.paper`) instead of hardcoded colors
- Use MUI responsive breakpoints: `{ xs: ..., sm: ..., md: ..., lg: ... }`

### WebSocket Protocol
- Client sends: `{"text": "...", "form_data": {...}}`
- Server emits: `{"type": "<event_type>", "data": <payload>}`
- Event types: `chat_token`, `chat_complete`, `widget_schema`, `theme`, `agent_activity`, `agent_trace`, `server_log`, `done`, `error`

### Agent Response Format
- `say:` blocks contain text messages
- `gui:` blocks contain JSON Schema for dynamic forms or HTML for legacy widgets
- Response parser handles malformed JSON with repair heuristics

### Components
- Functional components with hooks only (no class components except ErrorBoundary)
- Framer Motion for animations
- RJSF (React JSON Schema Form) for dynamic widget forms

## Code Style

### Frontend
- TypeScript strict mode enabled
- ESLint with Next.js configuration
- `npm run lint` before committing

### Backend
- Ruff formatter and linter (119 char line length)
- Google-style docstrings
- Type hints on all function signatures

## Pull Request Guidelines

1. Create a feature branch from `main`
2. Keep PRs focused — one issue per PR
3. Include a clear description of the change
4. Ensure `npm run build` passes (frontend)
5. Ensure `ruff check .` passes (backend)
6. Update tests if behavior changes

## Labeling

- `bug` — Something isn't working
- `enhancement` — New feature or improvement
- `good first issue` — Good for newcomers
- `security` — Security-related changes
