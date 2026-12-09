"""Local operator entry point for the CSV quality worker."""
from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

from fraudlens.csv_pipeline.blobs import BlobStore
from fraudlens.csv_pipeline.lineage import resolve_prediction_lineage
from fraudlens.csv_pipeline.registry import activate_release, register_model
from fraudlens.csv_pipeline.repository import CsvPipelineRepository
from fraudlens.csv_pipeline.settings import load_settings
from fraudlens.csv_pipeline.worker import CsvPipelineWorker, safe_receipt
from fraudlens.data.features import FEATURE_ORDER, FEATURE_VERSION
from fraudlens.scoring.artifacts import TrustedArtifact
from fraudlens.scoring.model_scorer import (
    MODEL_SHA256,
    PROTOCOL_SHA256,
    SOURCE_SHA256,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='fraudlens-csv-pipeline')
    subparsers = parser.add_subparsers(dest='command', required=True)
    worker_parser = subparsers.add_parser('worker', help='run the local bounded quality worker')
    worker_parser.add_argument('--once', action='store_true', help='process at most one job')
    worker_parser.add_argument('--poll-seconds', type=float, default=1.0)
    register_parser = subparsers.add_parser('register-model', help='register the externally pinned local model bundle')
    register_parser.add_argument('--bundle', required=True, type=Path)
    register_parser.add_argument('--expected-manifest-sha256', required=True)
    register_parser.add_argument('--release-id', required=True)
    activate_parser = subparsers.add_parser('activate-release', help='select a verified release using revision CAS')
    activate_parser.add_argument('--release-id', required=True)
    activate_parser.add_argument('--expected-revision', required=True, type=int)
    reproduce_parser = subparsers.add_parser(
        'reproduce', help='verify a stored prediction and print its safe lineage receipt'
    )
    reproduce_parser.add_argument('--prediction-run-id', required=True)
    args = parser.parse_args(argv)
    if args.command != 'worker':
        settings = load_settings()
        blobs = BlobStore(settings.storage_root)
        repository = CsvPipelineRepository(settings.database_path, blobs)
        repository.initialize()
        try:
            if args.command == 'register-model':
                receipt = register_model(repository, blobs, args.bundle, release_id=args.release_id,
                    trusted=TrustedArtifact(args.expected_manifest_sha256, SOURCE_SHA256, PROTOCOL_SHA256,
                                            FEATURE_VERSION, FEATURE_ORDER),
                    expected_model_sha256=MODEL_SHA256)
                print(json.dumps(receipt.safe_receipt(), sort_keys=True, separators=(',', ':')))
            elif args.command == 'activate-release':
                revision = activate_release(repository, args.release_id,
                                            expected_revision=args.expected_revision)
                print(json.dumps({'release_id': args.release_id, 'revision': revision},
                                 sort_keys=True, separators=(',', ':')))
            else:
                receipt = resolve_prediction_lineage(repository, args.prediction_run_id)
                print(json.dumps(receipt, sort_keys=True, separators=(',', ':'), allow_nan=False))
            return 0
        except Exception as exc:
            logging.error('CSV pipeline operator command failed safely (%s)', type(exc).__name__)
            return 2
    if args.poll_seconds < 0.1 or args.poll_seconds > 60:
        parser.error('--poll-seconds must be between 0.1 and 60')
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    try:
        worker = CsvPipelineWorker.from_settings(load_settings())
        while True:
            receipt = safe_receipt(worker, once=args.once)
            print(json.dumps(receipt, sort_keys=True, separators=(',', ':')))
            if args.once:
                return 0
            time.sleep(args.poll_seconds)
    except (OSError, RuntimeError, ValueError):
        logging.error('CSV worker could not start or complete safely')
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
