# HERETIC Architect bridge

This FastAPI service proxies the browser UI to a separately running Architect Engine. It is not the Architect Engine and does not provide an LLM.

Deploy as a Python web service with root directory `backend`, build command `pip install -r requirements.txt`, start command `uvicorn app:app --host 0.0.0.0 --port $PORT`.

Set environment variables in the hosting dashboard:
- `HERETIC_API_KEY`: strong random key required for browser API calls.
- `ARCHITECT_BASE_URL`: URL of a separately running Architect Engine.
- `ARCHITECT_API_TOKEN`: optional upstream bearer token.
- `CORS_ORIGINS`: exact comma-separated frontend origins.

Do not commit secrets or embed them in HTML. The adapter fails closed when HERETIC_API_KEY is missing.

Authenticated routes (Authorization: Bearer <key>):
- GET /api/architect/projects
- GET /api/architect/projects/{project}/tasks
- POST /api/architect/projects/{project}/tasks/{task}, JSON body {"arguments":{}}
- GET /api/architect/executions/{id}/events (SSE)
- GET /api/status
- POST /api/config/load (TOML upload)

These proxy Architect's documented REST routes. Task argument schemas are plugin-specific; natural-language text is not magically translated into task calls. Keep both services HTTPS and private to your authorised lab where possible. Set exact CORS origins and use upstream auth if available.

Important: hosting this adapter does not deploy Architect. The Architect Engine must already be running and ARCHITECT_BASE_URL must point to it.
