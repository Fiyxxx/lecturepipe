def align(keyframes: list[dict], segments: list[dict]) -> list[dict]:
    aligned = []
    for i, kf in enumerate(keyframes):
        window_start = kf["timestamp"]
        window_end = keyframes[i + 1]["timestamp"] if i + 1 < len(keyframes) else float("inf")
        texts = [
            seg["text"] for seg in segments
            if window_start <= (seg["start"] + seg["end"]) / 2 < window_end
        ]
        aligned.append({
            "keyframe_path": kf["path"],
            "timestamp": kf["timestamp"],
            "transcript_text": " ".join(texts),
        })
    return aligned
