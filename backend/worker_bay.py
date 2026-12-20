import os
import re
import secrets
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

router = APIRouter()
_tasks: dict[str, dict[str, Any]] = {}
_tasks_lock = threading.Lock()
_MAX_TASKS = 500

TOOLS = [
    {"id": "fibonacci_script", "name": "Fibonacci Python script", "description": "Returns a Python script that prints Fibonacci numbers up to 100 and writes fibonacci.txt."},
    {"id": "primes", "name": "Prime number finder", "description": "Calculates prime numbers up to a requested limit (maximum 100,000)."},
    {"id": "snake_game", "name": "Snake game template", "description": "Returns a self-contained HTML5 Canvas Snake game; does not execute it."},
    {"id": "cube", "name": "3D cube template", "description": "Returns a self-contained rotating CSS cube demo; does not execute it."},
    {"id": "registered_tool_audit", "name": "Registered-tool audit", "description": "Reports the tools actually registered by this backend; does not claim external tools are present."},
]


class TaskRequest(BaseModel):
    task: str = Field(min_length=1, max_length=4000)
    source: str = Field(default="heretic-worker-bay", max_length=100)
    requested_tools: list[str] = Field(default_factory=list, max_length=50)


def _authorize(authorization: str | None) -> None:
    expected = os.getenv("ARTEX_API_KEY", "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="Backend task API is disabled until ARTEX_API_KEY is configured.")
    supplied = authorization.removeprefix("Bearer ").strip() if authorization else ""
    if not supplied or not secrets.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="A valid bearer API key is required.")


def _limit_from_task(task: str, default: int = 100) -> int:
    numbers = re.findall(r"\d+", task)
    if not numbers:
        return default
    value = int(numbers[-1])
    if value > 100_000:
        raise HTTPException(status_code=422, detail="Numeric limits are capped at 100,000.")
    return value


def _run_allowlisted_task(task: str) -> str:
    normalized = task.lower()
    if "obliteraus" in normalized or "obliter(a|e)us" in normalized or "audit" in normalized:
        return "Registered tools:\n" + "\n".join(f"- {tool['name']}: {tool['description']}" for tool in TOOLS) + "\nNo Obliteraus/combat/simulation tools are registered in this backend."

    if "snake" in normalized:
        return '''<!doctype html>
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Snake</title>
<style>body{background:#071009;color:#39f477;font:16px monospace;text-align:center}canvas{background:#020502;border:1px solid #39f477;max-width:95vw}button{padding:10px}</style>
<h1>Snake · <span id="score">0</span></h1><canvas id="game" width="400" height="400"></canvas><p>Arrow keys or swipe to move · tap to restart</p>
<script>
const c=document.querySelector('#game'),x=c.getContext('2d'),n=20;let s=[{x:10,y:10}],d={x:1,y:0},f={x:15,y:10},score=0,dead=false;
function turn(k){const m={ArrowUp:{x:0,y:-1},ArrowDown:{x:0,y:1},ArrowLeft:{x:-1,y:0},ArrowRight:{x:1,y:0}}[k];if(m&&m.x!==-d.x&&m.y!==-d.y)d=m}onkeydown=e=>turn(e.key);let sx,sy;c.ontouchstart=e=>{sx=e.touches[0].clientX;sy=e.touches[0].clientY};c.ontouchend=e=>{let dx=e.changedTouches[0].clientX-sx,dy=e.changedTouches[0].clientY-sy;turn(Math.abs(dx)>Math.abs(dy)?(dx>0?'ArrowRight':'ArrowLeft'):(dy>0?'ArrowDown':'ArrowUp'))};
function tick(){if(dead)return;let h={x:(s[0].x+d.x+20)%20,y:(s[0].y+d.y+20)%20};if(s.some(p=>p.x===h.x&&p.y===h.y)){dead=true;x.fillStyle='#ff6666';x.fillText('Game over · tap to restart',70,200);return}s.unshift(h);if(h.x===f.x&&h.y===f.y){score++;document.querySelector('#score').textContent=score;f={x:Math.random()*20|0,y:Math.random()*20|0}}else s.pop();x.clearRect(0,0,400,400);x.fillStyle='#39f477';s.forEach(p=>x.fillRect(p.x*n,p.y*n,n-1,n-1));x.fillStyle='#ff6666';x.fillRect(f.x*n,f.y*n,n-1,n-1);setTimeout(tick,120)}c.onclick=()=>{if(dead)location.reload()};tick();</script>'''

    if "cube" in normalized or "3d" in normalized:
        return '''<!doctype html>
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Rotating cube</title>
<style>body{margin:0;height:100vh;display:grid;place-items:center;background:#050805;color:#39f477;font:16px monospace;perspective:700px}.cube{width:140px;height:140px;position:relative;transform-style:preserve-3d;animation:spin 6s linear infinite}.face{position:absolute;width:140px;height:140px;border:2px solid #39f477;background:#39f47718;display:grid;place-items:center;font-size:28px}.front{transform:translateZ(70px)}.back{transform:rotateY(180deg) translateZ(70px)}.right{transform:rotateY(90deg) translateZ(70px)}.left{transform:rotateY(-90deg) translateZ(70px)}.top{transform:rotateX(90deg) translateZ(70px)}.bottom{transform:rotateX(-90deg) translateZ(70px)}@keyframes spin{to{transform:rotateX(360deg) rotateY(360deg)}}</style>
<div class="cube"><div class="face front">1</div><div class="face back">2</div><div class="face right">3</div><div class="face left">4</div><div class="face top">5</div><div class="face bottom">6</div></div>'''

    if "fibonacci" in normalized:
        return '''from pathlib import Path

limit = 100
sequence = []
a, b = 0, 1
while a <= limit:
    sequence.append(a)
    a, b = b, a + b

print(*sequence)
Path("fibonacci.txt").write_text(" ".join(map(str, sequence)) + "\\n")
'''

    if "prime" in normalized:
        limit = _limit_from_task(task)
        primes = []
        for candidate in range(2, limit + 1):
            if all(candidate % divisor for divisor in range(2, int(candidate ** 0.5) + 1)):
                primes.append(candidate)
        return f"Prime numbers from 1 to {limit}:\n" + ", ".join(map(str, primes))

    raise HTTPException(status_code=422, detail="Unsupported task. Choose Fibonacci script, primes (up to 100,000), Snake game, 3D cube, or registered-tool audit.")


@router.get("/health")
def worker_bay_health() -> dict[str, str]:
    return {"status": "healthy", "service": "Heretic Worker Bay"}


@router.get("/api/tools")
def list_tools() -> dict[str, list[dict[str, str]]]:
    return {"tools": TOOLS}


@router.post("/api/tasks")
def create_task(request: TaskRequest, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    _authorize(authorization)
    output = _run_allowlisted_task(request.task)
    task_id = str(uuid.uuid4())
    result = {
        "task_id": task_id,
        "status": "completed",
        "output": output,
        "source": request.source,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    with _tasks_lock:
        _tasks[task_id] = result
        while len(_tasks) > _MAX_TASKS:
            _tasks.pop(next(iter(_tasks)))
    return result


@router.get("/api/tasks/{task_id}")
def get_task(task_id: str, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    _authorize(authorization)
    with _tasks_lock:
        result = _tasks.get(task_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Task not found or expired.")
    return result


@router.delete("/api/tasks/{task_id}")
def cancel_task(task_id: str, authorization: str | None = Header(default=None)) -> dict[str, str]:
    _authorize(authorization)
    with _tasks_lock:
        result = _tasks.get(task_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Task not found or expired.")
    raise HTTPException(status_code=409, detail="Tasks run immediately and cannot be cancelled after completion.")
