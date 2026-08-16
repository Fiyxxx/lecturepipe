import json

import cv2
import numpy as np

from lecturepipe.align.align import align
from lecturepipe.config import Config
from lecturepipe.synthesis.group import group_topics
from lecturepipe.synthesis.write import write_notes
from lecturepipe.visual.keyframes import extract_keyframes, sample_video_frames, save_keyframes


def _cfg(**overrides):
    base = dict(
        llm_provider="anthropic", llm_api_key="x", llm_model="x",
        whisper_provider="openai", whisper_api_key="x",
        cookies_path="cookies.txt", panopto_base_url="",
        pip_mask_roi=None, dirty_threshold=10, settle_threshold=3,
        settle_frames=3, sample_interval_s=0.1, dirty_timeout_s=5.0,
    )
    base.update(overrides)
    return Config(**base)


def _make_synthetic_video(path: str, fps: int = 10):
    # Solid black/white frames carry almost no AC-frequency energy for pHash
    # to detect (verified empirically in Task 3: a solid-color transition
    # differs by ~1 hash bit regardless of color), so a "slide change" fixture
    # needs real high-frequency content — deterministic noise frames, verified
    # here to survive the mp4v encode/decode round-trip and produce a real
    # ~34-bit hash difference at the transition.
    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (64, 64))
    rng_a = np.random.default_rng(1)
    rng_b = np.random.default_rng(2)
    frame_a = rng_a.integers(0, 256, size=(64, 64, 3), dtype=np.uint8)
    frame_b = rng_b.integers(0, 256, size=(64, 64, 3), dtype=np.uint8)
    for _ in range(20):
        writer.write(frame_a)
    for _ in range(20):
        writer.write(frame_b)
    writer.release()


class _FakeLLMClient:
    def __init__(self):
        self._group_response = None
        self.text_calls = []

    def complete(self, messages):
        content = messages[-1]["content"]
        if isinstance(content, str):
            self.text_calls.append(content)
            return "[[0], [1]]"
        text_block = next(b for b in content if b["type"] == "text")
        return f"## Section\n\n{text_block['text']}"


def test_full_pipeline_stages_produce_notes_md(tmp_path):
    video_path = str(tmp_path / "video.mp4")
    _make_synthetic_video(video_path)

    frames = sample_video_frames(video_path, interval_s=0.1)
    assert len(frames) > 0

    config = _cfg()
    keyframes = extract_keyframes(frames, config)
    assert len(keyframes) >= 2

    keyframes_dir = str(tmp_path / "keyframes")
    keyframes_manifest = save_keyframes(keyframes, keyframes_dir)

    transcript = [
        {"start": 0.0, "end": 1.0, "text": "welcome to the lecture"},
        {"start": 1.5, "end": 2.5, "text": "moving to the next topic"},
    ]

    aligned = align(keyframes_manifest, transcript)
    assert len(aligned) == len(keyframes_manifest)

    llm_client = _FakeLLMClient()
    groups = group_topics(aligned, llm_client)
    notes = write_notes(aligned, groups, llm_client)

    assert notes.startswith("# Lecture Notes")
    assert "## Section" in notes
    assert llm_client.text_calls  # topic-grouping pass ran as a separate text-only call
