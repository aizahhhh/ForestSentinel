"""Tests for CSV report exports and Flask /reports/<kind>.csv routes."""

from __future__ import annotations

import csv
import io

from app import app as flask_app
from forestsentinel.csv_export import (
    build_analysis_csv,
    build_biodiversity_csv,
    build_etl_csv,
    build_project_csv,
)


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
