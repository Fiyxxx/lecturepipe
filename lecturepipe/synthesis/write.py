from lecturepipe.synthesis.llm_client import LLMClient


def _format_timestamp(seconds: float) -> str:
    total = int(seconds)
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def _build_group_content(aligned: list[dict], group: list[int]) -> list[dict]:
    entries = [aligned[i] for i in group]
    text_lines = [
        f"[{_format_timestamp(e['timestamp'])}] {e['transcript_text']}" for e in entries
    ]
    content = [{"type": "text", "text": "\n".join(text_lines)}]

    seen_paths = set()
    for e in entries:
        if e["keyframe_path"] not in seen_paths:
            content.append({"type": "image", "path": e["keyframe_path"]})
            seen_paths.add(e["keyframe_path"])

    return content


def write_notes(aligned: list[dict], groups: list[list[int]], llm_client: LLMClient) -> str:
    messages: list[dict] = []
    sections: list[str] = []

    for group in groups:
        content = _build_group_content(aligned, group)
        messages.append({"role": "user", "content": content})
        section = llm_client.complete(messages)
        messages.append({"role": "assistant", "content": section})

        # The LLM only ever sees each keyframe as an image block — it has no
        # way to know the file path, so it cannot write a correct `![]()`
        # reference itself. Embed screenshots deterministically instead of
        # relying on the model to fabricate a path string.
        image_paths = [b["path"] for b in content if b["type"] == "image"]
        image_markdown = "\n".join(f"![]({path})" for path in image_paths)
        sections.append(f"{section}\n\n{image_markdown}" if image_markdown else section)

    return "# Lecture Notes\n\n" + "\n\n".join(sections)
