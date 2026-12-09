"""T025 HTTP and immutable prediction publication checks with synthetic model bytes."""

import hashlib
from contextlib import contextmanager

from fastapi.testclient import TestClient

from fraudlens.csv_pipeline.registry import register_model
from fraudlens.data.features import FEATURE_ORDER, FEATURE_VERSION
from fraudlens.main import create_app
from fraudlens.scoring.artifacts import ArtifactMetadata, TrustedArtifact, write_artifact

HEADER = (
    b"event_id,timestamp,sender_bank,sender_account,receiver_bank,receiver_account,"
    b"amount_received,receiving_currency,amount_paid,payment_currency,payment_format\n"
)
MODEL = b"synthetic bytes only; no native model parsing in this test"
SOURCE, PROTOCOL = "a" * 64, "b" * 64


def _event(event, timestamp):
    return f"{event},{timestamp},BANK-A,ACCT-1,BANK-B,ACCT-2,5,USD,5,USD,TRANSFER\n".encode()


def _headers(key):
    return {
        "content-type": "text/csv",
        "origin": "http://127.0.0.1:5173",
        "x-fraudlens-client": "csv-ui-v1",
        "idempotency-key": key,
        "x-csv-schema": "csv-transactions-v1",
        "x-synthetic-data": "true",
    }


@contextmanager
def _client(monkeypatch, tmp_path):
    monkeypatch.setenv("CSV_PIPELINE_ENABLED", "true")
    monkeypatch.setenv("CSV_PIPELINE_DATABASE", str(tmp_path / "pipeline.sqlite"))
    monkeypatch.setenv("CSV_PIPELINE_STORAGE_ROOT", str(tmp_path / "blobs"))
    with TestClient(create_app()) as client:
        yield client


def _prepare(client, monkeypatch, tmp_path):
    from fraudlens.csv_pipeline.settings import load_settings
    from fraudlens.csv_pipeline.worker import CsvPipelineWorker

    upload = client.post(
        "/api/csv-pipeline/v1/uploads",
        content=HEADER
        + _event("early", "2024-01-01T00:00:00Z")
        + _event("ready", "2024-01-02T00:00:00Z"),
        headers=_headers("upload"),
    )
    assert upload.status_code == 202
    worker = CsvPipelineWorker.from_settings(load_settings())
    assert worker.run_once()
    dataset = client.get(f"/api/csv-pipeline/v1/jobs/{upload.json()['job_id']}").json()[
        "dataset_id"
    ]
    prep = client.post(
        f"/api/csv-pipeline/v1/datasets/{dataset}/preparations",
        json={
            "coverage_start_utc": "2024-01-01T00:00:00Z",
            "coverage_end_utc": "2024-01-02T00:00:00Z",
            "continuous": True,
            "synthetic": True,
        },
        headers={**_headers("prep"), "content-type": "application/json"},
    )
    assert prep.status_code == 202 and worker.run_once()
    repository = client.app.state.csv_pipeline_repository
    store = repository.blob_store
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    digest = write_artifact(
        incoming,
        "candidate",
        MODEL,
        ArtifactMetadata(
            feature_version=FEATURE_VERSION,
            feature_order=FEATURE_ORDER,
            currency_vocabulary=("USD", "__UNKNOWN__"),
            format_vocabulary=("TRANSFER", "__UNKNOWN__"),
            source_sha256=SOURCE,
            protocol_sha256=PROTOCOL,
            code_revision="abc1234",
            seed=42,
            threshold=0.2489517623052024,
            threshold_method="validation-positive-f1-v1",
            validation_metrics={"f1": 0.5, "average_precision": 0.6},
        ),
    )
    monkeypatch.setattr(
        "fraudlens.csv_pipeline.registry.VerifiedVectorPredictor.load", lambda *a, **k: object()
    )
    release = register_model(
        repository,
        store,
        incoming / "candidate",
        release_id="synthetic-test",
        trusted=TrustedArtifact(digest, SOURCE, PROTOCOL, FEATURE_VERSION, FEATURE_ORDER),
        expected_model_sha256=hashlib.sha256(MODEL).hexdigest(),
    )
    return prep.json()["run_id"], repository, store, release, worker


class _Predictor:
    def __init__(self, score=0.2489517623052024):
        self.score = score

    def predict(self, features):
        return self.score


def test_prediction_request_publishes_immutable_scores_and_read_page(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        prep_id, repository, store, release, _ = _prepare(client, monkeypatch, tmp_path)
        queued = client.post(
            f"/api/csv-pipeline/v1/runs/{prep_id}/predictions",
            json={"release_id": release.release_id},
            headers={**_headers("predict"), "content-type": "application/json"},
        )
        assert queued.status_code == 202
        receipt = queued.json()
        assert (
            client.get(
                f"/api/csv-pipeline/v1/prediction-runs/{receipt['prediction_run_id']}/predictions"
            ).status_code
            == 409
        )
        lease = repository.claim_next()
        assert lease is not None and str(lease.job_id) == receipt["job_id"]
        repository.fail_execution(lease, reason="MODEL_UNAVAILABLE")
        assert (
            client.get(
                f"/api/csv-pipeline/v1/prediction-runs/{receipt['prediction_run_id']}/predictions"
            ).status_code
            == 409
        )
        retried = client.post(
            f"/api/csv-pipeline/v1/jobs/{receipt['job_id']}/retry",
            json={},
            headers={**_headers("retry-prediction"), "content-type": "application/json"},
        )
        assert retried.status_code == 202 and retried.json()["status"] == "queued"
        duplicate = client.post(
            f"/api/csv-pipeline/v1/runs/{prep_id}/predictions",
            json={"release_id": release.release_id},
            headers={**_headers("predict"), "content-type": "application/json"},
        )
        assert (
            duplicate.status_code == 202
            and duplicate.json()["prediction_run_id"] == receipt["prediction_run_id"]
        )
        lease = repository.claim_next()
        assert lease is not None and str(lease.job_id) == receipt["job_id"]
        from fraudlens.csv_pipeline.worker import _predict_preparation

        assert _predict_preparation(repository, store, lease, _Predictor())
        page_response = client.get(
            f"/api/csv-pipeline/v1/prediction-runs/{receipt['prediction_run_id']}/predictions"
        )
        assert page_response.status_code == 200
        page = page_response.json()
        assert page["total"] == 1
        item = page["items"][0]
        assert item["event_id"] == "ready" and item["raw_risk_score"] == 0.2489517623052024
        assert item["review_status"] == "review_recommended"
        assert item["calibrated_score"] is None and item["calibration_status"] == "unavailable"
        assert item["synthetic_data"] is True and "label" not in item
        assert len(item["input_digest"]) == len(item["config_digest"]) == 64
        assert len(item["code_digest"]) == len(item["environment_digest"]) == 64
        assert "raw_score" not in item and "record_number" not in item
        assert len(item["prediction_id"]) > 10
        with repository.connection() as connection:
            assert connection.execute("SELECT count(*) FROM predictions").fetchone()[0] == 1
            row = connection.execute(
                "SELECT predictions_blob_digest FROM prediction_runs"
            ).fetchone()
        assert store.read(row["predictions_blob_digest"])


def test_prediction_route_rejects_ineligible_and_unknown_request_fields(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        body = HEADER + _event("only-warmup", "2024-01-01T00:00:00Z")
        upload = client.post("/api/csv-pipeline/v1/uploads", content=body, headers=_headers("u"))
        from fraudlens.csv_pipeline.settings import load_settings
        from fraudlens.csv_pipeline.worker import CsvPipelineWorker

        worker = CsvPipelineWorker.from_settings(load_settings())
        worker.run_once()
        dataset = client.get(f"/api/csv-pipeline/v1/jobs/{upload.json()['job_id']}").json()[
            "dataset_id"
        ]
        prep = client.post(
            f"/api/csv-pipeline/v1/datasets/{dataset}/preparations",
            json={
                "coverage_start_utc": "2024-01-01T00:00:00Z",
                "coverage_end_utc": "2024-01-01T00:00:00Z",
                "continuous": False,
                "synthetic": True,
            },
            headers={**_headers("p"), "content-type": "application/json"},
        )
        worker.run_once()
        response = client.post(
            f"/api/csv-pipeline/v1/runs/{prep.json()['run_id']}/predictions",
            json={"release_id": "missing", "extra": True},
            headers={**_headers("predict"), "content-type": "application/json"},
        )
        assert response.status_code == 422
        response = client.post(
            f"/api/csv-pipeline/v1/runs/{prep.json()['run_id']}/predictions",
            json={"release_id": "missing"},
            headers={**_headers("predict2"), "content-type": "application/json"},
        )
        assert response.status_code == 409
        assert client.get("/api/csv-pipeline/v1/operations").json()["queue_size"] == 0
