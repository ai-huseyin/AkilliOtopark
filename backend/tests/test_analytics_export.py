"""Tests for Faz 11 analytics trends, dataset export, and CSV injection protection."""

from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
import io
import json

from fastapi.testclient import TestClient
import pytest

from app.api.analytics import _sanitize_csv_cell
from app.core.database import SessionLocal
from app.core.rate_limit import limiter
from app.main import app
from app.models.parking import OccupancyLog
from app.models.system import TelemetrySnapshot


@pytest.fixture(autouse=True)
def _reset_rate_limiter_storage():
    """Ensure rate limiter counters do not leak across test cases."""
    limiter.reset()
    yield
    limiter.reset()


def test_sanitize_csv_cell_neutralizes_formula_prefixes() -> None:
    """Cells starting with formula triggers or leading whitespace must be prefixed with a quote."""
    assert _sanitize_csv_cell("=CMD|' /C calc'!A0") == "'=CMD|' /C calc'!A0"
    assert _sanitize_csv_cell("+SUM(A1:A2)") == "'+SUM(A1:A2)"
    assert _sanitize_csv_cell("-1+1") == "'-1+1"
    assert _sanitize_csv_cell("@SUM(1,1)") == "'@SUM(1,1)"
    assert _sanitize_csv_cell("\t=1+1") == "'\t=1+1"
    assert _sanitize_csv_cell("\r=1+1") == "'\r=1+1"
    assert _sanitize_csv_cell("\n=1+1") == "'\n=1+1"
    assert _sanitize_csv_cell("  =HYPERLINK(\"http://evil\")") == "'  =HYPERLINK(\"http://evil\")"
    assert _sanitize_csv_cell(None) == ""
    assert _sanitize_csv_cell("P1") == "P1"
    assert _sanitize_csv_cell(42) == "42"


def test_export_csv_sanitizes_injected_database_values() -> None:
    """GET /api/analytics/export must sanitize formula payloads in both logs and snapshots."""
    now = datetime.now(timezone.utc)
    log_ids: list[int] = []
    snap_ids: list[int] = []

    with SessionLocal() as db:
        malicious_log = OccupancyLog(
            spot_code="P1",
            event_type="=CMD|calc",
            occupied_count=1,
            duration_seconds=12.5,
            source="@evil_source",
            created_at=now,
        )
        malicious_snap = TelemetrySnapshot(
            occupied_count=2,
            free_count=2,
            barrier_state="+IMPORTXML()",
            ultrasonic_cm=25.0,
            fps=15.0,
            created_at=now,
        )
        db.add(malicious_log)
        db.add(malicious_snap)
        db.commit()
        db.refresh(malicious_log)
        db.refresh(malicious_snap)
        log_ids.append(malicious_log.id)
        snap_ids.append(malicious_snap.id)

    try:
        with TestClient(app) as client:
            logs_resp = client.get("/api/analytics/export?format=csv&dataset=logs&limit=20")
            assert logs_resp.status_code == 200
            rows = list(csv.DictReader(io.StringIO(logs_resp.text)))
            target_log = next(r for r in rows if r["id"] == str(log_ids[0]))
            assert target_log["event_type"].startswith("'=CMD")
            assert target_log["source"].startswith("'@evil_source")

            snaps_resp = client.get("/api/analytics/export?format=csv&dataset=snapshots&limit=20")
            assert snaps_resp.status_code == 200
            snap_rows = list(csv.DictReader(io.StringIO(snaps_resp.text)))
            target_snap = next(r for r in snap_rows if r["id"] == str(snap_ids[0]))
            assert target_snap["barrier_state"].startswith("'+IMPORTXML")
    finally:
        with SessionLocal() as db:
            db.query(OccupancyLog).filter(OccupancyLog.id.in_(log_ids)).delete(synchronize_session=False)
            db.query(TelemetrySnapshot).filter(TelemetrySnapshot.id.in_(snap_ids)).delete(synchronize_session=False)
            db.commit()


def test_export_date_range_filter_and_json_snapshots() -> None:
    """GET /api/analytics/export filters by start_date/end_date and rejects inverted ranges."""
    now = datetime.now(timezone.utc)
    old_ts = now - timedelta(days=10)
    recent_ts = now - timedelta(minutes=5)
    snap_ids: list[int] = []

    with SessionLocal() as db:
        old_snap = TelemetrySnapshot(
            occupied_count=1,
            free_count=3,
            barrier_state="CLOSED",
            ultrasonic_cm=80.0,
            fps=12.0,
            created_at=old_ts,
        )
        recent_snap = TelemetrySnapshot(
            occupied_count=3,
            free_count=1,
            barrier_state="OPEN",
            ultrasonic_cm=14.0,
            fps=15.0,
            created_at=recent_ts,
        )
        db.add_all([old_snap, recent_snap])
        db.commit()
        db.refresh(old_snap)
        db.refresh(recent_snap)
        snap_ids.extend([old_snap.id, recent_snap.id])

    try:
        with TestClient(app) as client:
            start_iso = (now - timedelta(hours=1)).isoformat()
            end_iso = (now + timedelta(minutes=1)).isoformat()

            resp = client.get(
                "/api/analytics/export",
                params={
                    "format": "json",
                    "dataset": "snapshots",
                    "start_date": start_iso,
                    "end_date": end_iso,
                },
            )
            assert resp.status_code == 200
            data = json.loads(resp.text)
            returned_ids = {item["id"] for item in data}
            assert recent_snap.id in returned_ids
            assert old_snap.id not in returned_ids

            bad_range = client.get(
                "/api/analytics/export",
                params={
                    "format": "csv",
                    "dataset": "logs",
                    "start_date": end_iso,
                    "end_date": start_iso,
                },
            )
            assert bad_range.status_code == 422
    finally:
        with SessionLocal() as db:
            db.query(TelemetrySnapshot).filter(TelemetrySnapshot.id.in_(snap_ids)).delete(synchronize_session=False)
            db.commit()


def test_analytics_trends_ranges_and_summary_enter_events() -> None:
    """GET /api/analytics/trends returns valid series for 1h, today, 7d and summary includes enter_events."""
    now = datetime.now(timezone.utc)
    snap_ids: list[int] = []

    with SessionLocal() as db:
        snap = TelemetrySnapshot(
            occupied_count=2,
            free_count=2,
            barrier_state="CLOSED",
            ultrasonic_cm=45.0,
            fps=14.5,
            created_at=now - timedelta(minutes=10),
        )
        db.add(snap)
        db.commit()
        db.refresh(snap)
        snap_ids.append(snap.id)

    try:
        with TestClient(app) as client:
            for time_range in ("1h", "today", "7d"):
                resp = client.get(f"/api/analytics/trends?range={time_range}")
                assert resp.status_code == 200
                body = resp.json()
                assert body["range"] == time_range
                assert body["has_data"] is True
                assert len(body["points"]) >= 1
                point = body["points"][-1]
                assert 0 <= point["occupied_count"] <= 4
                assert 0.0 <= point["occupancy_rate"] <= 100.0

            summary_resp = client.get("/api/analytics/summary")
            assert summary_resp.status_code == 200
            summary = summary_resp.json()
            assert all("enter_events" in spot for spot in summary["spots"])
    finally:
        with SessionLocal() as db:
            db.query(TelemetrySnapshot).filter(TelemetrySnapshot.id.in_(snap_ids)).delete(synchronize_session=False)
            db.commit()
