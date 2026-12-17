import os
from typing import Any, AsyncIterator
from urllib.parse import quote

import httpx
import toml
from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

app = FastAPI(title="HERETIC Worker Bay · Architect Adapter", version="1.0.0")
ARCHITECT_BASE_URL = os.getenv("ARCHITECT_BASE_URL", "").rstrip("/")
ARCHITECT_API_TOKEN = os.getenv("ARCHITECT_API_TOKEN", "")
HERETIC_API_KEY = os.getenv("HERETIC_API_KEY", "")
CORS_ORIGINS = [v.strip() for v in os.getenv("CORS_ORIGINS", "").split(",") if v.strip()]
active_config: dict[str, Any] = {}

app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=False,
                   allow_methods=["GET", "POST", "OPTIONS"],
                   allow_headers=["Authorization", "Content-Type"])

class ExecuteRequest(BaseModel):
    arguments: dict[str, Any] = Field(default_factory=dict)

async def require_api_key(authorization: str | None = Header(default=None)):
    if not HERETIC_API_KEY:
        raise HTTPException(status_code=503, detail="Backend not configured: set HERETIC_API_KEY.")
    if authorization != f"Bearer {HERETIC_API_KEY}":
        raise HTTPException(status_code=401, detail="Missing or invalid bearer token.")

def upstream_url(path: str) -> str:
    if not ARCHITECT_BASE_URL:
        raise HTTPException(status_code=503, detail="Set ARCHITECT_BASE_URL to your running Architect Engine URL.")
    return ARCHITECT_BASE_URL + path

def upstream_headers():
    h = {"Accept": "application/json"}
    if ARCHITECT_API_TOKEN:
        h["Authorization"] = f"Bearer {ARCHITECT_API_TOKEN}"
    return h

async def architect_request(method: str, path: str, payload=None):
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(60, connect=10)) as client:
            r = await client.request(method, upstream_url(path), headers=upstream_headers(), json=payload)
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail=f"Architect connection failed: {type(exc).__name__}")
    if r.is_error:
        raise HTTPException(status_code=r.status_code, detail={"architect_error": r.text[:3000]})
    try:
        return r.json()
    except ValueError:
        return {"result": r.text}

@app.get("/")
@app.get("/health")
async def health():
    return {"status":"online","service":"HERETIC Architect adapter",
            "architect_configured":bool(ARCHITECT_BASE_URL),
            "api_key_configured":bool(HERETIC_API_KEY)}

@app.get("/api/architect/projects", dependencies=[Depends(require_api_key)])
async def projects():
    return await architect_request("GET","/api/projects")

@app.get("/api/architect/projects/{project_name}/tasks", dependencies=[Depends(require_api_key)])
async def tasks(project_name: str):
    return await architect_request("GET",f"/api/projects/{quote(project_name,safe='')}/tasks")

@app.post("/api/architect/projects/{project_name}/tasks/{task_name}", dependencies=[Depends(require_api_key)])
async def execute(project_name: str, task_name: str, body: ExecuteRequest):
    path=f"/api/projects/{quote(project_name,safe='')}/tasks/{quote(task_name,safe='')}"
    return await architect_request("POST",path,body.arguments)

@app.get("/api/architect/executions/{execution_id}/events", dependencies=[Depends(require_api_key)])
async def events(execution_id: str):
    url=upstream_url(f"/api/executions/{quote(execution_id,safe='')}/events")
    async def stream() -> AsyncIterator[bytes]:
        try:
            async with httpx.AsyncClient(timeout=None) as client:
                async with client.stream("GET",url,headers={**upstream_headers(),"Accept":"text/event-stream"}) as r:
                    if r.is_error:
                        yield b"event: error\ndata: Architect event stream returned HTTP error\n\n"
                        return
                    async for chunk in r.aiter_bytes():
                        yield chunk
        except httpx.RequestError as exc:
            yield (f"event: error\ndata: stream disconnected ({type(exc).__name__})\n\n").encode()
    return StreamingResponse(stream(),media_type="text/event-stream",
                             headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

@app.post("/api/config/load", dependencies=[Depends(require_api_key)])
async def load_config(file: UploadFile = File(...)):
    global active_config
    if not file.filename or not file.filename.endswith(".toml"):
        raise HTTPException(status_code=400,detail="Only .toml files are accepted.")
    try:
        active_config=toml.loads((await file.read()).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400,detail=f"Invalid TOML: {exc}")
    return {"status":"success","file":file.filename,"keys":list(active_config)}

@app.get("/api/status", dependencies=[Depends(require_api_key)])
async def status():
    return {"connected":True,"architect_configured":bool(ARCHITECT_BASE_URL),
            "config_loaded":bool(active_config),"config_keys":list(active_config)}
