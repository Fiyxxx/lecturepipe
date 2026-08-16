# tests/test_pipeline.py
import json

import pytest

from lecturepipe import pipeline
from lecturepipe.config import Config
from lecturepipe.pipeline import PipelineError, make_run_paths, run_pipeline


def _cfg(**overrides):
    base = dict(
        llm_provider="anthropic", llm_api_key="x", llm_model="x",
        whisper_provider="openai", whisper_api_key="x",
        cookies_path="cookies.txt", panopto_base_url="",
        pip_mask_roi=None, dirty_threshold=10, settle_threshold=3,
        settle_frames=3, sample_interval_s=2.0, dirty_timeout_s=10.0,
    )
    base.update(overrides)
    return Config(**base)


def _patch_all_stages(monkeypatch, calls):
    def make_stage(name):
        def _stage(*args, **kwargs):
            calls.append(name)
        return _stage

    monkeypatch.setattr(pipeline, "_stage_acquisition", make_stage("acquisition"))
    monkeypatch.setattr(pipeline, "_stage_audio", make_stage("audio"))
    monkeypatch.setattr(pipeline, "_stage_visual", make_stage("visual"))
    monkeypatch.setattr(pipeline, "_stage_align", make_stage("align"))
    monkeypatch.setattr(pipeline, "_stage_synthesis", make_stage("synthesis"))


def test_run_pipeline_runs_all_stages_and_marks_done(tmp_path, monkeypatch):
    calls = []
    _patch_all_stages(monkeypatch, calls)
    notes_path = run_pipeline("https://panopto.example.com/x", str(tmp_path), _cfg())
    assert calls == ["acquisition", "audio", "visual", "align", "synthesis"]

    run_dirs = list(tmp_path.iterdir())
    assert len(run_dirs) == 1
    manifest = json.loads((run_dirs[0] / "manifest.json").read_text())
    assert all(s["status"] == "done" for s in manifest["stages"].values())
    assert notes_path.endswith("notes.md")


def test_run_pipeline_resume_skips_done_stages(tmp_path, monkeypatch):
    run_id = "abc123"
    paths = make_run_paths(str(tmp_path), run_id)
    import os
    os.makedirs(paths.run_dir, exist_ok=True)
    manifest = {"stages": {
        "acquisition": {"status": "done", "error": None},
        "audio": {"status": "done", "error": None},
        "visual": {"status": "pending", "error": None},
        "align": {"status": "pending", "error": None},
        "synthesis": {"status": "pending", "error": None},
    }}
    with open(paths.manifest_path, "w") as f:
        json.dump(manifest, f)

    calls = []
    _patch_all_stages(monkeypatch, calls)
    run_pipeline("https://panopto.example.com/x", str(tmp_path), _cfg(), resume_run_id=run_id)
    assert calls == ["visual", "align", "synthesis"]


def test_run_pipeline_stage_failure_marks_failed_and_raises(tmp_path, monkeypatch):
    def failing_audio(*args, **kwargs):
        raise RuntimeError("whisper API down")

    monkeypatch.setattr(pipeline, "_stage_acquisition", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "_stage_audio", failing_audio)

    with pytest.raises(PipelineError):
        run_pipeline("https://panopto.example.com/x", str(tmp_path), _cfg())

    run_dirs = list(tmp_path.iterdir())
    manifest = json.loads((run_dirs[0] / "manifest.json").read_text())
    assert manifest["stages"]["acquisition"]["status"] == "done"
    assert manifest["stages"]["audio"]["status"] == "failed"
    assert "whisper API down" in manifest["stages"]["audio"]["error"]
