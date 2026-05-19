from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp.config import OtaskConfig


def clear_otask_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "OTASK_USER",
        "OTASK_PASSWORD",
        "OTASK_BASE_URL",
        "OTASK_DEFAULT_WS_SLUG",
        "OTASK_TIMEOUT",
        "OTASK_ENABLE_RAW_REQUEST",
    ):
        monkeypatch.delenv(name, raising=False)


def test_config_defaults_when_env_not_set(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_otask_env(monkeypatch)

    cfg = OtaskConfig.from_env()

    assert cfg.user is None
    assert cfg.password is None
    assert cfg.base_url == "https://api.otask.ru"
    assert cfg.default_ws_slug is None
    assert cfg.timeout == 30.0
    assert cfg.enable_raw_request is False
    assert cfg.has_credentials is False


@pytest.mark.parametrize("raw_value", ["0", "false", "FALSE", "yes", "", " 1 "])
def test_enable_raw_request_only_exact_string_one(monkeypatch: pytest.MonkeyPatch, raw_value: str) -> None:
    clear_otask_env(monkeypatch)
    monkeypatch.setenv("OTASK_ENABLE_RAW_REQUEST", raw_value)

    cfg = OtaskConfig.from_env()

    assert cfg.enable_raw_request is False


def test_enable_raw_request_true_when_set_to_one(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_otask_env(monkeypatch)
    monkeypatch.setenv("OTASK_ENABLE_RAW_REQUEST", "1")

    cfg = OtaskConfig.from_env()

    assert cfg.enable_raw_request is True


def test_base_url_trailing_slash_removed(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_otask_env(monkeypatch)
    monkeypatch.setenv("OTASK_BASE_URL", "https://example.test///")

    cfg = OtaskConfig.from_env()

    assert cfg.base_url == "https://example.test"


def test_invalid_timeout_raises_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_otask_env(monkeypatch)
    monkeypatch.setenv("OTASK_TIMEOUT", "abc")

    with pytest.raises(ValueError, match="OTASK_TIMEOUT must be a number"):
        OtaskConfig.from_env()


def test_blank_credentials_treated_as_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_otask_env(monkeypatch)
    monkeypatch.setenv("OTASK_USER", "")
    monkeypatch.setenv("OTASK_PASSWORD", "")

    cfg = OtaskConfig.from_env()

    assert cfg.user is None
    assert cfg.password is None
    assert cfg.has_credentials is False
