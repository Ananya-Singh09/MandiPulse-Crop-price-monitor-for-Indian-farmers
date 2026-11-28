"""Extract: pull mandi prices from the data.gov.in API (or a CSV) into the bronze layer.

Bronze files are JSON Lines, one record per line, stored exactly as received plus a
few metadata fields that start with an underscore.
"""

from __future__ import annotations

import csv
import json
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

log = logging.getLogger(__name__)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class DataGovClient:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        resource_id: str,
        page_size: int = 1000,
        timeout: int = 30,
        max_retries: int = 4,
    ):
        self.api_key = api_key
        self.url = f"{base_url.rstrip('/')}/{resource_id}"
        self.page_size = page_size
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = requests.Session()

    def _get(self, params: dict) -> dict:
        last_error = ""
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self.session.get(self.url, params=params, timeout=self.timeout)
            except requests.RequestException as exc:
                last_error = type(exc).__name__
            else:
                if resp.status_code == 200:
                    payload = resp.json()
                    if str(payload.get("status", "")).lower() == "error":
                        raise RuntimeError(f"data.gov.in returned an error: {payload.get('message')}")
                    return payload
                # Don't use raise_for_status(): its message contains the full URL,
                # which would print the API key into the logs.
                if resp.status_code not in RETRYABLE_STATUS:
                    raise RuntimeError(f"data.gov.in HTTP {resp.status_code}: {resp.text[:200]}")
                last_error = f"HTTP {resp.status_code}"

            wait = 2**attempt
            log.warning("Request failed (%s), retry %d/%d in %ds", last_error, attempt, self.max_retries, wait)
            time.sleep(wait)

        raise RuntimeError(f"data.gov.in request failed after {self.max_retries} attempts: {last_error}")

    def fetch(self, filters: dict[str, str]) -> list[dict]:
        """Fetch every page of records matching the filters."""
        records: list[dict] = []
        offset = 0
        while True:
            params = {
                "api-key": self.api_key,
                "format": "json",
                "limit": self.page_size,
                "offset": offset,
            }
            for field, value in filters.items():
                params[f"filters[{field}]"] = value

            payload = self._get(params)
            page = payload.get("records") or []
            records.extend(page)
            offset += len(page)

            total = int(payload.get("total") or 0)
            if not page or offset >= total:
                break
        return records


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def save_bronze(
    records: list[dict],
    bronze_dir: Path,
    source: str,
    name: str,
    request: dict | None = None,
) -> Path:
    """Write records to bronze/<ingest_date>/<source>_<name>.jsonl.

    Re-running on the same day overwrites the same file, so the daily job is idempotent.
    """
    now = datetime.now(timezone.utc).astimezone()  # local time, so folders match your calendar date
    out_dir = Path(bronze_dir) / now.strftime("%Y-%m-%d")
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{source}_{_slug(name)}.jsonl"

    request = request or {}
    with open(path, "w", encoding="utf-8") as f:
        for rec in records:
            row = dict(rec)
            row["_source"] = source
            row["_ingested_at"] = now.isoformat()
            row["_request_commodity"] = request.get("commodity")
            row["_request_state"] = request.get("state")
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return path


def fetch_all(settings: dict, api_key: str, bronze_dir: Path) -> dict[str, int]:
    """Fetch every configured crop x state combination. Returns row counts per file."""
    api = settings["api"]
    client = DataGovClient(
        api_key=api_key,
        base_url=api["base_url"],
        resource_id=api["resource_id"],
        page_size=api.get("page_size", 1000),
    )
    fields = api.get("filter_fields", {"commodity": "commodity", "state": "state"})

    counts: dict[str, int] = {}
    for crop in settings["crops"]:
        for state in settings["states"]:
            filters = {fields["commodity"]: crop, fields["state"]: state}
            records = client.fetch(filters)
            path = save_bronze(
                records,
                bronze_dir,
                source="api",
                name=f"{crop}_{state}",
                request={"commodity": crop, "state": state},
            )
            counts[path.name] = len(records)
            log.info("%-10s %-16s %5d records", crop, state, len(records))
            time.sleep(api.get("pause_seconds", 0.5))
    return counts


def import_csv(csv_path: Path, bronze_dir: Path, state: str | None = None) -> Path:
    """Load a downloaded CSV (data.gov.in or Agmarknet report) into bronze for backfill.

    Agmarknet report downloads don't always include a State column, so you can pass
    the state the report was filtered on.
    """
    csv_path = Path(csv_path)
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        records = [row for row in csv.DictReader(f) if any((v or "").strip() for v in row.values())]
    return save_bronze(records, bronze_dir, source="csv", name=csv_path.stem, request={"state": state})
