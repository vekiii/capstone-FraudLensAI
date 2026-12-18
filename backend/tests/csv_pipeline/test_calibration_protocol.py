"""T038 intended-RED tests for the isolated US4 calibration boundary.

All IDs, label values, hashes, and authorization references here are invented
test values. Nothing in this module opens application or restricted data.

The planned protocol boundary exports ``freeze_protocol``,
``validate_partition_ids``, ``join_labels``, ``reject_consumed_targets``, and
``validate_support``. Resolve it at test time so the intended RED is reported
as missing behavior rather than a collection/import error.
"""

from __future__ import annotations

import importlib

import pytest


def _protocol_api():
    try:
        return importlib.import_module("fraudlens.csv_pipeline.calibration_protocol")
    except ModuleNotFoundError as exc:
        if exc.name != "fraudlens.csv_pipeline.calibration_protocol":
            raise
        pytest.fail(
            "missing functionality: restricted calibration protocol is not implemented"
        )


def _require(api, name):
    value = getattr(api, name, None)
    assert callable(value), f"missing calibration protocol behavior: {name}"
    return value


def _frozen_protocol(**overrides):
    document = {
        "protocol_id": "fixture-protocol-v1",
        "algorithm": {
            "name": "sigmoid_on_logit",
            "epsilon": 1e-12,
            "C": 1e6,
            "solver": "lbfgs",
            "max_iter": 1000,
            "tol": 1e-8,
            "class_weight": None,
            "fit_intercept": True,
            "random_state": 42,
        },
        "minimum_support": {"eligible": 1000, "positive": 20, "negative": 20},
        "fit_end_utc": "2024-01-31T23:59:59Z",
        "eval_start_utc": "2024-02-01T00:00:00Z",
        "reliability_bins": 10,
        "raw_threshold": 0.2489517623052024,
        "acceptance": {
            "positive_slope": True,
            "brier_tolerance": 1e-12,
            "log_loss_tolerance": 1e-12,
            "activation": "explicit_operator_acceptance_new_release",
        },
        "authorization_ref": "invented-test-authorization-only",
    }
    document.update(overrides)
    return _require(_protocol_api(), "freeze_protocol")(document)


def test_protocol_freeze_is_closed_and_pins_the_declared_method():
    api = _protocol_api()
    freeze = _require(api, "freeze_protocol")
    protocol = _frozen_protocol()
    document = protocol.to_document()
    assert document["algorithm"]["name"] == "sigmoid_on_logit"
    assert document["algorithm"]["epsilon"] == 1e-12
    assert document["minimum_support"] == {"eligible": 1000, "positive": 20, "negative": 20}
    assert document["reliability_bins"] == 10
    assert document["raw_threshold"] == 0.2489517623052024
    assert protocol.protocol_digest == freeze(document).protocol_digest

    with pytest.raises((TypeError, ValueError), match="unknown|extra|field|protocol"):
        freeze({**document, "unreviewed_method": "isotonic"})

    with pytest.raises((TypeError, ValueError), match="chronolog|cutoff|fit.*eval|time"):
        freeze({**document, "fit_end_utc": "2024-02-01T00:00:00Z"})


@pytest.mark.parametrize(
    "fit_ids,eval_ids,base_ids",
    [
        ({"fit-1"}, {"fit-1"}, set()),
        ({"base-1"}, {"eval-1"}, {"base-1"}),
        ({"fit-1"}, {"base-2"}, {"base-2"}),
    ],
)
def test_fit_eval_targets_are_disjoint_from_each_other_and_base_fit_selection(
    fit_ids, eval_ids, base_ids
):
    validate = _require(_protocol_api(), "validate_partition_ids")
    with pytest.raises((TypeError, ValueError), match="overlap|disjoint|independent"):
        validate(
            fit_target_ids=fit_ids,
            eval_target_ids=eval_ids,
            base_fit_selection_ids=base_ids,
        )


def test_one_to_one_label_join_is_exact_and_preserves_prediction_order():
    join = _require(_protocol_api(), "join_labels")
    predictions = [
        {"event_id": "fixture-2", "raw_score": 0.7},
        {"event_id": "fixture-1", "raw_score": 0.2},
    ]
    invented_labels = [
        {"event_id": "fixture-1", "label": 0},
        {"event_id": "fixture-2", "label": 1},
    ]
    result = join(predictions, invented_labels)
    assert [(row.event_id, row.label) for row in result] == [
        ("fixture-2", 1), ("fixture-1", 0)
    ]


@pytest.mark.parametrize(
    "labels",
    [
        [{"event_id": "fixture-1", "label": 0}, {"event_id": "fixture-1", "label": 1}],
        [{"event_id": "fixture-1", "label": 0}],
        [
            {"event_id": "fixture-1", "label": 0},
            {"event_id": "fixture-2", "label": 1},
            {"event_id": "fixture-extra", "label": 0},
        ],
        [{"event_id": "fixture-1", "label": True}, {"event_id": "fixture-2", "label": 1}],
        [{"event_id": "fixture-1", "label": 2}, {"event_id": "fixture-2", "label": 1}],
        [{"event_id": "fixture-1", "label": 0, "account_number": "synthetic-secret"},
         {"event_id": "fixture-2", "label": 1}],
    ],
)
def test_join_rejects_duplicate_missing_extra_invalid_or_open_schema_labels(labels):
    join = _require(_protocol_api(), "join_labels")
    predictions = [
        {"event_id": "fixture-1", "raw_score": 0.2},
        {"event_id": "fixture-2", "raw_score": 0.7},
    ]
    with pytest.raises((TypeError, ValueError), match="label|join|duplicate|missing|extra|schema"):
        join(predictions, labels)


def test_reused_validation_and_consumed_holdout_targets_are_rejected():
    reject = _require(_protocol_api(), "reject_consumed_targets")
    with pytest.raises((TypeError, ValueError), match="consumed|ineligible|holdout|validation"):
        reject(
            target_ids={"new-fit-1", "consumed-test-001"},
            consumed_target_ids={"consumed-test-001"},
            reused_validation_ids={"reused-validation-001"},
        )


def test_label_execution_is_refused_without_explicit_authorization():
    api = _protocol_api()
    protocol = _frozen_protocol()
    authorize = _require(api, "require_execution_authorization")
    with pytest.raises((PermissionError, TypeError, ValueError), match="authoriz|permission|approval"):
        authorize(protocol, authorization_record=None)


@pytest.mark.parametrize(
    "labels",
    [
        [{"event_id": f"fit-{i}", "label": int(i % 2 == 0)} for i in range(999)],
        [{"event_id": f"fit-{i}", "label": int(i == 0)} for i in range(1000)],
        [{"event_id": f"fit-{i}", "label": int(i < 19)} for i in range(1000)],
        [{"event_id": f"fit-{i}", "label": int(i >= 981)} for i in range(1000)],
    ],
)
def test_fit_and_eval_support_below_c7_is_ineligible(labels):
    check = _require(_protocol_api(), "validate_support")
    with pytest.raises((TypeError, ValueError), match="support|eligible|positive|negative"):
        check(labels, minimum_eligible=1000, minimum_positive=20, minimum_negative=20)


def test_operational_csv_rejects_invented_labels_without_echoing_them(caplog):
    from fraudlens.csv_pipeline.ingestion import FileFailure, parse_csv

    body = (
        "event_id,timestamp,sender_bank,sender_account,receiver_bank,receiver_account,"
        "amount_received,receiving_currency,amount_paid,payment_currency,payment_format,label\n"
        "fixture-1,2024-01-01T00:00:00Z,BANK-A,ACCT-A,BANK-B,ACCT-B,1,USD,1,USD,TRANSFER,"
        "invented-label-sentinel\n"
    ).encode("ascii")
    with pytest.raises(FileFailure, match="FORBIDDEN_COLUMN") as error:
        parse_csv(body)
    assert "invented-label-sentinel" not in str(error.value)
    assert "invented-label-sentinel" not in caplog.text


def test_invented_restricted_labels_do_not_reach_feature_or_public_row_api(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from fraudlens.main import create_app

    monkeypatch.setenv("CSV_PIPELINE_ENABLED", "true")
    monkeypatch.setenv("CSV_PIPELINE_DATABASE", str(tmp_path / "pipeline.sqlite"))
    monkeypatch.setenv("CSV_PIPELINE_STORAGE_ROOT", str(tmp_path / "blobs"))
    body = (
        "event_id,timestamp,sender_bank,sender_account,receiver_bank,receiver_account,"
        "amount_received,receiving_currency,amount_paid,payment_currency,payment_format\n"
        "fixture-a,2024-01-01T00:00:00Z,BANK-A,ACCT-A,BANK-B,ACCT-B,1,USD,1,USD,TRANSFER\n"
        "fixture-b,2024-01-02T00:00:00Z,BANK-A,ACCT-A,BANK-B,ACCT-B,2,USD,2,USD,TRANSFER\n"
    ).encode("ascii")
    invented_restricted_labels = [
        {"event_id": "fixture-a", "label": 0, "test_only_value": "restricted-label-sentinel"},
        {"event_id": "fixture-b", "label": 1, "test_only_value": "restricted-label-sentinel"},
    ]
    assert len(invented_restricted_labels) == 2

    with TestClient(create_app()) as client:
        uploaded = client.post(
            "/api/csv-pipeline/v1/uploads",
            content=body,
            headers={
                "content-type": "text/csv",
                "origin": "http://127.0.0.1:5173",
                "x-fraudlens-client": "csv-ui-v1",
                "idempotency-key": "invented-label-boundary",
                "x-csv-schema": "csv-transactions-v1",
                "x-synthetic-data": "true",
            },
        )
        assert uploaded.status_code == 202
        from fraudlens.csv_pipeline.settings import load_settings
        from fraudlens.csv_pipeline.worker import CsvPipelineWorker

        worker = CsvPipelineWorker.from_settings(load_settings())
        assert worker.run_once()
        job = client.get(f"/api/csv-pipeline/v1/jobs/{uploaded.json()['job_id']}")
        assert job.json()["status"] == "succeeded"
        dataset_id = job.json()["dataset_id"]
        prep = client.post(
            f"/api/csv-pipeline/v1/datasets/{dataset_id}/preparations",
            json={
                "coverage_start_utc": "2024-01-01T00:00:00Z",
                "coverage_end_utc": "2024-01-02T00:00:00Z",
                "continuous": True,
                "synthetic": True,
            },
            headers={
                "content-type": "application/json",
                "origin": "http://127.0.0.1:5173",
                "x-fraudlens-client": "csv-ui-v1",
                "idempotency-key": "invented-label-preparation",
            },
        )
        assert prep.status_code == 202
        assert worker.run_once()

        rows = client.get(
            f"/api/csv-pipeline/v1/datasets/{dataset_id}/rows?offset=0&limit=10"
        )
        features = client.get(
            f"/api/csv-pipeline/v1/runs/{prep.json()['run_id']}/features?offset=0&limit=10"
        )
        assert rows.status_code == features.status_code == 200
        public_text = rows.text + features.text + job.text + prep.text
        assert "label" not in public_text.lower()
        assert "restricted-label-sentinel" not in public_text
