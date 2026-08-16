from lecturepipe.synthesis.write import write_notes

ALIGNED = [
    {"keyframe_path": "kf0.png", "timestamp": 0.0, "transcript_text": "intro"},
    {"keyframe_path": "kf0.png", "timestamp": 5.0, "transcript_text": "more intro"},
    {"keyframe_path": "kf1.png", "timestamp": 10.0, "transcript_text": "topic two"},
]
GROUPS = [[0, 1], [2]]


class _FakeLLMClient:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def complete(self, messages):
        self.calls.append(list(messages))
        return self._responses.pop(0)


def test_write_notes_assembles_sections_in_order():
    client = _FakeLLMClient(["## Intro\n\n[00:00:00] intro content", "## Topic Two\n\n[00:00:10] topic two content"])
    notes = write_notes(ALIGNED, GROUPS, client)
    assert notes.startswith("# Lecture Notes")
    assert "## Intro" in notes
    assert "## Topic Two" in notes
    assert notes.index("## Intro") < notes.index("## Topic Two")


def test_write_notes_preserves_conversation_continuity():
    client = _FakeLLMClient(["## Intro\n\ncontent one", "## Topic Two\n\ncontent two"])
    write_notes(ALIGNED, GROUPS, client)
    assert len(client.calls[0]) == 1
    assert len(client.calls[1]) == 3
    assert client.calls[1][1]["content"] == "## Intro\n\ncontent one"


def test_write_notes_dedupes_consecutive_keyframe_images_in_a_group():
    client = _FakeLLMClient(["## Intro\n\ncontent"])
    write_notes(ALIGNED, [[0, 1]], client)
    first_call_content = client.calls[0][0]["content"]
    image_blocks = [b for b in first_call_content if b["type"] == "image"]
    assert len(image_blocks) == 1
    assert image_blocks[0]["path"] == "kf0.png"


def test_write_notes_embeds_screenshot_markdown_deterministically():
    # The LLM only ever sees images as binary blocks, never a file path in
    # text, so it cannot itself produce a correct `![]()` reference — the
    # notes must embed it regardless of what the (fake) LLM returns.
    client = _FakeLLMClient(["## Intro\n\nsome prose with no image markup"])
    notes = write_notes(ALIGNED, [[0, 1]], client)
    assert "![](kf0.png)" in notes


def test_write_notes_conversation_history_carries_raw_llm_text_only():
    client = _FakeLLMClient(["## Intro\n\ncontent one", "## Topic Two\n\ncontent two"])
    write_notes(ALIGNED, GROUPS, client)
    assert client.calls[1][1]["content"] == "## Intro\n\ncontent one"
