from lecturepipe.align.align import align


def test_align_groups_segments_by_keyframe_interval():
    keyframes = [
        {"timestamp": 0.0, "path": "kf0.png"},
        {"timestamp": 10.0, "path": "kf1.png"},
    ]
    segments = [
        {"start": 0.0, "end": 3.0, "text": "intro"},
        {"start": 3.0, "end": 8.0, "text": "still slide one"},
        {"start": 9.0, "end": 12.0, "text": "into slide two"},
        {"start": 12.0, "end": 15.0, "text": "more on slide two"},
    ]
    aligned = align(keyframes, segments)
    assert len(aligned) == 2
    assert aligned[0]["keyframe_path"] == "kf0.png"
    assert aligned[0]["timestamp"] == 0.0
    assert aligned[0]["transcript_text"] == "intro still slide one"
    assert aligned[1]["keyframe_path"] == "kf1.png"
    assert aligned[1]["transcript_text"] == "into slide two more on slide two"


def test_align_empty_segments_produces_empty_text():
    keyframes = [{"timestamp": 0.0, "path": "kf0.png"}]
    aligned = align(keyframes, [])
    assert aligned == [{"keyframe_path": "kf0.png", "timestamp": 0.0, "transcript_text": ""}]
