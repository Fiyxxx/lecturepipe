import os

SETTINGS_KEYS = [
    "LLM_PROVIDER", "LLM_API_KEY", "LLM_MODEL",
    "WHISPER_PROVIDER", "WHISPER_API_KEY",
    "PANOPTO_BASE_URL", "COOKIES_PATH",
    "DIRTY_THRESHOLD", "SETTLE_THRESHOLD", "SETTLE_FRAMES",
    "SAMPLE_INTERVAL_S", "DIRTY_TIMEOUT_S", "PIP_MASK_ROI",
]


def read_settings(env_path: str = ".env") -> dict:
    values = {}
    if os.path.exists(env_path):
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip()
    return {key: values.get(key, os.environ.get(key, "")) for key in SETTINGS_KEYS}


def write_settings(updates: dict, env_path: str = ".env") -> None:
    existing_lines = []
    if os.path.exists(env_path):
        with open(env_path) as f:
            existing_lines = f.readlines()

    seen = set()
    new_lines = []
    for line in existing_lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in updates:
                new_lines.append(f"{key}={updates[key]}\n")
                seen.add(key)
                continue
        new_lines.append(line)

    for key, value in updates.items():
        if key not in seen:
            new_lines.append(f"{key}={value}\n")

    with open(env_path, "w") as f:
        f.writelines(new_lines)

    for key, value in updates.items():
        os.environ[key] = value
