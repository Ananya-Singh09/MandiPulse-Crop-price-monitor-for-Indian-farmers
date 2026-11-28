"""Paths and settings shared by the pipeline, dashboard and scripts."""

from __future__ import annotations

import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("MANDIPULSE_DATA_DIR", ROOT / "data"))
BRONZE_DIR = DATA_DIR / "bronze"
QUALITY_DIR = DATA_DIR / "quality"
WAREHOUSE_PATH = DATA_DIR / "mandipulse.duckdb"
SQL_DIR = ROOT / "sql"
REPORTS_DIR = ROOT / "reports"


def _load_env() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(ROOT / ".env")


def load_settings(path: str | Path | None = None) -> dict:
    _load_env()
    path = Path(path) if path else ROOT / "config" / "settings.yaml"
    with open(path, encoding="utf-8") as f:
        settings = yaml.safe_load(f)

    resource_id = os.getenv("DATA_GOV_RESOURCE_ID", "").strip()
    if resource_id:
        settings["api"]["resource_id"] = resource_id
    return settings


def get_api_key() -> str:
    _load_env()
    key = os.getenv("DATA_GOV_API_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "DATA_GOV_API_KEY is not set. Copy .env.example to .env and paste your "
            "data.gov.in API key into it."
        )
    return key
