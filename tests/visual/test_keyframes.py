import json

import numpy as np
from PIL import Image

from lecturepipe.config import Config
from lecturepipe.visual.keyframes import extract_keyframes, save_keyframes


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


def _solid(color, size=(64, 64)):
    return Image.new("RGB", size, color)


def _noise(seed, size=(64, 64)):
    # Solid colors carry no AC-frequency energy for pHash to pick up (a solid
    # black and a solid white frame differ by only ~1 hash bit), so state-machine
    # tests that need a REAL "this is a different slide" signal use deterministic
    # noise images instead — verified empirically to differ by ~32 bits (out of a
    # max of 64), comfortably above dirty_threshold=10.
    rng = np.random.default_rng(seed)
    arr = rng.integers(0, 256, size=(size[1], size[0], 3), dtype=np.uint8)
    return Image.fromarray(arr)


def test_instant_slide_change_captures_first_and_after_settle():
    slide_a = _noise(seed=1)
    slide_b = _noise(seed=2)
    frames = [(slide_a, 0.0), (slide_a, 1.0), (slide_a, 2.0),
              (slide_b, 3.0), (slide_b, 4.0), (slide_b, 5.0), (slide_b, 6.0)]
    keyframes = extract_keyframes(frames, _cfg())
    timestamps = [k["timestamp"] for k in keyframes]
    assert timestamps[0] == 0.0
    assert len(keyframes) == 2
    assert timestamps[1] >= 3.0


def test_gradual_whiteboard_fill_captures_only_after_stops_changing():
    # A solid black rectangle growing on a solid white background has the same
    # near-zero-AC-energy problem as two solid colors (verified empirically: a
    # small solid patch barely moves the hash). A noise "overlay" progressively
    # painted over a white background gives pHash real high-frequency content to
    # detect at each growth step, while an unchanging final frame still settles
    # to a d_prev of 0 once the drawing stops — exactly the behavior this test
    # means to exercise.
    overlay = _noise(seed=99)
    overlay_px = overlay.load()

    frames = []
    ts = 0.0
    img = _solid((255, 255, 255))
    frames.append((img.copy(), ts))
    for i in range(1, 6):
        ts += 1.0
        width = i * 10
        px = img.load()
        for x in range(0, width):
            for y in range(0, 64):
                px[x, y] = overlay_px[x, y]
        frames.append((img.copy(), ts))
    for _ in range(4):
        ts += 1.0
        frames.append((img.copy(), ts))

    keyframes = extract_keyframes(frames, _cfg())
    assert len(keyframes) == 2
    assert keyframes[1]["timestamp"] >= frames[5][1]


def test_forced_snapshot_on_dirty_timeout():
    # Needs frames that are perpetually "dirty" relative to both the baseline
    # AND the previous frame, so settle-detect never fires and the dirty-timeout
    # forced-snapshot path is what triggers. A different deterministic noise
    # image each frame (verified empirically: consecutive independent noise
    # frames differ by ~24-32 bits, never near settle_threshold=3) does this;
    # a single shifting pixel does not reliably survive pHash's internal resize.
    frames = []
    ts = 0.0
    baseline_img = _noise(seed=0)
    frames.append((baseline_img, ts))
    for i in range(1, 40):
        ts += 1.0
        frames.append((_noise(seed=i), ts))

    keyframes = extract_keyframes(frames, _cfg(dirty_timeout_s=10.0))
    assert len(keyframes) >= 2
    assert keyframes[1]["timestamp"] <= 12.0


def test_pip_masked_region_constant_change_ignored():
    static = _solid((0, 0, 0))
    frames = []
    for i in range(10):
        frame = static.copy()
        for x in range(50, 64):
            frame.putpixel((x, 0), (i * 20 % 255, 0, 0))
        frames.append((frame, float(i)))

    keyframes = extract_keyframes(frames, _cfg(pip_mask_roi=(48, 0, 16, 8)))
    assert len(keyframes) == 1


def test_save_keyframes_writes_files_and_manifest(tmp_path):
    keyframes = [
        {"timestamp": 0.0, "image": _solid((1, 1, 1))},
        {"timestamp": 3.5, "image": _solid((2, 2, 2))},
    ]
    manifest = save_keyframes(keyframes, str(tmp_path))
    assert len(manifest) == 2
    for entry in manifest:
        assert (tmp_path / entry["path"].split("/")[-1]).exists() or __import__("os").path.exists(entry["path"])
    with open(tmp_path / "manifest.json") as f:
        assert json.load(f) == manifest
