# Heretic Worker Bay backend

This FastAPI service implements the Worker Bay contract: `GET /health`, `GET /api/tools`, and `POST/GET/DELETE /api/tasks`. Tasks are limited to the built-in Fibonacci script, prime finder, Snake and CSS cube templates, and a report of tools actually registered here. It never runs submitted shell commands or arbitrary code. Unsupported task descriptions are rejected.

## Deploy to Render

1. Push this repository to GitHub and create a Render **Blueprint** from it (the root `render.yaml` defines the service).
2. In Render, set `ARTEX_API_KEY` to a new, strong secret and `ALLOWED_ORIGINS` to the exact HTTPS origin serving `Black.html`, such as `https://your-site.netlify.app` (no trailing slash).
3. Deploy and copy the service URL, for example `https://heretic-worker-bay.onrender.com`.
4. In Worker Bay, use that HTTPS URL as the backend base URL and enter the same API key. Leave the reconnect interval as desired, then select **Reconnect now**.

Do not put the API key in frontend source or share it publicly. `/health` and `/api/tools` are public; task submission, polling, and cancellation require the bearer key. Free Render services may take time to wake up after inactivity.

## Local development

```sh
cd backend
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export ARTEX_API_KEY='replace-with-a-local-secret'
export ALLOWED_ORIGINS='http://localhost:8000,http://127.0.0.1:8000'
uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

OpenAPI docs are available at `/docs`. The task API uses an in-memory result store, so task history is cleared when the service restarts and old results are evicted after 500 tasks.
