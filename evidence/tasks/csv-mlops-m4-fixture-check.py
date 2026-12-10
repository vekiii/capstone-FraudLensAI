"""T044 deterministic invented-value diagnostic; never load real artifacts/labels.

Run from repository root with PYTHONPATH=backend/src using the locked runtime.
Only coefficient mapping is fitted. These results are software checks, not
effectiveness measurements. The publication probe checks serialization only;
authorized publication and actual dataset execution are separate gates.
"""
from __future__ import annotations

import hashlib
import json
import math
import tempfile
from pathlib import Path

from fraudlens.csv_pipeline.calibration import fit_sigmoid_mapping
from fraudlens.csv_pipeline.calibration_protocol import validate_partition_ids
from fraudlens.csv_pipeline.evaluation import evaluate_frozen_predictions
from fraudlens.csv_pipeline.repository import _safe_evaluation_json


def main() -> int:
    fit_scores = [0.001 + (i / 999) * 0.998 for i in range(1000)]
    fit_labels = [int((i % 100) < (10 + int(i / 100) * 8)) for i in range(1000)]
    eval_scores = [0.002 + (i / 999) * 0.996 for i in range(1000)]
    eval_labels = [int(((i + 37) % 100) < (12 + int(i / 100) * 7)) for i in range(1000)]
    validate_partition_ids(
        fit_target_ids=[f'invented-fit-{i}' for i in range(1000)],
        eval_target_ids=[f'invented-eval-{i}' for i in range(1000)],
        base_fit_selection_ids=['invented-base-selection'],
    )
    # A local dummy file proves only that this diagnostic leaves its mock bytes
    # unchanged. It cannot prove original-model immutability or actual lineage.
    cache = Path('.cache/t044-fixture')
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as temporary:
        base = Path(temporary) / 'invented-base.txt'
        base.write_bytes(b'T044 invented inert base bytes; not a detector artifact')
        before = hashlib.sha256(base.read_bytes()).hexdigest()
        coefficients = fit_sigmoid_mapping(fit_scores, fit_labels)
        calibrated = coefficients.apply(eval_scores)
        after = hashlib.sha256(base.read_bytes()).hexdigest()
    report = evaluate_frozen_predictions(
        labels=eval_labels, raw_scores=eval_scores, calibrated_scores=calibrated,
        base_hashes_before={'model': before}, base_hashes_after={'model': after},
    )
    # Independent arithmetic reference for loss calculations, not report-derived.
    for side, scores in (('raw', eval_scores), ('calibrated', calibrated)):
        clipped = [min(1 - 1e-12, max(1e-12, value)) for value in scores]
        brier = math.fsum((score - label) ** 2 for score, label in zip(clipped, eval_labels, strict=True)) / 1000
        loss = -math.fsum(label * math.log(score) + (1 - label) * math.log1p(-score)
                          for score, label in zip(clipped, eval_labels, strict=True)) / 1000
        assert math.isclose(report[side]['brier'], brier, rel_tol=0, abs_tol=1e-12)
        assert math.isclose(report[side]['log_loss'], loss, rel_tol=0, abs_tol=1e-12)
        assert sum(bin['count'] for bin in report[side]['reliability_bins']) == 1000
    assert before == after and report['auto_promoted'] is False
    assert report['raw']['confusion'] == report['calibrated']['confusion']
    try:
        _safe_evaluation_json(report)
    except ValueError:
        publication = 'blocked_T042_aggregate_serializer_rejects_evaluator_output'
    else:
        publication = 'serialization_passed_only_not_authorized_publication'
    print(json.dumps({
        'verification_scope': 'invented_software_fixture_only',
        'fit_count': 1000, 'eval_count': 1000,
        'fit_positive': sum(fit_labels), 'fit_negative': 1000 - sum(fit_labels),
        'eval_positive': sum(eval_labels), 'eval_negative': 1000 - sum(eval_labels),
        'a': coefficients.a, 'b': coefficients.b, 'converged': coefficients.converged,
        'mock_base_sha256_before': before, 'mock_base_sha256_after': after,
        'raw': report['raw'], 'calibrated': report['calibrated'],
        'fixture_candidate_eligibility': report['candidate'],
        'publication_probe': publication,
        'actual_independence': 'unverified_B2',
        'actual_model_hash_check': 'not_measured_missing_original_bundle',
        'actual_execution_authorized': False, 'activated': False,
    }, sort_keys=True, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
