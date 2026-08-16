import json

from lecturepipe.synthesis.llm_client import LLMClient


class GroupingError(Exception):
    pass


def _build_prompt(aligned: list[dict]) -> str:
    lines = [
        f"{i}: [{entry['timestamp']:.1f}s] {entry['transcript_text']}"
        for i, entry in enumerate(aligned)
    ]
    return (
        "Below is a numbered list of lecture keyframe intervals with their transcript text.\n"
        "Group consecutive indices that belong to the same topic or slide-sequence.\n"
        "Respond with ONLY a JSON array of arrays of integers, covering every index "
        "exactly once in increasing order. Example: [[0,1],[2,3,4]]\n\n"
        + "\n".join(lines)
    )


def group_topics(aligned: list[dict], llm_client: LLMClient) -> list[list[int]]:
    if not aligned:
        return []

    prompt = _build_prompt(aligned)
    response_text = llm_client.complete([{"role": "user", "content": prompt}])

    try:
        groups = json.loads(response_text)
    except json.JSONDecodeError as e:
        raise GroupingError(f"LLM did not return valid JSON: {response_text!r}") from e

    covered = [i for group in groups for i in group]
    if covered != list(range(len(aligned))):
        raise GroupingError(
            f"grouping must cover indices 0..{len(aligned) - 1} exactly once in order, got: {covered}"
        )

    return groups
