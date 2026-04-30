from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "live_contract_smoke.py"
spec = importlib.util.spec_from_file_location("live_contract_smoke", SCRIPT_PATH)
assert spec and spec.loader
live_contract_smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(live_contract_smoke)

GROUP_FEATURE_GATED = live_contract_smoke.GROUP_FEATURE_GATED
GROUP_REQUIRED = live_contract_smoke.GROUP_REQUIRED
STATUS_EXPECTED_UNAVAILABLE = live_contract_smoke.STATUS_EXPECTED_UNAVAILABLE
STATUS_FAIL = live_contract_smoke.STATUS_FAIL
STATUS_PASS = live_contract_smoke.STATUS_PASS
_exit_code = live_contract_smoke._exit_code
_summarize = live_contract_smoke._summarize
classify_check = live_contract_smoke.classify_check
classify_probe = live_contract_smoke.classify_probe


def test_classify_check_feature_gated_404_is_expected() -> None:
    result = {
        "ok": False,
        "status_code": 404,
        "error_code": "feature_unavailable",
        "endpoint": "/api/v1/kanban",
    }
    classified = classify_check("otask_kanban_list", result, GROUP_FEATURE_GATED)
    assert classified["status"] == STATUS_EXPECTED_UNAVAILABLE


def test_classify_check_required_404_feature_unavailable_is_fail() -> None:
    result = {
        "ok": False,
        "status_code": 404,
        "error_code": "feature_unavailable",
        "endpoint": "/api/v1/user",
    }
    classified = classify_check("otask_user_get", result, GROUP_REQUIRED)
    assert classified["status"] == STATUS_FAIL


def test_classify_probe_feature_gated_404_is_expected() -> None:
    result = {"ok": False, "status_code": 404, "error_code": "feature_unavailable"}
    classified = classify_probe("kanban", GROUP_FEATURE_GATED, "otask_kanban_list", result)
    assert classified["status"] == STATUS_EXPECTED_UNAVAILABLE


def test_exit_code_fails_only_on_fail_status() -> None:
    preflight = [{"status": STATUS_EXPECTED_UNAVAILABLE}]
    checks = [{"status": STATUS_PASS}, {"status": STATUS_EXPECTED_UNAVAILABLE}]
    assert _exit_code(preflight, checks) == 0

    checks_with_failure = checks + [{"status": STATUS_FAIL}]
    assert _exit_code(preflight, checks_with_failure) == 1


def test_summary_counts() -> None:
    preflight = [{"status": STATUS_PASS}, {"status": STATUS_EXPECTED_UNAVAILABLE}]
    checks = [{"status": STATUS_FAIL}, {"status": STATUS_PASS}]
    summary = _summarize(preflight, checks, exit_code=1)
    assert summary["counts"][STATUS_PASS] == 2
    assert summary["counts"][STATUS_EXPECTED_UNAVAILABLE] == 1
    assert summary["counts"][STATUS_FAIL] == 1
    assert summary["exit_code"] == 1
