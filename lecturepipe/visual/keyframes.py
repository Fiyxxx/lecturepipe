import json
import os

import cv2
from PIL import Image

from lecturepipe.config import Config
from lecturepipe.visual.diff import mask_roi, phash_diff


def extract_keyframes(frames: list[tuple[Image.Image, float]], config: Config) -> list[dict]:
    keyframes: list[dict] = []
    frames_iter = iter(frames)
    try:
        first_img, first_ts = next(frames_iter)
    except StopIteration:
        return keyframes

    baseline = mask_roi(first_img, config.pip_mask_roi)
    prev = baseline
    dirty = False
    dirty_since = first_ts
    stable_count = 0
    keyframes.append({"timestamp": first_ts, "image": first_img})

    for img, ts in frames_iter:
        masked = mask_roi(img, config.pip_mask_roi)
        d_baseline = phash_diff(masked, baseline)
        d_prev = phash_diff(masked, prev)

        if d_baseline > config.dirty_threshold and not dirty:
            dirty = True
            dirty_since = ts

        if dirty:
            stable_count = stable_count + 1 if d_prev < config.settle_threshold else 0
            timed_out = (ts - dirty_since) >= config.dirty_timeout_s
            if stable_count >= config.settle_frames or timed_out:
                keyframes.append({"timestamp": ts, "image": img})
                baseline = masked
                dirty = False
                stable_count = 0

        prev = masked

    return keyframes


def sample_video_frames(video_path: str, interval_s: float) -> list[tuple[Image.Image, float]]:
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    step = max(1, int(round(fps * interval_s)))

    frames: list[tuple[Image.Image, float]] = []
    frame_idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if frame_idx % step == 0:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            frames.append((Image.fromarray(rgb), frame_idx / fps))
        frame_idx += 1
    cap.release()
    return frames


def save_keyframes(keyframes: list[dict], out_dir: str) -> list[dict]:
    os.makedirs(out_dir, exist_ok=True)
    manifest = []
    for kf in keyframes:
        filename = f"{kf['timestamp']:.2f}.png"
        path = os.path.join(out_dir, filename)
        kf["image"].save(path)
        manifest.append({"timestamp": kf["timestamp"], "path": path})

    with open(os.path.join(out_dir, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)

    return manifest
