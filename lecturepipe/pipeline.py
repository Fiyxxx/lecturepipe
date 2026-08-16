import json
import os
import uuid
from dataclasses import dataclass

from lecturepipe.acquisition.download import download_video
from lecturepipe.align.align import align
from lecturepipe.audio.transcribe import extract_audio, get_whisper_client
from lecturepipe.config import Config
from lecturepipe.synthesis.group import group_topics
from lecturepipe.synthesis.llm_client import get_llm_client
from lecturepipe.synthesis.write import write_notes
from lecturepipe.visual.keyframes import extract_keyframes, sample_video_frames, save_keyframes

STAGE_NAMES = ["acquisition", "audio", "visual", "align", "synthesis"]


class PipelineError(Exception):
    pass


@dataclass
class RunPaths:
    run_dir: str
    video_path: str
    audio_path: str
    transcript_path: str
    keyframes_dir: str
    aligned_path: str
    manifest_path: str
    notes_path: str


def make_run_paths(out_dir: str, run_id: str) -> RunPaths:
    run_dir = os.path.join(out_dir, run_id)
    return RunPaths(
        run_dir=run_dir,
        video_path=os.path.join(run_dir, "video.mp4"),
        audio_path=os.path.join(run_dir, "audio.wav"),
        transcript_path=os.path.join(run_dir, "transcript.json"),
        keyframes_dir=os.path.join(run_dir, "keyframes"),
        aligned_path=os.path.join(run_dir, "aligned.json"),
        manifest_path=os.path.join(run_dir, "manifest.json"),
        notes_path=os.path.join(run_dir, "notes.md"),
    )


def _load_manifest(manifest_path: str) -> dict:
    if os.path.exists(manifest_path):
        with open(manifest_path) as f:
            return json.load(f)
    return {"stages": {name: {"status": "pending", "error": None} for name in STAGE_NAMES}}


def _save_manifest(manifest_path: str, manifest: dict) -> None:
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)


def _stage_acquisition(url, paths: RunPaths, config: Config):
    download_video(url, config.cookies_path, paths.video_path)


def _stage_audio(paths: RunPaths, config: Config):
    extract_audio(paths.video_path, paths.audio_path)
    client = get_whisper_client(config)
    segments = client.transcribe(paths.audio_path)
    with open(paths.transcript_path, "w") as f:
        json.dump(segments, f, indent=2)


def _stage_visual(paths: RunPaths, config: Config):
    frames = sample_video_frames(paths.video_path, config.sample_interval_s)
    keyframes = extract_keyframes(frames, config)
    save_keyframes(keyframes, paths.keyframes_dir)


def _stage_align(paths: RunPaths, config: Config):
    with open(os.path.join(paths.keyframes_dir, "manifest.json")) as f:
        keyframes_manifest = json.load(f)
    with open(paths.transcript_path) as f:
        transcript = json.load(f)
    aligned = align(keyframes_manifest, transcript)
    with open(paths.aligned_path, "w") as f:
        json.dump(aligned, f, indent=2)


def _stage_synthesis(paths: RunPaths, config: Config):
    with open(paths.aligned_path) as f:
        aligned = json.load(f)
    llm_client = get_llm_client(config)
    groups = group_topics(aligned, llm_client)
    notes = write_notes(aligned, groups, llm_client)
    with open(paths.notes_path, "w") as f:
        f.write(notes)


_STAGE_FUNCS = {
    "acquisition": lambda url, paths, config: _stage_acquisition(url, paths, config),
    "audio": lambda url, paths, config: _stage_audio(paths, config),
    "visual": lambda url, paths, config: _stage_visual(paths, config),
    "align": lambda url, paths, config: _stage_align(paths, config),
    "synthesis": lambda url, paths, config: _stage_synthesis(paths, config),
}


def run_pipeline(url: str, out_dir: str, config: Config, resume_run_id: str | None = None) -> str:
    run_id = resume_run_id or uuid.uuid4().hex[:8]
    paths = make_run_paths(out_dir, run_id)
    os.makedirs(paths.run_dir, exist_ok=True)

    manifest = _load_manifest(paths.manifest_path)

    for name in STAGE_NAMES:
        if manifest["stages"][name]["status"] == "done":
            continue

        manifest["stages"][name]["status"] = "running"
        _save_manifest(paths.manifest_path, manifest)

        try:
            _STAGE_FUNCS[name](url, paths, config)
        except Exception as e:
            manifest["stages"][name]["status"] = "failed"
            manifest["stages"][name]["error"] = str(e)
            _save_manifest(paths.manifest_path, manifest)
            raise PipelineError(f"stage '{name}' failed: {e}") from e

        manifest["stages"][name]["status"] = "done"
        manifest["stages"][name]["error"] = None
        _save_manifest(paths.manifest_path, manifest)

    return paths.notes_path
