import os
from typing import Literal
from urllib.parse import urlsplit

import httpx
import toml
from fastapi import FastAPI, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from worker_bay import _authorize, router as worker_bay_router

app = FastAPI(title="Heretic AI Backend")

allowed_origins = {
    origin.strip().rstrip("/")
    for origin in [
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "https://tangerine-paprenjak-7eac0b.netlify.app",
        *os.getenv("ALLOWED_ORIGINS", "").split(","),
    ]
    if origin.strip()
}
app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(allowed_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(worker_bay_router)

active_config = {}


class ChatRequest(BaseModel):
    message: str
    stream: bool = False


class CompletionMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(max_length=20_000)


class ChatCompletionRequest(BaseModel):
    messages: list[CompletionMessage] = Field(min_length=1, max_length=32)
    temperature: float = Field(default=1.0, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=1, le=8192)
    stream: bool = False


def _provider_settings() -> tuple[str, str, str]:
    base_url = os.getenv("LLM_BASE_URL", "").strip().rstrip("/")
    api_key = os.getenv("LLM_API_KEY", "").strip()
    model = os.getenv("LLM_MODEL", "").strip()
    if not base_url or not api_key or not model:
        raise HTTPException(
            status_code=503,
            detail="AI provider is not configured. Set LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL in Render.",
        )

    parsed = urlsplit(base_url)
    local_http = parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    if (
        (parsed.scheme != "https" and not local_http)
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise HTTPException(
            status_code=503,
            detail="LLM_BASE_URL must be an HTTPS OpenAI-compatible API base URL.",
        )
    return f"{base_url}/chat/completions", api_key, model


def _new_upstream_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=httpx.Timeout(90, connect=10), follow_redirects=False)


@app.post("/v1/chat/completions")
async def chat_completions(
    request: ChatCompletionRequest,
    authorization: str | None = Header(default=None),
):
    _authorize(authorization)
    provider_url, provider_key, model = _provider_settings()
    payload = {
        "model": model,
        "messages": [message.model_dump() for message in request.messages],
        "temperature": request.temperature,
        "stream": request.stream,
    }
    if request.max_tokens is not None:
        payload["max_tokens"] = request.max_tokens

    client = _new_upstream_client()
    try:
        upstream_request = client.build_request(
            "POST",
            provider_url,
            headers={"Authorization": f"Bearer {provider_key}", "Content-Type": "application/json"},
            json=payload,
        )
        upstream = await client.send(upstream_request, stream=request.stream)
    except httpx.RequestError as exc:
        await client.aclose()
        raise HTTPException(status_code=502, detail="Could not reach the configured AI provider.") from exc

    if not upstream.is_success:
        status_code = upstream.status_code
        await upstream.aclose()
        await client.aclose()
        detail = (
            "The configured AI provider rejected its server-side API key."
            if status_code in (401, 403)
            else f"The configured AI provider returned HTTP {status_code}."
        )
        raise HTTPException(status_code=502, detail=detail)

    if not request.stream:
        content = upstream.content
        await upstream.aclose()
        await client.aclose()
        return Response(content=content, media_type="application/json")

    async def stream_response():
        try:
            async for chunk in upstream.aiter_raw():
                yield chunk
        finally:
            await upstream.aclose()
            await client.aclose()

    return StreamingResponse(
        stream_response(),
        media_type=upstream.headers.get("content-type", "text/event-stream"),
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/")
def health():
    return {"status": "online", "engine": "Heretic AI v1.0", "mode": "production"}


@app.post("/api/chat")
async def chat(request: ChatRequest):
    user_message = request.message.strip()
    if not user_message:
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    modifier = active_config.get("style", {}).get("modifier", "Direct and thorough")
    response = f"[Heretic]: Processing '{user_message[:40]}...' with modifier: {modifier}"
    return {"response": response}


@app.post("/api/config/load")
async def load_config(file: UploadFile):
    global active_config
    if not file.filename or not file.filename.endswith(".toml"):
        raise HTTPException(status_code=400, detail="Only .toml files allowed")
    try:
        content = await file.read()
        parsed = toml.loads(content.decode("utf-8"))
        active_config = parsed
        return {"status": "success", "file": file.filename, "keys": list(parsed.keys())}
    except (UnicodeDecodeError, toml.TomlDecodeError) as exc:
        raise HTTPException(status_code=400, detail=f"Parse error: {exc}") from exc


@app.get("/api/status")
def status():
    return {
        "connected": True,
        "config_loaded": bool(active_config),
        "config_keys": list(active_config.keys()) if active_config else [],
    }


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
