"""Synchronize running activities from the Strava API into Supabase."""

import os
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests
from supabase import Client, create_client

STRAVA_TOKEN_URL = "https://www.strava.com/oauth/token"
STRAVA_API_BASE = "https://www.strava.com/api/v3"
RUN_SPORT_TYPES = {"Run", "TrailRun", "VirtualRun"}
MAX_DETAIL_FETCHES = 35
REQUEST_TIMEOUT = 30


def get_required_env(name: str) -> str:
    """Return a required environment variable or exit cleanly with an error."""
    value = os.getenv(name, "").strip()
    if not value:
        print(f"ERROR: Missing required environment variable: {name}", file=sys.stderr)
        sys.exit(1)
    return value


def refresh_strava_access_token(
    client_id: str,
    client_secret: str,
    refresh_token: str,
) -> str:
    """Exchange the Strava refresh token for a fresh short-lived access token."""
    response = requests.post(
        STRAVA_TOKEN_URL,
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    payload = response.json()
    access_token = payload.get("access_token")
    if not access_token:
        raise RuntimeError("Strava token response did not include access_token.")
    return access_token


def strava_get(
    endpoint: str,
    access_token: str,
    params: Optional[Dict[str, Any]] = None,
    allow_404: bool = False,
) -> Tuple[Optional[Any], bool]:
    """Perform a GET request against Strava API v3.

    Returns (json_payload, rate_limited).
    """
    headers = {"Authorization": f"Bearer {access_token}"}
    url = f"{STRAVA_API_BASE}{endpoint}"
    response = requests.get(
        url,
        headers=headers,
        params=params or {},
        timeout=REQUEST_TIMEOUT,
    )
    if response.status_code == 429:
        print("WARNING: Strava API rate limit reached (HTTP 429). Stopping gracefully.")
        return None, True
    if allow_404 and response.status_code == 404:
        return None, False
    response.raise_for_status()
    return response.json(), False


def get_existing_workouts(supabase: Client) -> Dict[int, Dict[str, Any]]:
    """Fetch existing Strava IDs and completeness status from Supabase."""
    existing: Dict[int, Dict[str, Any]] = {}
    page_size = 1000
    offset = 0

    while True:
        res = (
            supabase.table("workouts")
            .select("strava_id, splits_metric, streams")
            .range(offset, offset + page_size - 1)
            .execute()
        )
        rows = res.data or []
        for row in rows:
            strava_id = row.get("strava_id")
            if strava_id is not None:
                existing[int(strava_id)] = {
                    "has_splits": bool(row.get("splits_metric")),
                    "has_streams": bool(row.get("streams")),
                }
        if len(rows) < page_size:
            break
        offset += page_size

    return existing


def list_strava_activities(
    access_token: str,
    after_ts: Optional[int],
) -> Tuple[List[Dict[str, Any]], bool]:
    """Paginate athlete activities from Strava, filtering to running types."""
    activities: List[Dict[str, Any]] = []
    page = 1
    per_page = 100

    while True:
        params: Dict[str, Any] = {"page": page, "per_page": per_page}
        if after_ts is not None:
            params["after"] = after_ts

        batch, rate_limited = strava_get(
            "/athlete/activities",
            access_token,
            params=params,
        )
        if rate_limited:
            return activities, True
        if not batch:
            break

        for act in batch:
            sport = act.get("sport_type") or act.get("type") or ""
            if sport in RUN_SPORT_TYPES:
                activities.append(act)

        if len(batch) < per_page:
            break
        page += 1

    return activities, False


def compute_weighted_gap_speed(
    splits_metric: List[Dict[str, Any]],
    fallback_avg_speed: Optional[float],
) -> Optional[float]:
    """Calculate distance-weighted Grade Adjusted Pace speed (m/s) from splits."""
    total_dist = 0.0
    weighted_sum = 0.0

    for split in splits_metric:
        gap_s = split.get("average_grade_adjusted_speed")
        dist = split.get("distance")
        if gap_s and dist and gap_s > 0 and dist > 0:
            total_dist += float(dist)
            weighted_sum += float(gap_s) * float(dist)

    if total_dist > 0:
        return round(weighted_sum / total_dist, 4)
    return fallback_avg_speed


def downsample_streams(raw_streams: Optional[Dict[str, Any]], max_points: int = 120) -> Dict[str, List[Any]]:
    """Convert Strava stream response into compact chart-ready arrays."""
    if not raw_streams or not isinstance(raw_streams, dict):
        return {}

    dist_data = (raw_streams.get("distance") or {}).get("data") or []
    hr_data = (raw_streams.get("heartrate") or {}).get("data") or []
    alt_data = (raw_streams.get("altitude") or {}).get("data") or []
    watts_data = (raw_streams.get("watts") or {}).get("data") or []
    grade_data = (raw_streams.get("grade_smooth") or {}).get("data") or []

    lengths = [len(arr) for arr in (dist_data, hr_data, alt_data, watts_data, grade_data) if arr]
    if not lengths:
        return {}

    total_len = min(lengths)
    if total_len <= 0:
        return {}

    if total_len <= max_points:
        indices = list(range(total_len))
    else:
        step = (total_len - 1) / float(max_points - 1)
        indices = [int(round(i * step)) for i in range(max_points)]
        indices[-1] = total_len - 1

    compact: Dict[str, List[Any]] = {}
    if dist_data:
        compact["distance_km"] = [round(float(dist_data[i]) / 1000.0, 3) for i in indices]
    else:
        compact["index"] = list(range(len(indices)))

    if hr_data:
        compact["heartrate"] = [int(round(float(hr_data[i]))) for i in indices]
    if alt_data:
        compact["altitude"] = [round(float(alt_data[i]), 1) for i in indices]
    if watts_data:
        compact["watts"] = [round(float(watts_data[i]), 1) for i in indices]
    if grade_data:
        compact["grade_smooth"] = [round(float(grade_data[i]), 1) for i in indices]

    return compact


def trim_splits(splits: Any) -> List[Dict[str, Any]]:
    """Keep relevant kilometer split fields to keep JSONB storage lean."""
    if not isinstance(splits, list):
        return []
    cleaned: List[Dict[str, Any]] = []
    for item in splits:
        if not isinstance(item, dict):
            continue
        cleaned.append(
            {
                "split": item.get("split"),
                "distance": item.get("distance"),
                "elapsed_time": item.get("elapsed_time"),
                "moving_time": item.get("moving_time"),
                "elevation_difference": item.get("elevation_difference"),
                "average_speed": item.get("average_speed"),
                "average_grade_adjusted_speed": item.get("average_grade_adjusted_speed"),
                "average_heartrate": item.get("average_heartrate"),
                "pace_zone": item.get("pace_zone"),
            }
        )
    return cleaned


def trim_best_efforts(efforts: Any) -> List[Dict[str, Any]]:
    """Extract Strava best efforts (PR / medal candidates)."""
    if not isinstance(efforts, list):
        return []
    cleaned: List[Dict[str, Any]] = []
    for item in efforts:
        if not isinstance(item, dict):
            continue
        cleaned.append(
            {
                "name": item.get("name"),
                "distance": item.get("distance"),
                "elapsed_time": item.get("elapsed_time"),
                "moving_time": item.get("moving_time"),
                "pr_rank": item.get("pr_rank"),
                "achievements": item.get("achievements") or [],
            }
        )
    return cleaned


def trim_segment_efforts(segments: Any) -> List[Dict[str, Any]]:
    """Extract segment efforts and awards cleanly."""
    if not isinstance(segments, list):
        return []
    cleaned: List[Dict[str, Any]] = []
    for item in segments[:25]:
        if not isinstance(item, dict):
            continue
        segment_info = item.get("segment") or {}
        cleaned.append(
            {
                "name": item.get("name") or segment_info.get("name"),
                "distance": item.get("distance") or segment_info.get("distance"),
                "elapsed_time": item.get("elapsed_time"),
                "moving_time": item.get("moving_time"),
                "average_heartrate": item.get("average_heartrate"),
                "average_watts": item.get("average_watts"),
                "pr_rank": item.get("pr_rank"),
                "kom_rank": item.get("kom_rank"),
                "achievements": item.get("achievements") or [],
                "average_grade": segment_info.get("average_grade"),
            }
        )
    return cleaned


def build_workout_record(
    summary: Dict[str, Any],
    detail: Dict[str, Any],
    streams: Dict[str, List[Any]],
) -> Dict[str, Any]:
    """Assemble the Supabase `workouts` row payload from Strava summary + detail."""
    map_detail = detail.get("map") or {}
    map_summary = summary.get("map") or {}
    poly = (
        map_detail.get("polyline")
        or map_detail.get("summary_polyline")
        or map_summary.get("summary_polyline")
        or ""
    )

    splits_metric = trim_splits(detail.get("splits_metric"))
    avg_speed = detail.get("average_speed") or summary.get("average_speed")
    gap_speed = compute_weighted_gap_speed(splits_metric, avg_speed)

    return {
        "strava_id": int(detail["id"]),
        "name": detail.get("name") or summary.get("name") or "Löppass",
        "sport_type": detail.get("sport_type") or detail.get("type") or "Run",
        "start_date": detail.get("start_date") or summary.get("start_date"),
        "distance_m": float(detail.get("distance") or summary.get("distance") or 0),
        "moving_time_s": int(detail.get("moving_time") or summary.get("moving_time") or 0),
        "elapsed_time_s": int(detail.get("elapsed_time") or summary.get("elapsed_time") or 0),
        "total_elevation_gain": float(
            detail.get("total_elevation_gain") or summary.get("total_elevation_gain") or 0
        ),
        "average_speed": avg_speed,
        "max_speed": detail.get("max_speed") or summary.get("max_speed"),
        "gap_speed": gap_speed,
        "calories": detail.get("calories"),
        "average_heartrate": detail.get("average_heartrate") or summary.get("average_heartrate"),
        "max_heartrate": detail.get("max_heartrate") or summary.get("max_heartrate"),
        "average_watts": detail.get("average_watts") or summary.get("average_watts"),
        "weighted_average_watts": (
            detail.get("weighted_average_watts") or summary.get("weighted_average_watts")
        ),
        "suffer_score": detail.get("suffer_score") or summary.get("suffer_score"),
        "pr_count": int(detail.get("pr_count") or summary.get("pr_count") or 0),
        "achievement_count": int(
            detail.get("achievement_count") or summary.get("achievement_count") or 0
        ),
        "summary_polyline": poly,
        "start_latlng": detail.get("start_latlng") or summary.get("start_latlng"),
        "splits_metric": splits_metric,
        "best_efforts": trim_best_efforts(detail.get("best_efforts")),
        "segment_efforts": trim_segment_efforts(detail.get("segment_efforts")),
        "streams": streams,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def main() -> None:
    """Run the Strava -> Supabase synchronization pipeline."""
    client_id = get_required_env("STRAVA_CLIENT_ID")
    client_secret = get_required_env("STRAVA_CLIENT_SECRET")
    refresh_token = get_required_env("STRAVA_REFRESH_TOKEN")
    supabase_url = get_required_env("SUPABASE_URL")
    supabase_key = get_required_env("SUPABASE_KEY")
    full_backfill = os.getenv("FULL_BACKFILL", "false").strip().lower() == "true"

    print("Connecting to Supabase...")
    supabase = create_client(supabase_url, supabase_key)
    existing = get_existing_workouts(supabase)
    print(f"Found {len(existing)} existing workouts in Supabase.")

    print("Refreshing Strava access token...")
    access_token = refresh_strava_access_token(client_id, client_secret, refresh_token)

    after_ts: Optional[int] = None
    if not full_backfill and len(existing) > 0:
        after_dt = datetime.now(timezone.utc) - timedelta(days=30)
        after_ts = int(after_dt.timestamp())
        print(f"Incremental sync: fetching runs after {after_dt.date().isoformat()}.")
    else:
        print("Full backfill mode: fetching complete running history from Strava.")

    activities, rate_limited = list_strava_activities(access_token, after_ts=after_ts)
    print(f"Discovered {len(activities)} running activities from Strava.")

    if rate_limited:
        print("Rate limit hit during listing; stopping early.")
        return

    # Sort newest first so recent runs are always prioritized if cap is reached.
    activities.sort(key=lambda item: item.get("start_date") or "", reverse=True)

    to_sync: List[Dict[str, Any]] = []
    for act in activities:
        strava_id = int(act["id"])
        meta = existing.get(strava_id)
        if meta is None or not meta["has_splits"] or not meta["has_streams"]:
            to_sync.append(act)

    print(f"{len(to_sync)} activities need detail + stream sync (cap={MAX_DETAIL_FETCHES}).")

    synced_count = 0
    for summary in to_sync[:MAX_DETAIL_FETCHES]:
        strava_id = int(summary["id"])
        name = summary.get("name") or "Löppass"
        print(f"Syncing {strava_id} ({name})...")

        detail, rate_limited = strava_get(
            f"/activities/{strava_id}",
            access_token,
            params={"include_all_efforts": "true"},
        )
        if rate_limited:
            break
        if not detail:
            continue

        raw_streams, rate_limited = strava_get(
            f"/activities/{strava_id}/streams",
            access_token,
            params={
                "keys": "distance,heartrate,altitude,watts,grade_smooth",
                "key_by_type": "true",
            },
            allow_404=True,
        )
        if rate_limited:
            break

        streams = downsample_streams(raw_streams)
        record = build_workout_record(summary, detail, streams)

        supabase.table("workouts").upsert(record, on_conflict="strava_id").execute()
        synced_count += 1
        time.sleep(0.25)

    print(f"Done. Upserted {synced_count} workouts into Supabase.")


if __name__ == "__main__":
    main()
