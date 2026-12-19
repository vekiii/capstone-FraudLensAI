"""Local operator entry point for the CSV quality worker."""
from __future__ import annotations

import argparse
import json
import logging
import os
import time
from pathlib import Path

from fraudlens.csv_pipeline.blobs import BlobStore
from fraudlens.csv_pipeline.calibration_protocol import freeze_protocol
from fraudlens.csv_pipeline.contracts import (
    MAX_SOURCE_BYTES,
    IncrementalSourceLocator,
    IncrementalSourceManifest,
)
from fraudlens.csv_pipeline.health import write_worker_heartbeat
from fraudlens.csv_pipeline.incremental import IncrementalIngestionService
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
    collection_parser = subparsers.add_parser('create-collection', help='create an incremental source collection')
    collection_parser.add_argument('--collection-id')
    submit_parser = subparsers.add_parser('ingest-manifest', help='submit a bounded incremental source manifest')
    submit_parser.add_argument('--request-json', required=True, type=Path,
                               help='manifest and local source references beneath CSV_PIPELINE_OPERATOR_ROOT')
    report_parser = subparsers.add_parser('incremental-report', help='print a path-free incremental run report')
    report_parser.add_argument('--run-id', required=True)
    resume_parser = subparsers.add_parser('resume-ingestion', help='resume an admitted incremental run')
    resume_parser.add_argument('--run-id', required=True)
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
    freeze_parser = subparsers.add_parser(
        'freeze-calibration', help='freeze a label-free protocol and prediction receipts'
    )
    freeze_parser.add_argument('--request-json', required=True, type=Path,
                               help='protocol/receipt JSON beneath CSV_PIPELINE_OPERATOR_ROOT')
    execution_parser = subparsers.add_parser('freeze-execution', help='freeze dataset-bound offline execution hashes')
    execution_parser.add_argument('--request-json', required=True, type=Path)
    for name, help_text in (
        ('calibrate', 'fit an authorized sigmoid mapping'),
        ('evaluate', 'consume the one-time evaluation authorization'),
    ):
        operator_parser = subparsers.add_parser(name, help=help_text)
        operator_parser.add_argument('--protocol-id', required=True)
        operator_parser.add_argument('--authorization-json', required=True, type=Path,
                                     help='authorization receipt beneath CSV_PIPELINE_OPERATOR_ROOT')
        if name == 'calibrate':
            operator_parser.add_argument('--fit-data-json', required=True, type=Path,
                                         help='restricted fit inputs beneath CSV_PIPELINE_OPERATOR_ROOT')
        else:
            operator_parser.add_argument('--eval-data-json', required=True, type=Path,
                                         help='restricted evaluation inputs beneath CSV_PIPELINE_OPERATOR_ROOT')
    candidate_parser = subparsers.add_parser(
        'activate-calibration', help='create and activate a candidate after accepted evaluation'
    )
    candidate_parser.add_argument('--artifact-id', required=True)
    candidate_parser.add_argument('--release-id', required=True)
    candidate_parser.add_argument('--evaluation-id', required=True)
    candidate_parser.add_argument('--expected-revision', required=True, type=int)
    reference_parser = subparsers.add_parser(
        'register-reference', help='explicitly approve an immutable completed monitoring baseline')
    reference_parser.add_argument('--reference-id', required=True)
    reference_parser.add_argument('--preparation-id', required=True)
    reference_parser.add_argument('--prediction-run-id')
    reference_parser.add_argument('--vocabulary-json', required=True, type=Path,
                                  help='frozen category vocabulary beneath CSV_PIPELINE_OPERATOR_ROOT')
    reference_parser.add_argument('--approval-ref', required=True)
    performance_parser = subparsers.add_parser(
        'performance', help='compute frozen delayed-label aggregates or report unavailability')
    performance_parser.add_argument('--prediction-run-id', required=True)
    performance_parser.add_argument('--authorization-json', type=Path)
    performance_parser.add_argument('--labels-json', type=Path)
    performance_parser.add_argument('--protocol-id', help='separately frozen delayed-performance protocol')
    args = parser.parse_args(argv)
    if args.command == 'performance' and not args.protocol_id:
        # No file/DB/model/label access before separately frozen authorization.
        # Monitoring never fits, promotes or infers labels from review decisions.
        print(json.dumps({'status': 'performance_unavailable',
                          'reason': 'b2_authorized_dataset_and_execution_receipt_unresolved',
                          'metrics': None, 'data_files_opened': False},
                         sort_keys=True, separators=(',', ':')))
        return 2
    if args.command != 'worker':
        settings = load_settings()
        blobs = BlobStore(settings.storage_root)
        repository = CsvPipelineRepository(settings.database_path, blobs)
        repository.initialize()
        try:
            if args.command == 'create-collection':
                from uuid import UUID
                collection_id = IncrementalIngestionService(repository).create_collection(
                    UUID(args.collection_id) if args.collection_id else None)
                print(json.dumps({'collection_id': str(collection_id)}, sort_keys=True, separators=(',', ':')))
            elif args.command == 'ingest-manifest':
                request = _read_operator_json(args.request_json)
                manifest_value = request.get('manifest')
                if not isinstance(manifest_value, dict):
                    raise ValueError('manifest object is required')
                manifest = IncrementalSourceManifest.model_validate(manifest_value)
                source_bytes = [_read_incremental_source(source) for source in manifest.sources]
                run_id = IncrementalIngestionService(repository).submit_manifest(manifest, source_bytes)
                print(json.dumps({'run_id': str(run_id)}, sort_keys=True, separators=(',', ':')))
            elif args.command == 'incremental-report':
                report = IncrementalIngestionService(repository).get_report(args.run_id)
                print(report.model_dump_json())
            elif args.command == 'resume-ingestion':
                report = IncrementalIngestionService(repository).advance_run(args.run_id)
                print(report.model_dump_json())
            elif args.command == 'register-reference':
                vocabulary = _read_operator_json(args.vocabulary_json)
                if set(vocabulary) != {'current_payment_currency', 'current_payment_format'}:
                    raise ValueError('closed category vocabulary is required')
                result = repository.register_monitoring_reference(
                    reference_id=args.reference_id, preparation_id=args.preparation_id,
                    prediction_run_id=args.prediction_run_id,
                    vocabularies=vocabulary, approval_ref=args.approval_ref)
                profile = result['profile']
                print(json.dumps({'reference_id': result['id'],
                    'preparation_id': result['preparation_id'],
                    'prediction_run_id': result['prediction_run_id'],
                    'profile_digest': result['profile_digest'],
                    'eligible_count': profile['eligible_count'],
                    'policy_version': profile['policy_version'],
                    'policy_digest': profile['policy_digest'], 'versions': profile['versions']},
                    sort_keys=True, separators=(',', ':'), allow_nan=False))
            elif args.command == 'register-model':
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
            elif args.command == 'freeze-calibration':
                request = _read_operator_json(args.request_json)
                if set(request) != {'protocol', 'fit_prediction_sha256', 'eval_prediction_sha256',
                                    'fit_target_ids', 'eval_target_ids', 'base_fit_selection_ids',
                                    'consumed_target_ids', 'reused_validation_ids'}:
                    raise ValueError('freeze request fields are incomplete or unknown')
                protocol = freeze_protocol(request['protocol'])
                receipt = repository.freeze_calibration_protocol(
                    protocol,
                    fit_prediction_sha256=request['fit_prediction_sha256'],
                    eval_prediction_sha256=request['eval_prediction_sha256'],
                    fit_target_ids=request['fit_target_ids'],
                    eval_target_ids=request['eval_target_ids'],
                    base_fit_selection_ids=request['base_fit_selection_ids'],
                    consumed_target_ids=request['consumed_target_ids'],
                    reused_validation_ids=request['reused_validation_ids'],
                )
                print(json.dumps(receipt, sort_keys=True, separators=(',', ':')))
            elif args.command == 'freeze-execution':
                from fraudlens.csv_pipeline.operator import freeze_execution
                print(json.dumps(freeze_execution(repository, _read_operator_json(args.request_json)), sort_keys=True))
            elif args.command in {'calibrate', 'evaluate', 'performance'}:
                from fraudlens.csv_pipeline.operator import execute
                # Do not open authorization/data files for an unfrozen request.
                with repository.connection() as connection:
                    ready = connection.execute(
                        'SELECT 1 FROM operator_execution_plans WHERE protocol_id=?',
                        (args.protocol_id,)).fetchone()
                if not ready:
                    print(json.dumps({'status': 'blocked',
                        'reason': 'b2_authorized_dataset_and_execution_receipt_unresolved',
                        'data_files_opened': False}, sort_keys=True, separators=(',', ':')))
                    return 2
                if args.command == 'performance':
                    if not args.authorization_json or not args.labels_json:
                        raise ValueError('frozen authorization and restricted data are required')
                    path = args.labels_json
                else:
                    path = args.fit_data_json if args.command == 'calibrate' else args.eval_data_json
                result = execute(repository, args.command, args.protocol_id,
                    _read_operator_json(args.authorization_json), path,
                    prediction_run_id=getattr(args, 'prediction_run_id', None))
                print(json.dumps(result, sort_keys=True, separators=(',', ':'), allow_nan=False))
            elif args.command == 'activate-calibration':
                revision = repository.activate_calibrated_release(
                    artifact_id=args.artifact_id, release_id=args.release_id,
                    evaluation_id=args.evaluation_id, expected_revision=args.expected_revision,
                )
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
            heartbeat_path = os.environ.get('CSV_PIPELINE_WORKER_HEARTBEAT')
            if heartbeat_path:
                write_worker_heartbeat(Path(heartbeat_path))
            receipt = safe_receipt(worker, once=args.once)
            if heartbeat_path:
                write_worker_heartbeat(Path(heartbeat_path))
            print(json.dumps(receipt, sort_keys=True, separators=(',', ':')))
            if args.once:
                return 0
            time.sleep(args.poll_seconds)
    except (OSError, RuntimeError, ValueError):
        logging.error('CSV worker could not start or complete safely')
        return 2


def _read_operator_json(path: Path) -> dict[str, object]:
    """Decode bounded operator JSON after validating its restricted location."""
    value = json.loads(_read_operator_bytes(path))
    if not isinstance(value, dict):
        raise ValueError('operator JSON must be an object')
    return value


def _read_operator_bytes(path: Path) -> bytes:
    """Return opaque bounded bytes; callers authorize before decoding labels."""
    root_value = os.environ.get('CSV_PIPELINE_OPERATOR_ROOT')
    if not root_value:
        raise ValueError('CSV_PIPELINE_OPERATOR_ROOT is required for restricted operator inputs')
    root = Path(root_value).resolve(strict=True)
    original = path.absolute()
    for candidate in (original, *original.parents):
        if candidate == root:
            break
        if candidate.is_symlink() or (hasattr(candidate, 'is_junction') and candidate.is_junction()):
            raise ValueError('operator symlink or junction input is forbidden')
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(root) or resolved == root or not resolved.is_file():
        raise ValueError('operator input must resolve beneath CSV_PIPELINE_OPERATOR_ROOT')
    if resolved.stat().st_size > 1_048_576:
        raise ValueError('operator JSON exceeds the 1 MiB limit')
    with resolved.open('rb') as stream:
        value = stream.read(1_048_577)
    if len(value) > 1_048_576:
        raise ValueError('operator JSON exceeds the 1 MiB limit')
    return value


def _read_incremental_source(source: IncrementalSourceLocator) -> bytes:
    """Resolve an incremental source without allowing paths outside operator root."""
    if source.blob_sha256 is not None:
        data = BlobStore(load_settings().storage_root).read(source.blob_sha256)
    else:
        root_value = os.environ.get('CSV_PIPELINE_OPERATOR_ROOT')
        if not root_value:
            raise ValueError('CSV_PIPELINE_OPERATOR_ROOT is required for source paths')
        root = Path(root_value).resolve(strict=True)
        relative = Path(source.path)
        if relative.is_absolute():
            raise ValueError('incremental source path must be relative')
        candidate = root / relative
        for path_part in (candidate, *candidate.parents):
            if path_part == root:
                break
            if path_part.is_symlink() or (hasattr(path_part, 'is_junction') and path_part.is_junction()):
                raise ValueError('operator symlink or junction input is forbidden')
        resolved = candidate.resolve(strict=True)
        if not resolved.is_relative_to(root) or resolved == root or not resolved.is_file():
            raise ValueError('incremental source must resolve beneath operator root')
        if resolved.stat().st_size > MAX_SOURCE_BYTES:
            raise ValueError('incremental source exceeds the existing CSV size limit')
        with resolved.open('rb') as stream:
            data = stream.read(MAX_SOURCE_BYTES + 1)
    if len(data) > MAX_SOURCE_BYTES:
        raise ValueError('incremental source exceeds the existing CSV size limit')
    return data


if __name__ == '__main__':
    raise SystemExit(main())
