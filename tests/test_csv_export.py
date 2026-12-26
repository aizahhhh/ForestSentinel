"""Tests for CSV report exports and Flask /reports/<kind>.csv routes."""

from __future__ import annotations

import csv
import io
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd

from app import app as flask_app
from forestsentinel.config import Config
from forestsentinel.csv_export import (
    CLEANED_DETECTION_COLUMNS,
    build_analysis_csv,
    build_biodiversity_csv,
    build_etl_csv,
    build_project_csv,
    export_and_verify_cleaned_csv,
)
from forestsentinel.pipeline import ForestSentinelETL


def _parse_csv(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text)))


def test_csv_builders_produce_valid_rows():
    etl = {
        "run_id": "run_1",
        "status": "completed",
        "counts": {"raw_rows_extracted": 171, "inserted_records": 164},
    }
    analysis = {
        "generated_at": "2026-11-04T03:56:31+00:00",
        "eda_results": {"overview": {"total_records": 171}},
        "grid_metadata": {"total_populated_cells": 40, "high_priority_count": 3},
        "top_hotspot_cells": [
            {
                "rank": 1,
                "grid_id": "grid_-7.00_-59.50",
                "center_coordinates": "-6.8750, -59.3750",
                "detection_count": 19,
                "unique_dates": 3,
                "mean_frp": 22.55,
                "max_frp": 58.73,
                "recent_count": 19,
                "latest_detection_time": "2026-11-03T04:57:00+00:00",
                "priority_score": 96.38,
                "priority_label": "High Priority",
                "score_explanation": "Elevated fire activity",
            }
        ],
    }
    cons = {
        "summary_metrics": {
            "gbif_occurrence_records_received": 540,
            "unique_animal_species_found": 315,
        },
        "cell_conservation_summaries": [
            {
                "grid_id": "grid_-7.00_-59.50",
                "fire_priority_score": 96.38,
                "fire_priority_label": "High Priority",
                "detection_count": 19,
                "total_species_recorded": 28,
                "threatened_species_count": 0,
                "highest_iucn_category": None,
                "conservation_priority_label": "Pending IUCN Verification",
                "center_lat": -6.875,
                "center_lon": -59.375,
            }
        ],
    }

    etl_rows = _parse_csv(build_etl_csv(etl))
    assert etl_rows[0] == ["metric", "value"]
    assert ["raw_rows_extracted", "171"] in etl_rows

    analysis_rows = _parse_csv(build_analysis_csv(analysis))
    assert analysis_rows[0][0] == "rank"
    assert analysis_rows[1][1] == "grid_-7.00_-59.50"

    bio_rows = _parse_csv(build_biodiversity_csv(cons))
    assert bio_rows[0][0] == "grid_id"
    assert bio_rows[1][0] == "grid_-7.00_-59.50"

    project_rows = _parse_csv(build_project_csv(etl, analysis, cons))
    assert project_rows[0] == ["summary_metric", "value"]
    assert ["unique_animal_species_found", "315"] in project_rows


def test_flask_csv_report_routes():
    client = flask_app.test_client()
    for kind in ("project", "etl", "analysis", "biodiversity"):
        resp = client.get(f"/reports/{kind}.csv")
        assert resp.status_code == 200
        assert "text/csv" in resp.content_type
        assert "attachment" in resp.headers.get("Content-Disposition", "")
        assert len(resp.data) > 0

    missing = client.get("/reports/unknown.csv")
    assert missing.status_code == 404


def _sample_valid_records():
    return [
        {
            "detection_key": "abc123key1",
            "latitude": -7.1234,
            "longitude": -60.5432,
            "acq_datetime": "2026-09-28T14:30:00+00:00",
            "acq_date": "2026-09-28",
            "acq_time": "1430",
            "satellite": "NOAA-21",
            "instrument": "VIIRS",
            "confidence": "nominal",
            "frp": 10.5,
            "bright_ti4": 325.5,
            "bright_ti5": 295.2,
            "daynight": "D",
            "source_row_number": 1,
            "ingested_at": "2026-09-28T15:00:00+00:00",
            "etl_run_id": "run_test_1",
        },
        {
            "detection_key": "def456key2",
            "latitude": -8.2500,
            "longitude": -59.1000,
            "acq_datetime": "2026-09-28T18:45:00+00:00",
            "acq_date": "2026-09-28",
            "acq_time": "1845",
            "satellite": "NOAA-21",
            "instrument": "VIIRS",
            "confidence": "high",
            "frp": 24.1,
            "bright_ti4": 340.0,
            "bright_ti5": 298.4,
            "daynight": "D",
            "source_row_number": 2,
            "ingested_at": "2026-09-28T15:00:00+00:00",
            "etl_run_id": "run_test_1",
        },
    ]


def test_export_and_verify_cleaned_csv(tmp_path: Path):
    records = _sample_valid_records()
    result = export_and_verify_cleaned_csv(records, output_dir=tmp_path)

    csv_path = Path(result["filepath"])
    assert csv_path.is_file()
    assert csv_path.name == "cleaned_fire_detections.csv"
    assert result["original_row_count"] == 2
    assert result["reloaded_row_count"] == 2
    assert result["row_counts_match"] is True
    assert result["expected_columns_present"] is True
    assert result["has_unnamed_index"] is False
    assert result["verification_passed"] is True

    reloaded = pd.read_csv(csv_path)
    assert len(reloaded) == 2
    assert list(reloaded.columns) == CLEANED_DETECTION_COLUMNS
    assert "Unnamed: 0" not in reloaded.columns


def test_export_uses_index_false(tmp_path: Path):
    records = _sample_valid_records()
    orig_to_csv = pd.DataFrame.to_csv

    def _spy(self_df, path, *args, **kwargs):
        assert kwargs.get("index") is False
        return orig_to_csv(self_df, path, *args, **kwargs)

    with patch.object(pd.DataFrame, "to_csv", autospec=True, side_effect=_spy) as mock_to_csv:
        export_and_verify_cleaned_csv(records, output_dir=tmp_path)
        assert mock_to_csv.called


def test_export_handles_empty_dataset_safely(tmp_path: Path):
    result = export_and_verify_cleaned_csv([], output_dir=tmp_path)

    csv_path = Path(result["filepath"])
    assert csv_path.is_file()
    assert result["original_row_count"] == 0
    assert result["reloaded_row_count"] == 0
    assert result["row_counts_match"] is True
    assert result["expected_columns_present"] is True
    assert result["has_unnamed_index"] is False
    assert result["verification_passed"] is True

    reloaded = pd.read_csv(csv_path)
    assert len(reloaded) == 0
    assert list(reloaded.columns) == CLEANED_DETECTION_COLUMNS


def test_export_deduplicates_identical_detection_keys(tmp_path: Path):
    records = _sample_valid_records()
    duplicate = dict(records[0])
    duplicate["source_row_number"] = 99
    records_with_dup = records + [duplicate]

    result = export_and_verify_cleaned_csv(records_with_dup, output_dir=tmp_path)
    assert result["original_row_count"] == 2
    assert result["reloaded_row_count"] == 2


def test_pipeline_reruns_preserve_supabase_and_avoid_csv_duplicates(tmp_path: Path):
    cfg = Config(
        nasa_firms_map_key="test_key_12345",
        firms_source="VIIRS_NOAA21_NRT",
        amazon_bbox="-62,-10,-58,-6",
        bbox_coords=(-62.0, -10.0, -58.0, -6.0),
        day_range=5,
        supabase_url="https://testproject.supabase.co",
        supabase_service_role_key="sb_secret_test_key_1234567890",
        log_level="INFO",
        base_dir=tmp_path,
        raw_data_dir=tmp_path / "data" / "raw",
        reports_dir=tmp_path / "reports",
        logs_dir=tmp_path / "logs",
        secrets_dir=tmp_path / "secrets",
    )
    cfg.raw_data_dir.mkdir(parents=True, exist_ok=True)
    cfg.reports_dir.mkdir(parents=True, exist_ok=True)
    cfg.logs_dir.mkdir(parents=True, exist_ok=True)

    raw_df = pd.DataFrame([
        {
            "latitude": -7.1234,
            "longitude": -60.5432,
            "bright_ti4": 325.5,
            "acq_date": "2026-09-28",
            "acq_time": 1430,
            "satellite": "NOAA-21",
            "instrument": "VIIRS",
            "confidence": "nominal",
            "bright_ti5": 295.2,
            "frp": 10.5,
            "daynight": "D",
        },
        {
            "latitude": -8.2500,
            "longitude": -59.1000,
            "bright_ti4": 340.0,
            "acq_date": "2026-09-28",
            "acq_time": 1845,
            "satellite": "NOAA-21",
            "instrument": "VIIRS",
            "confidence": "high",
            "bright_ti5": 298.4,
            "frp": 24.1,
            "daynight": "D",
        },
    ])

    mock_db = MagicMock()
    mock_db.create_etl_run.side_effect = ["run_1", "run_2"]
    mock_db.save_fire_detections.side_effect = [(2, 0), (0, 2)]
    mock_db.save_rejected_records.return_value = 0

    pipeline = ForestSentinelETL(config=cfg, db_client=mock_db)
    raw_csv_1 = cfg.raw_data_dir / "firms_1.csv"
    raw_csv_2 = cfg.raw_data_dir / "firms_2.csv"

    with patch.object(pipeline.extractor, "extract", side_effect=[(raw_csv_1, raw_df), (raw_csv_2, raw_df)]):
        summary_1 = pipeline.run()
        summary_2 = pipeline.run()

    csv_path = Path(summary_2["cleaned_csv_path"])
    assert csv_path.is_file()
    assert csv_path.parent == cfg.processed_data_dir.resolve()

    reloaded = pd.read_csv(csv_path)
    assert len(reloaded) == 2
    assert reloaded["detection_key"].nunique() == 2
    assert summary_1["csv_verification"]["verification_passed"] is True
    assert summary_2["csv_verification"]["verification_passed"] is True
    assert mock_db.save_fire_detections.call_count == 2
