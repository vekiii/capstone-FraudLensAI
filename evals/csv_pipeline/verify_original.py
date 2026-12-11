"""Local original-model/browser drill on fresh ignored state; no labels or fitting.

Run with the locked environment, PYTHONPATH=backend/src, after building web/dist:
python evals/csv_pipeline/verify_original.py --browser <installed Chrome executable>
The supplied original model must already exist at its pinned local path.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fraudlens.csv_pipeline.blobs import BlobStore
from fraudlens.csv_pipeline.lineage import resolve_prediction_lineage
from fraudlens.csv_pipeline.registry import activate_release, register_model, rollback_release
from fraudlens.csv_pipeline.repository import CsvPipelineRepository
from fraudlens.data.features import FEATURE_ORDER, FEATURE_VERSION
from fraudlens.scoring.artifacts import TrustedArtifact
from fraudlens.scoring.model_scorer import (
    MANIFEST_SHA256,
    MODEL_SHA256,
    PROTOCOL_SHA256,
    SOURCE_SHA256,
)
from fraudlens.training.resource_guard import process_tree_rss_bytes


def owned_tree_rss(pid):
    """Sum RSS only for this owned root and descendants, including Windows."""
    if os.name != "nt":
        return process_tree_rss_bytes(pid)
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    kernel = ctypes.windll.kernel32
    kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    if snapshot == ctypes.c_void_p(-1).value:
        raise OSError("process snapshot unavailable")
    children = {}
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(entry)
        available = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while available:
            children.setdefault(entry.th32ParentProcessID, []).append(entry.th32ProcessID)
            available = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    pending, total = [pid], 0
    while pending:
        current = pending.pop()
        total += process_tree_rss_bytes(current)
        pending.extend(children.get(current, ()))
    return total


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", required=True, type=Path)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    work = root / ".cache" / ("original-model-drill-" + str(time.time_ns()))
    work.mkdir(parents=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "PYTHONPATH": str(root / "backend/src"),
        "APP_MODE": "fixture",
        "INVESTIGATION_ENABLED": "false",
        "CSV_PIPELINE_ENABLED": "true",
        "CSV_PIPELINE_DATABASE": str(work / "pipeline.sqlite"),
        "CSV_PIPELINE_STORAGE_ROOT": str(work / "blobs"),
        "CSV_PIPELINE_WEB_ROOT": str(root / "web/dist"),
        "CSV_PIPELINE_ALLOWED_ORIGINS": base,
    }
    repo = CsvPipelineRepository(work / "pipeline.sqlite", BlobStore(work / "blobs"))
    repo.initialize()
    bundle = (
        root
        / "data/eval/ibm-day-lightgbm-unweighted-freeze-001/artifacts/selected-unweighted-lightgbm"
    )
    trusted = TrustedArtifact(
        MANIFEST_SHA256, SOURCE_SHA256, PROTOCOL_SHA256, FEATURE_VERSION, FEATURE_ORDER
    )
    release = register_model(
        repo,
        repo.blob_store,
        bundle,
        release_id="original-drill-base",
        trusted=trusted,
        expected_model_sha256=MODEL_SHA256,
    )
    activate_release(repo, release.release_id, expected_revision=0)
    processes, logs = [], []
    resource_roots = {}
    measurements = {
        "worker": {"sampled_peak_rss_sum_bytes": 0, "samples": 0},
        "browser": {"sampled_peak_rss_sum_bytes": 0, "samples": 0},
    }
    sampler_stop = threading.Event()

    def sample():
        while not sampler_stop.wait(0.1):
            for name, process in list(resource_roots.items()):
                if process.poll() is not None:
                    continue
                try:
                    rss = owned_tree_rss(process.pid)
                    value = measurements[name]
                    value["sampled_peak_rss_sum_bytes"] = max(
                        value["sampled_peak_rss_sum_bytes"], rss
                    )
                    value["samples"] += 1
                except OSError, RuntimeError:
                    # A process may exit during enumeration; never infer zero usage.
                    pass

    sampler = threading.Thread(target=sample, daemon=True)
    sampler.start()
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

    def start(name, command):
        log = (work / (name + ".log")).open("a", encoding="utf-8")
        logs.append(log)
        process = subprocess.Popen(
            command,
            cwd=root,
            env=env,
            stdout=log,
            stderr=log,
            creationflags=flags,
            start_new_session=os.name != "nt",
        )
        processes.append(process)
        if name in measurements:
            resource_roots[name] = process
        return process

    def stop(process):
        process.terminate()
        process.wait(timeout=10)

    def crash_tree(process):
        # Only the worker PID created by this drill and its descendants.
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                check=True,
                capture_output=True,
                creationflags=flags,
            )
        else:
            import signal

            os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=10)

    def api(path, value=None, headers=None):
        content = json.dumps(value).encode() if isinstance(value, dict) else value
        request = urllib.request.Request(
            base + "/api/csv-pipeline/v1" + path,
            data=content,
            headers={
                "origin": base,
                "x-fraudlens-client": "csv-ui-v1",
                "idempotency-key": str(uuid4()),
                "content-type": "application/json",
                **(headers or {}),
            },
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.load(response)

    def wait_job(identifier):
        end = time.monotonic() + 120
        while time.monotonic() < end:
            job = api("/jobs/" + identifier)
            if job["status"] == "succeeded":
                return job
            if job["status"] in {"failed", "blocked"}:
                raise RuntimeError("drill job failed: " + str(job.get("reason")))
            time.sleep(0.2)
        raise RuntimeError("drill stage exceeded deadline")

    def upload(count=1001, amount=1):
        header = (root / "data/fixtures/csv_pipeline/clean.csv").read_text().splitlines()[0]
        records = ["history,2024-01-01T00:00:00Z,b1,a1,b2,a2,1,Euro,1,Euro,Wire"]
        records += [
            f"drill-{i},2024-01-02T12:00:00Z,b1,a1,b2,a2,{amount},Euro,{amount},Euro,Wire"
            for i in range(count - 1)
        ]
        source = ("\n".join([header, *records]) + "\n").encode()
        start_time = time.monotonic()
        receipt = api(
            "/uploads",
            source,
            {
                "content-type": "text/csv",
                "x-csv-schema": "csv-transactions-v1",
                "x-synthetic-data": "true",
                "x-upload-filename": "drill.csv",
            },
        )
        uploaded = time.monotonic()
        job = wait_job(receipt["job_id"])
        quality = api("/datasets/" + job["dataset_id"] + "/quality")
        return (
            receipt["job_id"],
            job["dataset_id"],
            quality,
            time.monotonic() - uploaded,
            uploaded - start_time,
        )

    def prepare(dataset):
        receipt = api(
            "/datasets/" + dataset + "/preparations",
            {
                "coverage_start_utc": "2024-01-01T00:00:00Z",
                "coverage_end_utc": "2024-01-03T00:00:00Z",
                "continuous": True,
                "synthetic": True,
            },
        )
        wait_job(receipt["job_id"])
        return receipt["run_id"]

    receipt = {
        "scope": "original native model with invented label-free CSV; no effectiveness evaluation",
        "platform": platform.platform(),
        "python": platform.python_version(),
        "checks": [],
        "status": "running",
    }
    try:
        app_command = [
            sys.executable,
            "-m",
            "uvicorn",
            "fraudlens.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--no-access-log",
        ]
        app = start("app", app_command)
        worker_command = [
            sys.executable,
            "-m",
            "fraudlens.csv_pipeline.cli",
            "worker",
            "--poll-seconds",
            ".2",
        ]
        worker = start("worker", worker_command)
        for _ in range(100):
            try:
                api("/releases")
                break
            except OSError, ValueError:
                time.sleep(0.2)
        else:
            raise RuntimeError("isolated app did not start")
        stable_job, stable_dataset, _, _, _ = upload()
        baseline = prepare(stable_dataset)
        shifted_job, _, _, _, _ = upload(amount=1000)
        reference_id = str(uuid4())
        manifest = json.loads((bundle / "manifest.json").read_text())
        repo.register_monitoring_reference(
            reference_id=reference_id,
            preparation_id=baseline,
            vocabularies={
                "current_payment_currency": manifest["currency_vocabulary"][:-1],
                "current_payment_format": manifest["format_vocabulary"][:-1],
            },
            approval_ref="invented-drill-reference",
        )
        _, _, quality, seconds, transfer = upload(count=10000)
        assert quality["counts"]["accepted_count"] == 10000
        assert seconds <= 30, "10k quality report exceeded 30 seconds after upload"
        receipt["quality_10000"] = {
            "seconds_after_submission": seconds,
            "submission_seconds": transfer,
            "accepted_count": 10000,
        }
        # Reversible missing-source fault in this drill's own blob store only.
        stop(worker)
        retry_source = (root / "data/fixtures/csv_pipeline/clean.csv").read_bytes()
        retry_job = api(
            "/uploads",
            retry_source,
            {
                "content-type": "text/csv",
                "x-csv-schema": "csv-transactions-v1",
                "x-synthetic-data": "true",
                "x-upload-filename": "retry.csv",
            },
        )
        blob_path = repo.blob_store.path_for(hashlib.sha256(retry_source).hexdigest()).resolve()
        backup_path = (work / "retry-source-backup").resolve()
        assert blob_path.is_relative_to(work.resolve()) and backup_path.is_relative_to(
            work.resolve()
        )
        blob_path.rename(backup_path)
        try:
            worker = start("worker", worker_command)
            for _ in range(150):
                failed = api("/jobs/" + retry_job["job_id"])
                if failed["status"] == "failed":
                    break
                time.sleep(0.2)
            else:
                raise RuntimeError("missing-source failure did not publish")
            assert failed["reason"] == "SOURCE_UNAVAILABLE"
        finally:
            backup_path.rename(blob_path)
        scenario = {
            "releaseId": release.release_id,
            "retryJobId": retry_job["job_id"],
            "stableJobId": stable_job,
            "shiftedJobId": shifted_job,
            "referenceId": reference_id,
            "recoverySignal": str(work / "recovery"),
        }
        (work / "scenario.json").write_text(json.dumps(scenario))
        browser = start(
            "browser",
            [
                "node",
                "evals/csv_pipeline/browser.ts",
                "--base",
                base,
                "--browser",
                str(args.browser),
                "--scenario-json",
                str(work / "scenario.json"),
                "--output",
                str(work / "browser.json"),
            ],
        )
        deadline, stopped = time.monotonic() + 175, False
        recovery_stage, crashed_job, lease_end = "waiting", None, None
        while browser.poll() is None and time.monotonic() < deadline:
            if (work / "recovery.stop").exists() and not stopped:
                stop(worker)
                stopped = True
                (work / "recovery.stopped").write_text("owned worker stopped")
            if stopped and (work / "recovery.resume").exists() and recovery_stage == "waiting":
                worker = start("worker", worker_command)
                recovery_stage = "claiming"
            if recovery_stage == "claiming":
                with repo.connection() as connection:
                    job = connection.execute(
                        "SELECT j.id,l.lease_until_utc FROM jobs j JOIN execution_lease l ON l.job_id=j.id "
                        "WHERE j.kind='monitoring' AND j.status='running'"
                    ).fetchone()
                if job is not None:
                    crashed_job = job["id"]
                    lease_end = datetime.fromisoformat(
                        job["lease_until_utc"].replace("Z", "+00:00")
                    )
                    crash_tree(worker)
                    recovery_stage = "expired_wait"
            if recovery_stage == "expired_wait" and datetime.now(timezone.utc) > lease_end:
                worker = start("worker", worker_command)
                recovery_stage = "restarted"
            time.sleep(0.1)
        if browser.poll() is None:
            stop(browser)
        assert browser.returncode == 0, "browser drill failed; inspect isolated browser receipt"
        receipt["browser"] = json.loads((work / "browser.json").read_text())
        quality_retry = repo.get_job_details(retry_job["job_id"])
        assert quality_retry["status"] == "succeeded" and quality_retry["attempt"] == 2
        receipt["quality_retry"] = {
            "status": quality_retry["status"],
            "attempt": quality_retry["attempt"],
        }
        recovered = repo.get_job_details(crashed_job)
        assert recovered["status"] == "succeeded" and recovered["attempt"] == 2
        receipt["lease_recovery"] = {
            "job_id": crashed_job,
            "attempt": recovered["attempt"],
            "lease_end_utc": lease_end.isoformat(),
            "status": recovered["status"],
        }
        with repo.connection() as connection:
            reports = connection.execute(
                "SELECT id FROM monitoring_reports ORDER BY created_at_utc,id"
            ).fetchall()
        summaries = []
        for row in reports:
            report = repo.get_monitoring_report(row[0])["report"]
            assert report["reference_count"] == report["target_count"] == 1000
            summaries.append(
                {
                    "warning": report["warning"],
                    "semantic_digest": report["semantic_digest"],
                    "policy_version": report["policy_version"],
                    "distances": {
                        name: field["distance"] for name, field in report["fields"].items()
                    },
                }
            )
        assert len(summaries) == 2 and [s["warning"] for s in summaries] == [False, True]
        assert all(value == 0 for value in summaries[0]["distances"].values())
        assert summaries[1]["distances"]["current_amount_paid_log1p"] == 1
        receipt["monitoring"] = summaries
        receipt["checks"].append(
            "actual worker stop, queued browser request and restart completion"
        )
        with repo.connection() as connection:
            runs = connection.execute(
                "SELECT id FROM prediction_runs WHERE status='succeeded'"
            ).fetchall()
        assert len(runs) == 1
        run_id = runs[0][0]
        before = resolve_prediction_lineage(repo, run_id)
        predictions = repo.get_prediction_semantic_snapshot(run_id)
        stop(app)
        app = start("app", app_command)
        for _ in range(100):
            try:
                after = api("/prediction-runs/" + run_id + "/lineage")
                break
            except OSError:
                time.sleep(0.2)
        else:
            raise RuntimeError("app restart did not recover")
        assert before == after
        assert predictions == repo.get_prediction_semantic_snapshot(run_id)
        temporary = register_model(
            repo,
            repo.blob_store,
            bundle,
            release_id="original-drill-temporary",
            trusted=trusted,
            expected_model_sha256=MODEL_SHA256,
        )
        activate_release(repo, temporary.release_id, expected_revision=1)
        rollback_release(repo, release.release_id, expected_revision=2)
        assert repo.get_prediction_request(run_id)["release_id"] == release.release_id
        assert predictions == repo.get_prediction_semantic_snapshot(run_id)
        receipt["checks"].append(
            "semantic replay after real API restart; verified release activation/rollback preserves predictions"
        )
        receipt["original_hash_unchanged"] = (
            hashlib.sha256((bundle / "model.txt").read_bytes()).hexdigest() == MODEL_SHA256
        )
        assert measurements["worker"]["samples"] > 0 and measurements["browser"]["samples"] > 0
        assert measurements["worker"]["sampled_peak_rss_sum_bytes"] <= 1024**3
        receipt["resources"] = {
            "sampling_interval_seconds": 0.1,
            "measurements": measurements,
            "scope": "sampled sum of root/descendant RSS; shared pages may be counted multiple times; not an absolute peak guarantee",
            "cpu": platform.processor(),
        }
        receipt["status"] = "passed"
    except Exception as exc:
        receipt["status"] = "failed"
        receipt["error_class"] = type(exc).__name__
        raise
    finally:
        sampler_stop.set()
        sampler.join(timeout=5)
        for process in reversed(processes):
            if process.poll() is None:
                stop(process)
        for log in logs:
            log.close()
        (work / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
        print(json.dumps({"receipt": str(work / "receipt.json"), "status": receipt["status"]}))


if __name__ == "__main__":
    main()
