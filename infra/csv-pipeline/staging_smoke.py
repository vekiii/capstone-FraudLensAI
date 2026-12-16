"""Small HTTP end-to-end check for a disposable, loopback-only fixture stage."""
from __future__ import annotations

import argparse
import json
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
EXPECTED_COUNTS = {
    "source_count": 3,
    "accepted_count": 3,
    "rejected_count": 0,
    "duplicate_count": 0,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:18081")
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/staging-smoke.json")
    args = parser.parse_args()
    parsed = urlsplit(args.base)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("staging smoke tests are restricted to an HTTP loopback address")
    if parsed.path or parsed.query or parsed.fragment:
        parser.error("--base must contain only a loopback origin")
    if not args.output.resolve().is_relative_to((ROOT / ".cache").resolve()):
        parser.error("smoke receipts must stay beneath the ignored .cache directory")
    return args


def request_json(url: str, *, data: bytes | None = None, headers: dict[str, str] | None = None) -> dict:
    request = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(request, timeout=5) as response:
        if response.status not in {200, 202}:
            raise AssertionError(f"unexpected HTTP status {response.status}")
        return json.load(response)


def main() -> None:
    args = parse_args()
    base = args.base.rstrip("/")
    prefix = base + "/api/csv-pipeline/v1"

    health = request_json(base + "/api/health")
    assert health == {"status": "ok", "mode": "fixture"}, "fixture API health check failed"

    csv_path = ROOT / "data/fixtures/csv_pipeline/clean.csv"
    upload = request_json(
        prefix + "/uploads",
        data=csv_path.read_bytes(),
        headers={
            "Content-Type": "text/csv",
            "Origin": base,
            "X-FraudLens-Client": "csv-ui-v1",
            "Idempotency-Key": str(uuid4()),
            "X-CSV-Schema": "csv-transactions-v1",
            "X-Synthetic-Data": "true",
        },
    )

    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        job = request_json(prefix + "/jobs/" + upload["job_id"])
        if job["status"] == "succeeded":
            break
        if job["status"] not in {"queued", "running"}:
            raise AssertionError(f"synthetic staging job ended as {job['status']}")
        time.sleep(0.25)
    else:
        raise AssertionError("synthetic staging upload did not finish within 45 seconds")

    quality = request_json(prefix + "/datasets/" + job["dataset_id"] + "/quality")
    counts = quality["counts"]
    if counts != EXPECTED_COUNTS:
        raise AssertionError(f"synthetic staging quality counts differed: {counts}")

    receipt = {
        "scope": "disposable fixture staging smoke; synthetic data only",
        "health": "ok",
        "job_status": job["status"],
        "quality_counts": counts,
        "synthetic_end_to_end": True,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
