from click.testing import CliRunner

from lecturepipe import cli as cli_module
from lecturepipe.cli import cli
from lecturepipe.config import Config


def _fake_config(**overrides):
    base = dict(
        llm_provider="anthropic", llm_api_key="x", llm_model="x",
        whisper_provider="openai", whisper_api_key="x",
        cookies_path="cookies.txt", panopto_base_url="https://school.panopto.com",
        pip_mask_roi=None, dirty_threshold=10, settle_threshold=3,
        settle_frames=3, sample_interval_s=2.0, dirty_timeout_s=10.0,
    )
    base.update(overrides)
    return Config(**base)


def test_run_command_invokes_pipeline(monkeypatch):
    calls = {}

    def fake_load_config(env_path=None):
        return _fake_config()

    def fake_run_pipeline(url, out_dir, config, resume_run_id=None):
        calls["args"] = (url, out_dir, resume_run_id)
        return "/runs/abc/notes.md"

    monkeypatch.setattr(cli_module, "load_config", fake_load_config)
    monkeypatch.setattr(cli_module, "run_pipeline", fake_run_pipeline)

    runner = CliRunner()
    result = runner.invoke(cli, ["run", "https://school.panopto.com/x", "--out", "myruns"])

    assert result.exit_code == 0
    assert calls["args"] == ("https://school.panopto.com/x", "myruns", None)
    assert "/runs/abc/notes.md" in result.output


def test_auth_refresh_command_invokes_cookie_helper(monkeypatch):
    calls = {}

    def fake_load_config(env_path=None):
        return _fake_config()

    def fake_refresh_cookies(login_url, cookies_out_path, timeout_s=300):
        calls["args"] = (login_url, cookies_out_path)
        return cookies_out_path

    monkeypatch.setattr(cli_module, "load_config", fake_load_config)
    monkeypatch.setattr(cli_module, "refresh_cookies", fake_refresh_cookies)

    runner = CliRunner()
    result = runner.invoke(cli, ["auth", "refresh"])

    assert result.exit_code == 0
    assert calls["args"] == ("https://school.panopto.com", "cookies.txt")
