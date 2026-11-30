"""Fetch yesterday's settled race index and individual GB/IRE results.

The free plan is yesterday-only and limited to 50 requests/day. The index
uses one request; detailed results are fetched only for GB/IRE races, with a
hard cap that leaves the total within the daily allowance.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ENDPOINT = "https://api.apihorseracing.com/v1/results/yesterday"
RESULT_ENDPOINT = "https://api.apihorseracing.com/v1/races/{race_id}/result"
KEY_ENV = "AHR_API_KEY"
MAX_RESPONSE_BYTES = 50 * 1024 * 1024
DAILY_REQUEST_LIMIT = 50
INDEX_REQUESTS = 1
DETAIL_REQUEST_LIMIT = DAILY_REQUEST_LIMIT - INDEX_REQUESTS
RACE_ID_RE = re.compile(r"^rc_[A-Za-z0-9]+$")


def _request_json(url: str, api_key: str, *, timeout: int = 30) -> tuple[int, bytes, dict]:
    request = Request(
        url,
        headers={"X-API-Key": api_key.strip(), "Accept": "application/json"},
        method="GET",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            status = response.status
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", errors="replace")
        raise RuntimeError(f"API request failed with HTTP {exc.code}: {detail}") from exc
    except URLError as exc:
        raise RuntimeError(f"Could not reach the racing results API: {exc.reason}") from exc

    if status != 200:
        raise RuntimeError(f"API request returned unexpected HTTP status {status}.")
    if len(body) > MAX_RESPONSE_BYTES:
        raise RuntimeError(f"API response exceeded the {MAX_RESPONSE_BYTES}-byte safety limit.")
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as exc:
        raise RuntimeError("API response was not valid JSON.") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("API response was not a JSON object.")
    if payload.get("error"):
        raise RuntimeError(f"API returned an error: {payload['error']}")
    if "data" not in payload:
        raise RuntimeError("API response did not contain the documented 'data' field.")
    return status, body, payload


def fetch_snapshot(api_key: str, output_dir: str | Path, *, timeout: int = 30) -> tuple[Path, Path]:
    """Fetch and save one raw yesterday index plus a key-free provenance sidecar."""
    if not api_key or not api_key.strip():
        raise ValueError("API key is empty.")
    status, body, _ = _request_json(ENDPOINT, api_key, timeout=timeout)
    retrieved_at = datetime.now(timezone.utc)
    stamp = retrieved_at.strftime("%Y%m%dT%H%M%SZ")
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    raw_path = directory / f"results_yesterday_{stamp}.json"
    meta_path = directory / f"results_yesterday_{stamp}.meta.json"
    raw_path.write_bytes(body)
    metadata = {
        "provider": "APIHorseRacing.com",
        "endpoint": ENDPOINT,
        "retrieved_at": retrieved_at.isoformat(),
        "http_status": status,
        "sha256": hashlib.sha256(body).hexdigest(),
        "response_bytes": len(body),
        "note": "Raw race index only; detailed runner results are stored separately.",
    }
    meta_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    return raw_path, meta_path


def fetch_gb_ire_race_results(
    api_key: str,
    snapshot_path: str | Path,
    output_dir: str | Path,
    *,
    timeout: int = 30,
    request_interval: float = 1.05,
    max_requests: int = DETAIL_REQUEST_LIMIT,
) -> Path:
    """Fetch individual settled GB/IRE race results without exceeding free limits."""
    if not api_key or not api_key.strip():
        raise ValueError("API key is empty.")
    snapshot = json.loads(Path(snapshot_path).read_text(encoding="utf-8"))
    meetings = snapshot.get("data")
    if not isinstance(meetings, list):
        raise RuntimeError("Yesterday snapshot 'data' was not a meeting list.")

    races: list[dict] = []
    seen: set[str] = set()
    for meeting in meetings:
        if not isinstance(meeting, dict) or meeting.get("region") not in {"GB", "IRE"}:
            continue
        for race in meeting.get("races") or []:
            if not isinstance(race, dict) or not race.get("result_available"):
                continue
            race_id = race.get("race_id")
            if not isinstance(race_id, str) or not RACE_ID_RE.fullmatch(race_id):
                raise RuntimeError("A GB/IRE race had a missing or invalid race_id.")
            if race_id not in seen:
                races.append(race)
                seen.add(race_id)

    if len(races) > max_requests:
        raise RuntimeError(
            f"{len(races)} settled GB/IRE races need detail requests, exceeding the "
            f"safe daily allowance of {max_requests}. No detail requests were made."
        )

    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    manifest_items = []
    for index, race in enumerate(races):
        if index:
            time.sleep(request_interval)
        race_id = race["race_id"]
        endpoint = RESULT_ENDPOINT.format(race_id=race_id)
        status, body, _ = _request_json(endpoint, api_key, timeout=timeout)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        raw_path = directory / f"race_result_{race_id}_{stamp}.json"
        raw_path.write_bytes(body)
        manifest_items.append({
            "race_id": race_id,
            "course": race.get("course"),
            "date": race.get("date"),
            "region": next(
                m.get("region") for m in meetings
                if isinstance(m, dict) and any(
                    isinstance(r, dict) and r.get("race_id") == race_id
                    for r in (m.get("races") or [])
                )
            ),
            "endpoint": endpoint,
            "http_status": status,
            "file": raw_path.name,
            "sha256": hashlib.sha256(body).hexdigest(),
            "response_bytes": len(body),
        })

    manifest = {
        "provider": "APIHorseRacing.com",
        "window": "yesterday only",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "index_snapshot": Path(snapshot_path).name,
        "index_requests": INDEX_REQUESTS,
        "detail_requests": len(manifest_items),
        "total_requests": INDEX_REQUESTS + len(manifest_items),
        "daily_request_limit": DAILY_REQUEST_LIMIT,
        "results": manifest_items,
    }
    manifest_path = directory / "race_results_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Save yesterday's racing results for GB and Ireland.")
    parser.add_argument("--output-dir", default="data/external/apihorseracing")
    parser.add_argument("--index-only", action="store_true", help="Fetch only the meeting/race index.")
    args = parser.parse_args()
    api_key = os.environ.get(KEY_ENV, "")
    if not api_key:
        parser.error(f"Set {KEY_ENV} in your environment; never put the key in a command or source file.")
    raw_path, meta_path = fetch_snapshot(api_key, args.output_dir)
    print(f"Saved raw results index: {raw_path}")
    print(f"Saved provenance: {meta_path}")
    if not args.index_only:
        manifest = fetch_gb_ire_race_results(api_key, raw_path, args.output_dir)
        data = json.loads(manifest.read_text(encoding="utf-8"))
        print(f"Saved detailed GB/IRE race results: {data['detail_requests']} races")
        print(f"Total API requests this run: {data['total_requests']}/{DAILY_REQUEST_LIMIT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
