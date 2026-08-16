import pytest

from lecturepipe.synthesis.group import GroupingError, group_topics


class _FakeLLMClient:
    def __init__(self, response_text):
        self._response_text = response_text
        self.last_messages = None

    def complete(self, messages):
        self.last_messages = messages
        return self._response_text


ALIGNED = [
    {"keyframe_path": f"kf{i}.png", "timestamp": float(i * 5), "transcript_text": f"text {i}"}
    for i in range(5)
]


def test_group_topics_parses_valid_json_groups():
    client = _FakeLLMClient("[[0, 1], [2, 3, 4]]")
    groups = group_topics(ALIGNED, client)
    assert groups == [[0, 1], [2, 3, 4]]


def test_group_topics_invalid_json_raises():
    client = _FakeLLMClient("not json")
    with pytest.raises(GroupingError):
        group_topics(ALIGNED, client)


def test_group_topics_incomplete_coverage_raises():
    client = _FakeLLMClient("[[0, 1]]")
    with pytest.raises(GroupingError):
        group_topics(ALIGNED, client)
