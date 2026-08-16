import json
import os

import pytest
from fastapi.testclient import TestClient

from lecturepipe.web import server


class _SyncThread:
    """Runs the target synchronously instead of on a real background thread,
    so tests don't need to sleep/poll for background work to finish."""

    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self._target = target
        self._args = args
        self._kwargs = kwargs or {}

    def start(self):
        self._target(*self._args, **self._kwargs)


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(server, "RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setattr(server.threading, "Thread", _SyncThread)
    server._auth_job["status"] = "idle"
    server._auth_job["error"] = None
    return tmp_path


@pytest.fixture
def client():
    return TestClient(server.app)


def test_health(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_get_run_not_found(client):
    resp = client.get("/api/runs/does-not-exist")
    assert resp.status_code == 404


def test_list_runs_empty(client):
    resp = client.get("/api/runs")
    assert resp.status_code == 200
    assert resp.json() == []


def test_create_run_writes_manifest_via_fake_pipeline(client, monkeypatch, isolate):
    def fake_run_pipeline(url, out_dir, config, resume_run_id=None):
        run_dir = os.path.join(out_dir, resume_run_id)
        os.makedirs(run_dir, exist_ok=True)
        manifest = {"stages": {
            "acquisition": {"status": "done", "error": None},
            "audio": {"status": "running", "error": None},
        }}
        with open(os.path.join(run_dir, "manifest.json"), "w") as f:
            json.dump(manifest, f)
        return os.path.join(run_dir, "notes.md")

    monkeypatch.setattr(server, "_run_pipeline", fake_run_pipeline)
    monkeypatch.setattr(server, "load_config", lambda: object())

    resp = client.post("/api/runs", json={"url": "https://panopto.example.com/x"})
    assert resp.status_code == 200
    run_id = resp.json()["run_id"]
    assert len(run_id) == 8

    run_resp = client.get(f"/api/runs/{run_id}")
    assert run_resp.status_code == 200
    assert run_resp.json()["status"] == "running"  # only one of five stages done


def test_get_notes_rewrites_keyframe_paths_to_api_urls(client, isolate):
    run_id = "abc123"
    run_dir = isolate / "runs" / run_id
    keyframes_dir = run_dir / "keyframes"
    keyframes_dir.mkdir(parents=True)
    (keyframes_dir / "1.00.png").write_bytes(b"fake-png")

    manifest = {"stages": {"synthesis": {"status": "done", "error": None}}}
    (run_dir / "manifest.json").write_text(json.dumps(manifest))

    kf_path = str(keyframes_dir / "1.00.png")
    (run_dir / "notes.md").write_text(f"# Lecture Notes\n\n## Intro\n\n![]({kf_path})\n")

    resp = client.get(f"/api/runs/{run_id}/notes")
    assert resp.status_code == 200
    content = resp.json()["content"]
    assert f"![](/api/runs/{run_id}/keyframes/1.00.png)" in content
    assert kf_path not in content


def test_get_notes_not_ready_returns_404(client, isolate):
    run_id = "abc123"
    run_dir = isolate / "runs" / run_id
    run_dir.mkdir(parents=True)
    (run_dir / "manifest.json").write_text(json.dumps({"stages": {}}))

    resp = client.get(f"/api/runs/{run_id}/notes")
    assert resp.status_code == 404


def test_download_notes(client, isolate):
    run_id = "abc123"
    run_dir = isolate / "runs" / run_id
    run_dir.mkdir(parents=True)
    (run_dir / "manifest.json").write_text(json.dumps({"stages": {}}))
    (run_dir / "notes.md").write_text("# Lecture Notes\n\ncontent")

    resp = client.get(f"/api/runs/{run_id}/notes/download")
    assert resp.status_code == 200
    assert resp.text == "# Lecture Notes\n\ncontent"


def test_get_keyframe_serves_file(client, isolate):
    run_id = "abc123"
    keyframes_dir = isolate / "runs" / run_id / "keyframes"
    keyframes_dir.mkdir(parents=True)
    (keyframes_dir / "2.50.png").write_bytes(b"fake-png-bytes")

    resp = client.get(f"/api/runs/{run_id}/keyframes/2.50.png")
    assert resp.status_code == 200
    assert resp.content == b"fake-png-bytes"


def test_get_keyframe_missing_returns_404(client, isolate):
    resp = client.get("/api/runs/nope/keyframes/1.00.png")
    assert resp.status_code == 404


def test_get_keyframe_rejects_path_traversal(client, isolate):
    run_id = "abc123"
    keyframes_dir = isolate / "runs" / run_id / "keyframes"
    keyframes_dir.mkdir(parents=True)

    secret = isolate / "secret.txt"
    secret.write_text("do not serve me")

    resp = client.get(f"/api/runs/{run_id}/keyframes/..%2F..%2Fsecret.txt")
    assert resp.status_code == 404


def test_config_get_and_post_roundtrip(client, isolate):
    resp = client.post("/api/config", json={"LLM_API_KEY": "sk-test-123", "PANOPTO_BASE_URL": "https://school.panopto.com"})
    assert resp.status_code == 200
    assert resp.json()["LLM_API_KEY"] == "sk-test-123"

    resp = client.get("/api/config")
    assert resp.json()["LLM_API_KEY"] == "sk-test-123"
    assert resp.json()["PANOPTO_BASE_URL"] == "https://school.panopto.com"

    env_file = isolate / ".env"
    assert env_file.exists()
    assert "LLM_API_KEY=sk-test-123" in env_file.read_text()


def test_auth_refresh_starts_job_and_status_reports_done(client, monkeypatch):
    monkeypatch.setattr(server, "load_config", lambda: type("C", (), {"panopto_base_url": "x", "cookies_path": "cookies.txt"})())
    monkeypatch.setattr(server, "refresh_cookies", lambda login_url, cookies_out_path: cookies_out_path)

    resp = client.post("/api/auth/refresh")
    assert resp.status_code == 200

    status = client.get("/api/auth/status").json()
    assert status["status"] == "done"


def test_auth_refresh_job_reports_error(client, monkeypatch):
    monkeypatch.setattr(server, "load_config", lambda: type("C", (), {"panopto_base_url": "x", "cookies_path": "cookies.txt"})())

    def fake_refresh(login_url, cookies_out_path):
        raise TimeoutError("did not reach a Panopto page within 300s")

    monkeypatch.setattr(server, "refresh_cookies", fake_refresh)

    client.post("/api/auth/refresh")
    status = client.get("/api/auth/status").json()
    assert status["status"] == "error"
    assert "did not reach" in status["error"]


def test_chat_calls_llm_client_with_notes_and_selection(client, monkeypatch, isolate):
    run_id = "abc123"
    run_dir = isolate / "runs" / run_id
    run_dir.mkdir(parents=True)
    (run_dir / "notes.md").write_text("# Lecture Notes\n\nSome content about photosynthesis.")

    captured = {}

    class _FakeLLMClient:
        def complete(self, messages):
            captured["messages"] = messages
            return "Photosynthesis converts light into chemical energy."

    monkeypatch.setattr(server, "load_config", lambda: object())
    monkeypatch.setattr(server, "get_llm_client", lambda config: _FakeLLMClient())

    resp = client.post("/api/chat", json={
        "run_id": run_id,
        "message": "What is this about?",
        "history": [],
        "selection": "photosynthesis",
    })
    assert resp.status_code == 200
    assert resp.json()["reply"] == "Photosynthesis converts light into chemical energy."

    sent = captured["messages"]
    assert "Some content about photosynthesis" in sent[0]["content"]
    assert "photosynthesis" in sent[0]["content"]
    assert sent[-1] == {"role": "user", "content": "What is this about?"}


def test_chat_notes_not_ready_returns_404(client, isolate):
    resp = client.post("/api/chat", json={"run_id": "nope", "message": "hi", "history": []})
    assert resp.status_code == 404
