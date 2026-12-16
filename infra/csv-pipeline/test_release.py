"""Fast, non-Docker tests for release input and rollback compatibility guards."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


release = load_module('fraudlens_release', HERE / 'release.py')
metadata = load_module('fraudlens_release_metadata', HERE / 'release_metadata.py')


class ReleaseGuardTests(unittest.TestCase):
    def test_accepts_semver_and_full_registry_digest(self) -> None:
        release.validate_release('v2.4.1', 'ghcr.io/example/fraudlens@sha256:' + 'a' * 64)

    def test_rejects_non_semver_and_mutable_tag(self) -> None:
        for version, image in (
            ('latest', 'ghcr.io/example/fraudlens@sha256:' + 'a' * 64),
            ('v2.4', 'ghcr.io/example/fraudlens@sha256:' + 'a' * 64),
            ('v2.4.1', 'ghcr.io/example/fraudlens:v2.4.1'),
        ):
            with self.subTest(version=version, image=image), self.assertRaises(release.ReleaseError):
                release.validate_release(version, image)

    def test_rollback_requires_matching_schema_and_model_contract(self) -> None:
        compatible = {'version': 'v1.2.0', 'db_schema': 'a' * 64, 'model_contract': 'b' * 64}
        release.check_compatibility('v1.2.0', compatible, 'v1.3.0',
                                    {**compatible, 'version': 'v1.3.0'})
        for key in ('db_schema', 'model_contract'):
            incompatible = {**compatible, key: 'c' * 64}
            with self.subTest(key=key), self.assertRaises(release.ReleaseError):
                release.check_compatibility('v1.2.0', compatible, 'v1.3.0',
                                            {**incompatible, 'version': 'v1.3.0'})

    def test_missing_compatibility_metadata_fails_closed(self) -> None:
        image = {'version': 'v1.2.0', 'db_schema': '', 'model_contract': ''}
        with self.assertRaises(release.ReleaseError):
            release.check_compatibility('v1.2.0', image, 'v1.3.0',
                                        {**image, 'version': 'v1.3.0'})

    def test_repository_compatibility_fingerprints_are_sha256(self) -> None:
        schema, model = metadata.compatibility_fingerprints()
        self.assertRegex(schema, r'^[0-9a-f]{64}$')
        self.assertRegex(model, r'^[0-9a-f]{64}$')


if __name__ == '__main__':
    unittest.main()
