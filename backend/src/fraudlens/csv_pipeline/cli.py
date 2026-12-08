"""Local operator entry point for the CSV quality worker."""
from __future__ import annotations

import argparse
import json
import logging
import time

from fraudlens.csv_pipeline.settings import load_settings
from fraudlens.csv_pipeline.worker import CsvPipelineWorker, safe_receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='fraudlens-csv-pipeline')
    subparsers = parser.add_subparsers(dest='command', required=True)
    worker_parser = subparsers.add_parser('worker', help='run the local bounded quality worker')
    worker_parser.add_argument('--once', action='store_true', help='process at most one job')
    worker_parser.add_argument('--poll-seconds', type=float, default=1.0)
    args = parser.parse_args(argv)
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
