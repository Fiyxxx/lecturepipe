import os
import re
import threading
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from lecturepipe.acquisition.cookie_helper import refresh_cookies
from lecturepipe.config import ConfigError, load_config
from lecturepipe.pipeline import PipelineError, make_run_paths
from lecturepipe.pipeline import run_pipeline as _run_pipeline
from lecturepipe.synthesis.llm_client import get_llm_client
from lecturepipe.web.config_store import read_settings, write_settings

RUNS_DIR = "runs"
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")

app = FastAPI()

_auth_job = {"status": "idle", "error": None}


class RunRequest(BaseModel):
    url: str


class ConfigUpdate(BaseModel):
    LLM_PROVIDER: str | None = None
    LLM_API_KEY: str | None = None
    LLM_MODEL: str | None = None
    WHISPER_PROVIDER: str | None = None
    WHISPER_API_KEY: str | None = None
    PANOPTO_BASE_URL: str | None = None
    COOKIES_PATH: str | None = None
    DIRTY_THRESHOLD: str | None = None
    SETTLE_THRESHOLD: str | None = None
    SETTLE_FRAMES: str | None = None
    SAMPLE_INTERVAL_S: str | None = None
    DIRTY_TIMEOUT_S: str | None = None
    PIP_MASK_ROI: str | None = None


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    run_id: str
    message: str
    history: list[ChatMessage] = []
    selection: str | None = None


def _overall_status(manifest: dict) -> str:
    stages = manifest.get("stages", {})
    if any(s["status"] == "failed" for s in stages.values()):
        return "failed"
    if all(s["status"] == "done" for s in stages.values()):
        return "complete"
    return "running"


def _load_manifest_for(run_id: str) -> dict:
    import json

    paths = make_run_paths(RUNS_DIR, run_id)
    if not os.path.exists(paths.manifest_path):
        raise HTTPException(status_code=404, detail="run not found")
    with open(paths.manifest_path) as f:
        return json.load(f)


def _run_in_background(url: str, run_id: str) -> None:
    try:
        config = load_config()
        _run_pipeline(url, RUNS_DIR, config, resume_run_id=run_id)
    except (PipelineError, ConfigError):
        pass


@app.post("/api/runs")
def create_run(req: RunRequest):
    run_id = uuid.uuid4().hex[:8]
    thread = threading.Thread(target=_run_in_background, args=(req.url, run_id), daemon=True)
    thread.start()
    return {"run_id": run_id}


@app.get("/api/runs")
def list_runs():
    if not os.path.isdir(RUNS_DIR):
        return []
    entries = []
    for run_id in sorted(os.listdir(RUNS_DIR), reverse=True):
        paths = make_run_paths(RUNS_DIR, run_id)
        if not os.path.exists(paths.manifest_path):
            continue
        manifest = _load_manifest_for(run_id)
        entries.append({
            "run_id": run_id,
            "status": _overall_status(manifest),
            "has_notes": os.path.exists(paths.notes_path),
        })
    return entries


@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    manifest = _load_manifest_for(run_id)
    return {"run_id": run_id, "status": _overall_status(manifest), "stages": manifest.get("stages", {})}


@app.get("/api/runs/{run_id}/notes")
def get_notes(run_id: str):
    paths = make_run_paths(RUNS_DIR, run_id)
    if not os.path.exists(paths.notes_path):
        raise HTTPException(status_code=404, detail="notes not ready")
    with open(paths.notes_path) as f:
        content = f.read()

    # Rewrite disk-relative keyframe image paths to servable API URLs.
    prefix = paths.keyframes_dir.replace(os.sep, "/")

    def _rewrite(match):
        path = match.group(1).replace(os.sep, "/")
        if path.startswith(prefix + "/"):
            filename = path[len(prefix) + 1:]
            return f"![](/api/runs/{run_id}/keyframes/{filename})"
        return match.group(0)

    content = re.sub(r"!\[\]\(([^)]+)\)", _rewrite, content)
    return {"run_id": run_id, "content": content}


@app.get("/api/runs/{run_id}/notes/download")
def download_notes(run_id: str):
    paths = make_run_paths(RUNS_DIR, run_id)
    if not os.path.exists(paths.notes_path):
        raise HTTPException(status_code=404, detail="notes not ready")
    return FileResponse(paths.notes_path, media_type="text/markdown", filename=f"lecture-notes-{run_id}.md")


@app.get("/api/runs/{run_id}/keyframes/{filename}")
def get_keyframe(run_id: str, filename: str):
    paths = make_run_paths(RUNS_DIR, run_id)
    safe_name = os.path.basename(filename)
    file_path = os.path.join(paths.keyframes_dir, safe_name)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="keyframe not found")
    return FileResponse(file_path, media_type="image/png")


@app.get("/api/config")
def get_config():
    return read_settings()


@app.post("/api/config")
def update_config(update: ConfigUpdate):
    updates = {k: v for k, v in update.model_dump().items() if v is not None}
    write_settings(updates)
    return read_settings()


@app.post("/api/auth/refresh")
def start_auth_refresh():
    if _auth_job["status"] == "running":
        return _auth_job

    def _job():
        _auth_job["status"] = "running"
        _auth_job["error"] = None
        try:
            config = load_config()
            refresh_cookies(config.panopto_base_url, config.cookies_path)
            _auth_job["status"] = "done"
        except Exception as e:
            _auth_job["status"] = "error"
            _auth_job["error"] = str(e)

    threading.Thread(target=_job, daemon=True).start()
    return _auth_job


@app.get("/api/auth/status")
def auth_status():
    return _auth_job


@app.post("/api/chat")
def chat(req: ChatRequest):
    paths = make_run_paths(RUNS_DIR, req.run_id)
    if not os.path.exists(paths.notes_path):
        raise HTTPException(status_code=404, detail="notes not ready")
    with open(paths.notes_path) as f:
        notes_content = f.read()

    try:
        config = load_config()
        llm_client = get_llm_client(config)
    except ConfigError as e:
        raise HTTPException(status_code=400, detail=str(e))

    context = f"You are answering questions about the following lecture notes:\n\n{notes_content}"
    if req.selection:
        context += f"\n\nThe user has highlighted this passage:\n\n{req.selection}"

    messages = [{"role": "user", "content": context}]
    messages.append({"role": "assistant", "content": "Understood — ask your question about these notes."})
    for m in req.history:
        messages.append({"role": m.role, "content": m.content})
    messages.append({"role": "user", "content": req.message})

    reply = llm_client.complete(messages)
    return {"reply": reply}


@app.get("/api/health")
def health():
    return {"status": "ok"}


app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
