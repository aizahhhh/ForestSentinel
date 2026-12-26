"""Configuration module for ForestSentinel ETL pipeline.

Loads and validates environment variables and `.env` configuration using
Pydantic Settings (`BaseSettings` + `SettingsConfigDict`), creates required
project directories, and exposes a typed immutable configuration object.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDER_MAP_KEYS = {
    "replace_with_your_real_map_key",
    "your_map_key_here",
    "changeme",
    "sample_key",
}

_PLACEHOLDER_IUCN_TOKENS = {
    "",
    "replace_with_your_iucn_api_token",
    "your_iucn_api_token",
    "your_iucn_token_here",
    "changeme",
    "sample_token",
}

_VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


def _validate_map_key(map_key: Optional[str]) -> str:
    """Validate that the NASA FIRMS map key is provided and not a placeholder."""
    if not map_key or not str(map_key).strip():
        raise ValueError(
            "Missing NASA_FIRMS_MAP_KEY in environment or .env file.\n"
            "Please obtain a free Map Key at https://firms.modaps.eosdis.nasa.gov/api/map_key\n"
            "and configure it in your .env file."
        )

    cleaned = str(map_key).strip()
    if cleaned.lower() in _PLACEHOLDER_MAP_KEYS:
        raise ValueError(
            f"NASA_FIRMS_MAP_KEY contains a placeholder value ('{cleaned}').\n"
            "Please replace it in your .env file with your actual NASA FIRMS Map Key."
        )
    return cleaned


def _validate_bbox(bbox_str: Optional[str]) -> tuple[str, tuple[float, float, float, float]]:
    """Validate that the bounding box contains 4 valid numeric values (west, south, east, north)."""
    if not bbox_str or not str(bbox_str).strip():
        raise ValueError("AMAZON_BBOX is missing. Expected format: 'west,south,east,north' (e.g. '-62,-10,-58,-6').")

    parts = [p.strip() for p in str(bbox_str).split(",")]
    if len(parts) != 4:
        raise ValueError(
            f"AMAZON_BBOX '{bbox_str}' is invalid. Must contain exactly 4 comma-separated values: west,south,east,north."
        )

    try:
        west, south, east, north = (float(p) for p in parts)
    except ValueError as exc:
        raise ValueError(f"AMAZON_BBOX coordinates must all be valid numbers. Got: '{bbox_str}'") from exc

    if not (-180.0 <= west <= 180.0 and -180.0 <= east <= 180.0):
        raise ValueError(f"Longitude values in AMAZON_BBOX must be between -180 and 180. Got west={west}, east={east}")

    if not (-90.0 <= south <= 90.0 and -90.0 <= north <= 90.0):
        raise ValueError(f"Latitude values in AMAZON_BBOX must be between -90 and 90. Got south={south}, north={north}")

    if west >= east:
        raise ValueError(f"Invalid BBOX: west ({west}) must be strictly less than east ({east}).")

    if south >= north:
        raise ValueError(f"Invalid BBOX: south ({south}) must be strictly less than north ({north}).")

    return f"{west},{south},{east},{north}", (west, south, east, north)


def _validate_day_range(day_range_val: Optional[str]) -> int:
    """Validate that DAY_RANGE is an integer between 1 and 30."""
    if not day_range_val or not str(day_range_val).strip():
        return 10  # default safe value

    try:
        days = int(str(day_range_val).strip())
    except ValueError as exc:
        raise ValueError(f"DAY_RANGE must be a positive integer. Got: '{day_range_val}'") from exc

    if not (1 <= days <= 30):
        raise ValueError(f"DAY_RANGE must be between 1 and 30 days for NASA FIRMS Area API. Got: {days}")

    return days


def _validate_grid_size(grid_size_val: Optional[str]) -> float:
    """Validate that GRID_SIZE_DEGREES is a positive float between 0.01 and 2.0."""
    if not grid_size_val or not str(grid_size_val).strip():
        return 0.25

    try:
        val = float(str(grid_size_val).strip())
    except ValueError as exc:
        raise ValueError(f"GRID_SIZE_DEGREES must be a valid number. Got: '{grid_size_val}'") from exc

    if not (0.01 <= val <= 2.0):
        raise ValueError(f"GRID_SIZE_DEGREES must be between 0.01 and 2.0 degrees. Got: {val}")

    return val


def _validate_supabase_url(supabase_url: Optional[str]) -> str:
    """Validate that SUPABASE_URL is a valid HTTPS project URL."""
    cleaned = (str(supabase_url) if supabase_url is not None else "").strip().rstrip("/")
    if not cleaned.startswith("https://"):
        raise ValueError(
            "SUPABASE_URL is missing or invalid.\n"
            "Copy the Project URL (e.g. https://abcdefgh.supabase.co) from Supabase -> "
            "Project Settings -> Data API into your .env file."
        )
    return cleaned


def _validate_supabase_key(service_role_key: Optional[str]) -> str:
    """Validate that SUPABASE_SERVICE_ROLE_KEY is present and non-empty."""
    cleaned = (str(service_role_key) if service_role_key is not None else "").strip()
    if not cleaned:
        raise ValueError(
            "SUPABASE_SERVICE_ROLE_KEY is missing.\n"
            "Copy the secret (service_role) key from Supabase -> Project Settings -> API Keys "
            "into your .env file."
        )
    return cleaned


class Settings(BaseSettings):
    """Pydantic Settings model reading `.env` and environment variables.

    Environment variables automatically take precedence over `.env` values.
    Missing `.env` files (such as on Vercel) are ignored cleanly when environment
    variables are provided directly.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    nasa_firms_map_key: str = Field(..., repr=False)
    firms_source: str = Field(default="VIIRS_NOAA21_NRT")
    amazon_bbox: str = Field(default="-62,-10,-58,-6")
    day_range: int = Field(default=5)
    grid_size_degrees: float = Field(default=0.25)
    supabase_url: str = Field(...)
    supabase_service_role_key: str = Field(..., repr=False)
    log_level: str = Field(default="INFO")
    iucn_api_token: Optional[str] = Field(default=None, repr=False)
    iucn_api_base_url: str = Field(default="https://api.iucnredlist.org")
    gbif_max_records_per_grid: int = Field(default=300)
    gbif_request_timeout_seconds: int = Field(default=30)

    @field_validator("nasa_firms_map_key", mode="before")
    @classmethod
    def validate_nasa_firms_map_key(cls, value: Optional[str]) -> str:
        return _validate_map_key(value)

    @field_validator("firms_source", mode="before")
    @classmethod
    def validate_firms_source(cls, value: Optional[str]) -> str:
        cleaned = (str(value) if value is not None else "").strip()
        return cleaned or "VIIRS_NOAA21_NRT"

    @field_validator("amazon_bbox", mode="before")
    @classmethod
    def validate_amazon_bbox(cls, value: Optional[str]) -> str:
        formatted_bbox, _ = _validate_bbox(value)
        return formatted_bbox

    @field_validator("day_range", mode="before")
    @classmethod
    def validate_day_range(cls, value: object) -> int:
        if isinstance(value, bool):
            raise ValueError("DAY_RANGE must be a positive integer between 1 and 30.")
        return _validate_day_range(None if value is None else str(value))

    @field_validator("grid_size_degrees", mode="before")
    @classmethod
    def validate_grid_size_degrees(cls, value: object) -> float:
        if isinstance(value, bool):
            raise ValueError("GRID_SIZE_DEGREES must be a valid number.")
        return _validate_grid_size(None if value is None else str(value))

    @field_validator("supabase_url", mode="before")
    @classmethod
    def validate_supabase_url(cls, value: Optional[str]) -> str:
        return _validate_supabase_url(value)

    @field_validator("supabase_service_role_key", mode="before")
    @classmethod
    def validate_supabase_service_role_key(cls, value: Optional[str]) -> str:
        return _validate_supabase_key(value)

    @field_validator("log_level", mode="before")
    @classmethod
    def validate_log_level(cls, value: Optional[str]) -> str:
        cleaned = (str(value) if value is not None else "INFO").strip().upper()
        return cleaned if cleaned in _VALID_LOG_LEVELS else "INFO"

    @field_validator("iucn_api_token", mode="before")
    @classmethod
    def validate_iucn_api_token(cls, value: Optional[str]) -> Optional[str]:
        cleaned = (str(value) if value is not None else "").strip()
        return None if cleaned.lower() in _PLACEHOLDER_IUCN_TOKENS else cleaned

    @field_validator("iucn_api_base_url", mode="before")
    @classmethod
    def validate_iucn_api_base_url(cls, value: Optional[str]) -> str:
        cleaned = (str(value) if value is not None else "").strip().rstrip("/")
        return cleaned or "https://api.iucnredlist.org"

    @field_validator("gbif_max_records_per_grid", mode="before")
    @classmethod
    def validate_gbif_max_records(cls, value: object) -> int:
        try:
            parsed = int(str(value).strip())
            return parsed if parsed > 0 else 300
        except (TypeError, ValueError):
            return 300

    @field_validator("gbif_request_timeout_seconds", mode="before")
    @classmethod
    def validate_gbif_timeout(cls, value: object) -> int:
        try:
            parsed = int(str(value).strip())
            return parsed if parsed > 0 else 30
        except (TypeError, ValueError):
            return 30

    @property
    def bbox_coords(self) -> tuple[float, float, float, float]:
        """Parsed numeric coordinates (west, south, east, north)."""
        _, coords = _validate_bbox(self.amazon_bbox)
        return coords


@dataclass(frozen=True)
class Config:
    """Typed configuration container for the ForestSentinel pipeline."""

    nasa_firms_map_key: str = field(repr=False)
    firms_source: str
    amazon_bbox: str
    bbox_coords: tuple[float, float, float, float]  # (west, south, east, north)
    day_range: int
    supabase_url: str
    supabase_service_role_key: str = field(repr=False)
    log_level: str
    base_dir: Path
    raw_data_dir: Path
    reports_dir: Path
    logs_dir: Path
    secrets_dir: Path
    grid_size_degrees: float = 0.25
    iucn_api_token: Optional[str] = field(default=None, repr=False)
    iucn_api_base_url: str = "https://api.iucnredlist.org"
    gbif_max_records_per_grid: int = 300
    gbif_request_timeout_seconds: int = 30

    @property
    def processed_data_dir(self) -> Path:
        """Local directory for cleaned datasets (cleaned_fire_detections.csv, generated by run_pipeline.py; not stored on Vercel)."""
        return self.base_dir / "data" / "processed"

    @property
    def database_project(self) -> str:
        """Supabase project reference (the subdomain of SUPABASE_URL), shown in reports."""
        return self.supabase_url.split("//", 1)[-1].split(".", 1)[0]

    def redacted_repr(self) -> str:
        """Return a string representation with secrets masked for safe logging."""
        supabase_masked = (
            self.supabase_service_role_key[:10] + "..."
            if len(self.supabase_service_role_key) > 14
            else "***"
        )
        key_masked = (
            self.nasa_firms_map_key[:4] + "..." + self.nasa_firms_map_key[-4:]
            if len(self.nasa_firms_map_key) > 8
            else "***"
        )
        iucn_masked = (
            (self.iucn_api_token[:4] + "..." + self.iucn_api_token[-4:])
            if self.iucn_api_token and len(self.iucn_api_token) > 8
            else ("***" if self.iucn_api_token else "Not Configured")
        )
        return (
            f"Config(\n"
            f"  firms_source={self.firms_source},\n"
            f"  amazon_bbox={self.amazon_bbox} (west={self.bbox_coords[0]}, south={self.bbox_coords[1]}, "
            f"east={self.bbox_coords[2]}, north={self.bbox_coords[3]}),\n"
            f"  day_range={self.day_range},\n"
            f"  grid_size_degrees={self.grid_size_degrees},\n"
            f"  supabase_url={self.supabase_url},\n"
            f"  supabase_service_role_key={supabase_masked},\n"
            f"  nasa_firms_map_key={key_masked},\n"
            f"  iucn_api_token={iucn_masked},\n"
            f"  iucn_api_base_url={self.iucn_api_base_url},\n"
            f"  gbif_max_records_per_grid={self.gbif_max_records_per_grid},\n"
            f"  gbif_request_timeout_seconds={self.gbif_request_timeout_seconds},\n"
            f"  log_level={self.log_level}\n"
            f")"
        )


def load_config(env_path: Optional[Path | str] = None, base_dir: Optional[Path] = None) -> Config:
    """Load and validate pipeline configuration via Pydantic Settings.

    Reads from OS environment variables and `.env` (with OS environment variables
    taking precedence over `.env`), creates required directories (including
    `data/processed`), and returns an immutable `Config` object.

    Args:
        env_path: Optional explicit path to `.env` file.
        base_dir: Optional base workspace directory (defaults to current working directory).

    Returns:
        Validated immutable Config instance.

    Raises:
        ValueError: If any required setting is missing or invalid.
    """
    if base_dir is None:
        base_dir = Path.cwd().resolve()
    else:
        base_dir = Path(base_dir).resolve()

    if env_path is not None:
        resolved_env_file = Path(env_path)
    else:
        env_candidate = base_dir / ".env"
        resolved_env_file = env_candidate if env_candidate.is_file() else Path(".env")

    settings = Settings(_env_file=resolved_env_file)

    # Define directories and ensure they exist
    raw_data_dir = base_dir / "data" / "raw"
    processed_data_dir = base_dir / "data" / "processed"
    reports_dir = base_dir / "reports"
    conservation_reports_dir = reports_dir / "conservation"
    logs_dir = base_dir / "logs"
    secrets_dir = base_dir / "secrets"

    for d in (raw_data_dir, processed_data_dir, reports_dir, conservation_reports_dir, logs_dir, secrets_dir):
        d.mkdir(parents=True, exist_ok=True)

    return Config(
        nasa_firms_map_key=settings.nasa_firms_map_key,
        firms_source=settings.firms_source,
        amazon_bbox=settings.amazon_bbox,
        bbox_coords=settings.bbox_coords,
        day_range=settings.day_range,
        supabase_url=settings.supabase_url,
        supabase_service_role_key=settings.supabase_service_role_key,
        log_level=settings.log_level,
        base_dir=base_dir,
        raw_data_dir=raw_data_dir,
        reports_dir=reports_dir,
        logs_dir=logs_dir,
        secrets_dir=secrets_dir,
        grid_size_degrees=settings.grid_size_degrees,
        iucn_api_token=settings.iucn_api_token,
        iucn_api_base_url=settings.iucn_api_base_url,
        gbif_max_records_per_grid=settings.gbif_max_records_per_grid,
        gbif_request_timeout_seconds=settings.gbif_request_timeout_seconds,
    )
