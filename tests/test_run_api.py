"""Tests for /api/run/<stage> and /api/run/status (GitHub Actions dispatch & local mode)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from app import app as flask_app


def _resp(status_code: int, json_data=None):
    r = MagicMock()
    r.status_code = status_code
    r.json.return_value = json_data if json_data is not None else {}
    return r


@pytest.fixture
def vercel_env(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("RUN_PASSWORD", "test-pass-123")
    monkeypatch.setenv("GH_TOKEN", "ghp_dummy_token")
    monkeypatch.setenv("GITHUB_REPO", "aizahhhh/ForestSentinel")
    monkeypatch.setenv("GITHUB_WORKFLOW_FILE", "pipeline.yml")


def test_invalid_stage_returns_400(vercel_env):
    client = flask_app.test_client()
    r = client.post("/api/run/invalid", headers={"X-Run-Password": "test-pass-123"})
    assert r.status_code == 400


def test_missing_server_config_returns_503(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("RUN_PASSWORD", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    client = flask_app.test_client()
    assert client.post("/api/run/etl").status_code == 503
    assert client.get("/api/run/status").status_code == 503


def test_wrong_or_missing_password_returns_401(vercel_env):
    client = flask_app.test_client()
    assert client.post("/api/run/etl").status_code == 401
    assert client.post("/api/run/etl", headers={"X-Run-Password": "wrong"}).status_code == 401
    assert client.get("/api/run/status", headers={"X-Run-Password": "wrong"}).status_code == 401


def test_overlapping_run_returns_409(vercel_env):
    client = flask_app.test_client()
    active_runs = {"workflow_runs": [{"id": 99, "status": "in_progress", "conclusion": None, "html_url": "https://github.com/run/99"}]}
    with patch("app.requests.get", return_value=_resp(200, active_runs)) as mock_get, \
         patch("app.requests.post") as mock_post:
        r = client.post("/api/run/etl", headers={"X-Run-Password": "test-pass-123"})
    assert r.status_code == 409
    assert r.get_json()["status"] == "running"
    assert r.get_json()["run_id"] == 99
    mock_get.assert_called_once()
    mock_post.assert_not_called()


def test_dispatch_queues_workflow_without_faking_success(vercel_env):
    client = flask_app.test_client()
    completed_runs = {"workflow_runs": [{"id": 50, "status": "completed", "conclusion": "success"}]}
    with patch("app.requests.get", return_value=_resp(200, completed_runs)), \
         patch("app.requests.post", return_value=_resp(204)) as mock_post:
        r = client.post("/api/run/analysis", headers={"X-Run-Password": "test-pass-123"})
    assert r.status_code == 202
    body = r.get_json()
    assert body["status"] == "queued"
    assert "success" not in body
    assert body["script"] == "run_analysis.py"
    assert mock_post.call_args.kwargs["json"] == {"ref": "main", "inputs": {"stage": "analysis"}}


def test_dispatch_github_error_returns_502(vercel_env):
    client = flask_app.test_client()
    with patch("app.requests.get", return_value=_resp(200, {"workflow_runs": []})), \
         patch("app.requests.post", return_value=_resp(403)):
        r = client.post("/api/run/etl", headers={"X-Run-Password": "test-pass-123"})
    assert r.status_code == 502
    assert "ghp_dummy_token" not in r.get_data(as_text=True)


@pytest.mark.parametrize(
    "gh_status,gh_conclusion,expected",
    [
        ("queued", None, "queued"),
        ("in_progress", None, "running"),
        ("completed", "success", "succeeded"),
        ("completed", "failure", "failed"),
        ("completed", "cancelled", "failed"),
    ],
)
def test_run_status_maps_real_github_states(vercel_env, gh_status, gh_conclusion, expected):
    client = flask_app.test_client()
    runs = {
        "workflow_runs": [{
            "id": 123,
            "status": gh_status,
            "conclusion": gh_conclusion,
            "html_url": "https://github.com/run/123",
            "created_at": "2026-12-28T06:00:00Z",
            "updated_at": "2026-12-28T06:01:00Z",
            "head_sha": "abc123",
            "event": "workflow_dispatch",
        }]
    }
    with patch("app.requests.get", return_value=_resp(200, runs)):
        r = client.get("/api/run/status?run_id=123", headers={"X-Run-Password": "test-pass-123"})
    assert r.status_code == 200
    body = r.get_json()
    assert body["found"] is True
    assert body["status"] == expected
    assert body["conclusion"] == gh_conclusion


def test_run_status_not_found_yet_reports_queued(vercel_env):
    client = flask_app.test_client()
    with patch("app.requests.get", return_value=_resp(200, {"workflow_runs": []})):
        r = client.get("/api/run/status?since=2026-12-28T06:00:00Z", headers={"X-Run-Password": "test-pass-123"})
    assert r.status_code == 200
    assert r.get_json()["found"] is False
    assert r.get_json()["status"] == "queued"


def test_local_execution_preserved(monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)
    client = flask_app.test_client()
    proc = MagicMock(returncode=0, stdout="ok output", stderr="")
    with patch("app.subprocess.run", return_value=proc) as mock_run:
        r = client.post("/api/run/etl")
    assert r.status_code == 200
    body = r.get_json()
    assert body["success"] is True
    assert body["output"] == "ok output"
    mock_run.assert_called_once()
