import os

import toml
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from worker_bay import router as worker_bay_router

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
