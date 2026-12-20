# Heretic Worker Bay backend

This FastAPI service provides a shared Worker Bay API for your hosted projects: `GET /health`, `GET /api/tools`, `POST/GET/DELETE /api/tasks`, and an authenticated OpenAI-compatible `POST /v1/chat/completions` proxy. Chat requests go only to the provider configured in Render; provider credentials are not sent to browser pages. The chat proxy supports text and streaming responses but does not execute model-generated code or forward browser-supplied tools.

The task API is limited to the built-in Fibonacci script, prime finder, Snake and CSS cube templates, and a report of tools actually registered here. It never runs submitted shell commands or arbitrary code. Unsupported task descriptions are rejected. This is not a native Obliteraus integration: use it with an OpenAI-compatible Obliteraus endpoint if one exists, or provide Obliteraus API documentation to add a provider-specific adapter.

## Deploy to Render

1. Push this repository to GitHub and create a Render **Blueprint** from it (the root `render.yaml` defines the service).
2. In Render, set `ARTEX_API_KEY` to a new, strong secret, and set `ALLOWED_ORIGINS` to a comma-separated list of exact HTTPS origins for your project pages, such as `https://site-one.netlify.app,https://site-two.netlify.app` (no paths or trailing slashes).
3. Configure the model provider in Render with:
   - `LLM_BASE_URL`: the provider's OpenAI-compatible API base, such as `https://api.openai.com/v1` (do not append `/chat/completions`).
   - `LLM_API_KEY`: a secret API key issued by that model provider. Keep it only in Render, not in frontend HTML.
   - `LLM_MODEL`: a model identifier supported by that provider.
4. Deploy and use the service URL, for example `https://heretic-worker-bay.onrender.com`.
5. In your OpenAI-compatible frontend, set the endpoint to `https://your-service.onrender.com/v1/chat/completions` and enter the same `ARTEX_API_KEY` as its bearer key. The frontend's model selection is ignored; the configured Render `LLM_MODEL` is used.

Do not put either API key in frontend source or share it publicly. `/health` and `/api/tools` are public; task and chat endpoints require the `ARTEX_API_KEY` bearer key. Free Render services may take time to wake up after inactivity. The project-specific CORS list is required for browser access; never replace it with a wildcard.

## Local development

```sh
cd backend
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export ARTEX_API_KEY='replace-with-a-local-secret'
export ALLOWED_ORIGINS='http://localhost:8000,http://127.0.0.1:8000'
export LLM_BASE_URL='https://api.openai.com/v1'
export LLM_API_KEY='replace-with-a-provider-issued-secret'
export LLM_MODEL='gpt-4o-mini'
uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

OpenAPI docs are available at `/docs`. The chat proxy accepts only system, user, and assistant text messages with bounded input sizes. It ignores tools supplied by clients and forwards requests only to the single server-configured provider URL. The task API uses an in-memory result store, so task history is cleared when the service restarts and old results are evicted after 500 tasks.
