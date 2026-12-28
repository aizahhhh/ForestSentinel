"""Tests for the conservation-analysis command-line runner."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import run_conservation_analysis


def test_runner_uses_project_env_and_warns_when_iucn_token_is_missing(
    tmp_path: Path,
    monkeypatch,
    capsys,
):
    config = SimpleNamespace(iucn_api_token=None, base_dir=tmp_path)
    results = {
        "priority_cells_considered": 0,
        "gbif_occurrence_records_received": 0,
        "unique_animal_species_found": 0,
        "species_with_verified_iucn_status": 0,
        "iucn_live_assessments_count": 0,
        "iucn_cached_assessments_count": 0,
        "iucn_unverified_assessments_count": 0,
        "threatened_species_found": 0,
        "high_conservation_priority_count": 0,
        "report_md_path": tmp_path / "report.md",
        "map_html_path": tmp_path / "map.html",
    }
    pipeline = MagicMock()
    pipeline.run.return_value = results
    load_config = MagicMock(return_value=config)
    monkeypatch.setattr(run_conservation_analysis, "load_config", load_config)
    monkeypatch.setattr(run_conservation_analysis, "setup_logging", MagicMock())
    monkeypatch.setattr(run_conservation_analysis, "ConservationPipeline", MagicMock(return_value=pipeline))
    monkeypatch.setattr(sys, "argv", ["run_conservation_analysis.py"])
    monkeypatch.chdir(tmp_path)

    assert run_conservation_analysis.main() == 0

    load_config.assert_called_once_with(
        env_path=run_conservation_analysis.PROJECT_ROOT / ".env",
        base_dir=run_conservation_analysis.PROJECT_ROOT,
    )
    output = capsys.readouterr().out
    assert "IUCN_API_TOKEN=Not Configured" in output
    assert "[WARNING] IUCN_API_TOKEN is not configured" in output
    assert "verified cached assessments will still be used" in output
    assert "IUCN assessments retrieved live: 0" in output
    assert "IUCN assessments served from cache: 0" in output
    assert "IUCN assessments not verified: 0" in output


def test_runner_reports_configured_token_without_printing_it(
    tmp_path: Path,
    monkeypatch,
    capsys,
):
    secret_token = "test_token_must_not_appear"
    config = SimpleNamespace(iucn_api_token=secret_token, base_dir=tmp_path)
    results = {
        "priority_cells_considered": 0,
        "gbif_occurrence_records_received": 0,
        "unique_animal_species_found": 0,
        "species_with_verified_iucn_status": 0,
        "iucn_live_assessments_count": 2,
        "iucn_cached_assessments_count": 3,
        "iucn_unverified_assessments_count": 4,
        "threatened_species_found": 0,
        "high_conservation_priority_count": 0,
        "report_md_path": tmp_path / "report.md",
        "map_html_path": tmp_path / "map.html",
    }
    pipeline = MagicMock()
    pipeline.run.return_value = results
    monkeypatch.setattr(run_conservation_analysis, "load_config", MagicMock(return_value=config))
    monkeypatch.setattr(run_conservation_analysis, "setup_logging", MagicMock())
    monkeypatch.setattr(run_conservation_analysis, "ConservationPipeline", MagicMock(return_value=pipeline))
    monkeypatch.setattr(sys, "argv", ["run_conservation_analysis.py"])

    assert run_conservation_analysis.main() == 0

    output = capsys.readouterr().out
    assert "IUCN_API_TOKEN=Configured" in output
    assert "IUCN assessments retrieved live: 2" in output
    assert "IUCN assessments served from cache: 3" in output
    assert "IUCN assessments not verified: 4" in output
    assert secret_token not in output
