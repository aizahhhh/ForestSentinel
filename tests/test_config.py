"""Unit tests for configuration loading and validation."""

from __future__ import annotations

from pathlib import Path
import pytest
from pydantic import ValidationError
from pydantic_settings import BaseSettings

from forestsentinel.config import (
    Config,
    Settings,
    load_config,
    _validate_bbox,
    _validate_day_range,
    _validate_map_key,
)


def test_validate_map_key_missing_or_empty():
    with pytest.raises(ValueError) as exc:
        _validate_map_key(None)
    assert "Missing NASA_FIRMS_MAP_KEY" in str(exc.value)

    with pytest.raises(ValueError) as exc:
        _validate_map_key("   ")
    assert "Missing NASA_FIRMS_MAP_KEY" in str(exc.value)


def test_validate_map_key_placeholder():
    with pytest.raises(ValueError) as exc:
        _validate_map_key("replace_with_your_real_map_key")
    assert "placeholder value" in str(exc.value)


def test_validate_bbox_valid():
    formatted, coords = _validate_bbox("-62,-10,-58,-6")
    assert formatted == "-62.0,-10.0,-58.0,-6.0"
    assert coords == (-62.0, -10.0, -58.0, -6.0)


def test_validate_bbox_invalid_parts():
    with pytest.raises(ValueError) as exc:
        _validate_bbox("-62,-10,-58")
    assert "Must contain exactly 4 comma-separated values" in str(exc.value)


def test_validate_bbox_inverted_bounds():
    with pytest.raises(ValueError) as exc:
        _validate_bbox("-58,-10,-62,-6")  # west > east
    assert "west" in str(exc.value) and "less than east" in str(exc.value)


def test_validate_day_range():
    assert _validate_day_range("5") == 5
    assert _validate_day_range(None) == 10

    with pytest.raises(ValueError) as exc:
        _validate_day_range("0")
    assert "between 1 and 30" in str(exc.value)

    with pytest.raises(ValueError) as exc:
        _validate_day_range("40")
    assert "between 1 and 30" in str(exc.value)


def test_config_redacted_repr():
    cfg = Config(
        nasa_firms_map_key="abcdef1234567890",
        firms_source="VIIRS_NOAA21_NRT",
        amazon_bbox="-62,-10,-58,-6",
        bbox_coords=(-62.0, -10.0, -58.0, -6.0),
        day_range=10,
        supabase_url="https://testproject.supabase.co",
        supabase_service_role_key="sb_secret_test_key_1234567890",
        iucn_api_token="iucn_secret_test_token",
        log_level="INFO",
        base_dir=Path("."),
        raw_data_dir=Path("./data/raw"),
        reports_dir=Path("./reports"),
        logs_dir=Path("./logs"),
        secrets_dir=Path("./secrets"),
    )
    repr_str = cfg.redacted_repr()
    assert "abcdef1234567890" not in repr_str
    assert "abcd...7890" not in repr_str
    assert "nasa_firms_map_key=***" in repr_str
    assert "iucn_secret_test_token" not in repr_str


_ENV_KEYS = (
    "NASA_FIRMS_MAP_KEY",
    "FIRMS_SOURCE",
    "AMAZON_BBOX",
    "DAY_RANGE",
    "GRID_SIZE_DEGREES",
    "SUPABASE_URL",
    "SUPABASE_SERVICE_ROLE_KEY",
    "LOG_LEVEL",
    "IUCN_API_TOKEN",
    "IUCN_API_BASE_URL",
    "GBIF_MAX_RECORDS_PER_GRID",
    "GBIF_REQUEST_TIMEOUT_SECONDS",
)


def _clear_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in _ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def test_settings_inherits_base_settings():
    assert issubclass(Settings, BaseSettings)
    assert Settings.model_config.get("env_file") == ".env"


def test_load_config_reads_dotenv_and_creates_processed_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _clear_env(monkeypatch)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "NASA_FIRMS_MAP_KEY=dummy_firms_key_abc123\n"
        "FIRMS_SOURCE=VIIRS_SNPP_NRT\n"
        "AMAZON_BBOX=-62,-10,-58,-6\n"
        "DAY_RANGE=7\n"
        "SUPABASE_URL=https://dummyproj.supabase.co\n"
        "SUPABASE_SERVICE_ROLE_KEY=sb_secret_dummy_key_987654\n"
        "IUCN_API_TOKEN=dotenv_iucn_token_for_test\n",
        encoding="utf-8",
    )

    cfg = load_config(env_path=env_file, base_dir=tmp_path)

    assert cfg.nasa_firms_map_key == "dummy_firms_key_abc123"
    assert cfg.firms_source == "VIIRS_SNPP_NRT"
    assert cfg.day_range == 7
    assert cfg.supabase_url == "https://dummyproj.supabase.co"
    assert cfg.iucn_api_token == "dotenv_iucn_token_for_test"
    assert cfg.processed_data_dir == (tmp_path / "data" / "processed").resolve()
    assert cfg.processed_data_dir.is_dir()
    assert cfg.raw_data_dir.is_dir()


def test_env_variables_override_dotenv_values(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _clear_env(monkeypatch)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "NASA_FIRMS_MAP_KEY=from_dotenv_key_1111\n"
        "FIRMS_SOURCE=VIIRS_NOAA21_NRT\n"
        "DAY_RANGE=5\n"
        "SUPABASE_URL=https://fromdotenv.supabase.co\n"
        "SUPABASE_SERVICE_ROLE_KEY=sb_secret_from_dotenv_1111\n",
        encoding="utf-8",
    )

    monkeypatch.setenv("NASA_FIRMS_MAP_KEY", "from_os_env_key_9999")
    monkeypatch.setenv("DAY_RANGE", "12")

    cfg = load_config(env_path=env_file, base_dir=tmp_path)
    assert cfg.nasa_firms_map_key == "from_os_env_key_9999"
    assert cfg.day_range == 12
    assert cfg.supabase_url == "https://fromdotenv.supabase.co"


def test_empty_environment_token_does_not_override_dotenv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _clear_env(monkeypatch)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "NASA_FIRMS_MAP_KEY=dummy_firms_key_abc123\n"
        "SUPABASE_URL=https://dummyproj.supabase.co\n"
        "SUPABASE_SERVICE_ROLE_KEY=sb_secret_dummy_key_987654\n"
        "IUCN_API_TOKEN=dotenv_iucn_token_for_test\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("IUCN_API_TOKEN", "")

    cfg = load_config(env_path=env_file, base_dir=tmp_path)

    assert cfg.iucn_api_token == "dotenv_iucn_token_for_test"


def test_missing_required_settings_raises_validation_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _clear_env(monkeypatch)
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ValidationError) as exc_info:
        load_config(env_path=tmp_path / "nonexistent.env", base_dir=tmp_path)

    err_text = str(exc_info.value)
    assert "nasa_firms_map_key" in err_text
    assert "supabase_url" in err_text
    assert "supabase_service_role_key" in err_text
    assert isinstance(exc_info.value, ValueError)


def test_load_config_works_without_dotenv_when_env_vars_set(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _clear_env(monkeypatch)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("NASA_FIRMS_MAP_KEY", "vercel_env_firms_key_123")
    monkeypatch.setenv("SUPABASE_URL", "https://vercelproj.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "sb_secret_vercel_key_123456")

    cfg = load_config(base_dir=tmp_path)

    assert cfg.nasa_firms_map_key == "vercel_env_firms_key_123"
    assert cfg.supabase_url == "https://vercelproj.supabase.co"
    assert cfg.processed_data_dir.is_dir()


def test_settings_repr_masks_secrets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _clear_env(monkeypatch)
    settings = Settings(
        _env_file=None,
        nasa_firms_map_key="secret_firms_key_xyz",
        supabase_url="https://testproj.supabase.co",
        supabase_service_role_key="sb_secret_super_secret_xyz",
        iucn_api_token="iucn_secret_token_xyz",
    )
    rendered = repr(settings)
    assert "secret_firms_key_xyz" not in rendered
    assert "sb_secret_super_secret_xyz" not in rendered
    assert "iucn_secret_token_xyz" not in rendered
