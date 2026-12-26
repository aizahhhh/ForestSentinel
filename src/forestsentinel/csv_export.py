"""CSV export helpers for ForestSentinel web dashboard reports and ETL outputs.

Converts the latest ETL, Analysis, Biodiversity, and combined Project JSON
reports into downloadable RFC-4180 CSV files using Python's built-in csv module,
and exports + verifies the cleaned, Pydantic-validated fire detection dataset.
"""

from __future__ import annotations

import csv
import io
import logging
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional

if TYPE_CHECKING:
    import pandas as pd

logger = logging.getLogger(__name__)

CLEANED_DETECTION_COLUMNS: List[str] = [
    "detection_key",
    "latitude",
    "longitude",
    "acq_datetime",
    "acq_date",
    "acq_time",
    "satellite",
    "instrument",
    "confidence",
    "frp",
    "bright_ti4",
    "bright_ti5",
    "daynight",
    "source_row_number",
    "ingested_at",
    "etl_run_id",
]


def _write_table(
    writer: csv.writer,
    headers: List[str],
    rows: List[List[Any]],
) -> None:
    """Write a header row and data rows to a CSV writer."""
    writer.writerow(headers)
    writer.writerows(rows)


def build_etl_csv(etl: Dict[str, Any]) -> str:
    """Build a CSV summary of the latest ETL run and record-accounting counts."""
    buf = io.StringIO()
    writer = csv.writer(buf)

    counts = etl.get("counts", {})
    rows: List[List[Any]] = [
        ["run_id", etl.get("run_id", "")],
        ["status", etl.get("status", "")],
        ["started_at", etl.get("started_at", "")],
        ["finished_at", etl.get("finished_at", "")],
        ["duration_seconds", etl.get("duration_seconds", "")],
        ["api_source", etl.get("api_source", "")],
        ["study_bbox", etl.get("study_bbox", "")],
        ["day_range", etl.get("day_range", "")],
        ["database_project", etl.get("database_project", "")],
        ["raw_csv_saved_at", etl.get("raw_csv_saved_at", "")],
    ]
    for key, val in counts.items():
        rows.append([key, val])

    _write_table(writer, ["metric", "value"], rows)
    return buf.getvalue()


def build_analysis_csv(analysis: Dict[str, Any]) -> str:
    """Build a CSV table of 0.25-degree hotspot grid cells from the latest analysis."""
    buf = io.StringIO()
    writer = csv.writer(buf)

    headers = [
        "rank",
        "grid_id",
        "center_coordinates",
        "detection_count",
        "unique_dates",
        "mean_frp",
        "max_frp",
        "recent_count",
        "latest_detection_time",
        "priority_score",
        "priority_label",
        "score_explanation",
    ]
    cells = analysis.get("top_hotspot_cells", [])
    rows = [[cell.get(col, "") for col in headers] for cell in cells]
    _write_table(writer, headers, rows)
    return buf.getvalue()


def build_biodiversity_csv(conservation: Dict[str, Any]) -> str:
    """Build a CSV table of grid-level GBIF biodiversity & conservation exposure."""
    buf = io.StringIO()
    writer = csv.writer(buf)

    headers = [
        "grid_id",
        "fire_priority_score",
        "fire_priority_label",
        "detection_count",
        "total_species_recorded",
        "threatened_species_count",
        "highest_iucn_category",
        "conservation_priority_label",
        "center_lat",
        "center_lon",
    ]
    cells = conservation.get("cell_conservation_summaries", [])
    rows = [[cell.get(col, "") for col in headers] for cell in cells]
    _write_table(writer, headers, rows)
    return buf.getvalue()


def build_project_csv(
    etl: Optional[Dict[str, Any]],
    analysis: Dict[str, Any],
    conservation: Optional[Dict[str, Any]],
) -> str:
    """Build a combined Project CSV containing overview metrics, hotspots, and GBIF exposure."""
    buf = io.StringIO()
    writer = csv.writer(buf)

    overview = analysis.get("eda_results", {}).get("overview", {})
    grid_meta = analysis.get("grid_metadata", {})
    cons_metrics = (conservation or {}).get("summary_metrics", {})

    summary_rows: List[List[Any]] = [
        ["generated_at", analysis.get("generated_at", "")],
        ["etl_run_id", (etl or {}).get("run_id", "")],
        ["raw_rows_extracted", (etl or {}).get("counts", {}).get("raw_rows_extracted", "")],
        ["total_detections_analyzed", overview.get("total_records", "")],
        ["populated_grid_cells", grid_meta.get("total_populated_cells", "")],
        ["high_priority_cells", grid_meta.get("high_priority_count", "")],
        ["medium_priority_cells", grid_meta.get("medium_priority_count", "")],
        ["low_priority_cells", grid_meta.get("low_priority_count", "")],
        ["gbif_occurrences_received", cons_metrics.get("gbif_occurrence_records_received", "")],
        ["unique_animal_species_found", cons_metrics.get("unique_animal_species_found", "")],
    ]
    _write_table(writer, ["summary_metric", "value"], summary_rows)

    writer.writerow([])
    hotspot_headers = [
        "rank",
        "grid_id",
        "center_coordinates",
        "detection_count",
        "mean_frp",
        "max_frp",
        "recent_count",
        "priority_score",
        "priority_label",
    ]
    hotspot_rows = [
        [cell.get(col, "") for col in hotspot_headers]
        for cell in analysis.get("top_hotspot_cells", [])
    ]
    _write_table(writer, hotspot_headers, hotspot_rows)

    if conservation and conservation.get("cell_conservation_summaries"):
        writer.writerow([])
        bio_headers = [
            "grid_id",
            "fire_priority_score",
            "fire_priority_label",
            "total_species_recorded",
            "threatened_species_count",
            "conservation_priority_label",
        ]
        bio_rows = [
            [cell.get(col, "") for col in bio_headers]
            for cell in conservation.get("cell_conservation_summaries", [])
        ]
        _write_table(writer, bio_headers, bio_rows)

    return buf.getvalue()


def _format_datetime_column(series: "pd.Series") -> "pd.Series":
    """Normalize datetime-like values to ISO-8601 UTC strings for CSV persistence."""
    return series.apply(
        lambda val: val.isoformat() if isinstance(val, datetime) else val
    )


def records_to_cleaned_dataframe(valid_records: List[Dict[str, Any]]) -> "pd.DataFrame":
    """Convert Pydantic-validated detection dicts into a deduplicated Pandas DataFrame."""
    import pandas as pd

    if not valid_records:
        return pd.DataFrame(columns=CLEANED_DETECTION_COLUMNS)

    df = pd.DataFrame(valid_records)
    for col in CLEANED_DETECTION_COLUMNS:
        if col not in df.columns:
            df[col] = None

    df = df[CLEANED_DETECTION_COLUMNS].copy()
    for dt_col in ("acq_datetime", "ingested_at"):
        df[dt_col] = _format_datetime_column(df[dt_col])

    # Guard against duplicate detection keys within the current cleaned batch
    df = df.drop_duplicates(subset=["detection_key"], keep="first").reset_index(drop=True)
    return df


def export_and_verify_cleaned_csv(
    valid_records: List[Dict[str, Any]],
    output_dir: Path,
    filename: str = "cleaned_fire_detections.csv",
) -> Dict[str, Any]:
    """Save validated detections to CSV (index=False) and reload to verify integrity."""
    import pandas as pd

    output_dir.mkdir(parents=True, exist_ok=True)
    filepath = (output_dir / filename).resolve()

    original_df = records_to_cleaned_dataframe(valid_records)
    original_df.to_csv(filepath, index=False)

    reloaded_df = pd.read_csv(filepath)

    original_row_count = int(len(original_df))
    reloaded_row_count = int(len(reloaded_df))
    row_counts_match = original_row_count == reloaded_row_count
    expected_columns_present = all(col in reloaded_df.columns for col in CLEANED_DETECTION_COLUMNS)
    has_unnamed_index = any(str(col).startswith("Unnamed:") for col in reloaded_df.columns)
    verification_passed = row_counts_match and expected_columns_present and not has_unnamed_index
    preview = reloaded_df.head().to_string(index=False)

    logger.info("Cleaned CSV saved to: %s", filepath)
    logger.info(
        "CSV Verification — Original rows: %d | Reloaded rows: %d | Match: %s | "
        "Expected columns present: %s | Unwanted index column: %s | Status: %s",
        original_row_count,
        reloaded_row_count,
        row_counts_match,
        expected_columns_present,
        has_unnamed_index,
        "PASSED" if verification_passed else "FAILED",
    )
    logger.info("Reloaded CSV preview (.head()):\n%s", preview)

    if not verification_passed:
        raise RuntimeError(
            f"Cleaned CSV verification failed for {filepath}: "
            f"row_counts_match={row_counts_match}, "
            f"expected_columns_present={expected_columns_present}, "
            f"has_unnamed_index={has_unnamed_index}"
        )

    return {
        "filepath": str(filepath),
        "original_row_count": original_row_count,
        "reloaded_row_count": reloaded_row_count,
        "row_counts_match": row_counts_match,
        "expected_columns_present": expected_columns_present,
        "has_unnamed_index": has_unnamed_index,
        "columns": list(reloaded_df.columns),
        "preview": preview,
        "verification_passed": verification_passed,
    }
