"""Synthetic reviewed metadata is test-only, never real corpus approval."""
import hashlib
import json
import math
import zlib

import pytest


@pytest.fixture(autouse=True)
def isolate_investigation_configuration(monkeypatch, tmp_path):
    # Default tests must never read a contributor's real credentials/configuration.
    monkeypatch.setattr('fraudlens.investigation.environment.ENV_FILE', tmp_path / '.env')


@pytest.fixture
def knowledge_factory(tmp_path, isolate_investigation_configuration):
    def factory(text='money transfer evidence', reviewed=True):
        root = tmp_path / 'authored-corpus'
        docs = root / 'documents'
        docs.mkdir(parents=True, exist_ok=True)
        entries = []
        for i in range(6):
            source = f'# Authored test\n## Evidence\n{text}\n## Limits\nTest only, not law.\n'
            path = docs / f'doc{i}.md'
            path.write_bytes(source.encode('utf-8'))
            meta = dict(doc_id=f'doc{i}', title='Authored test', origin_kind='simulated',
                        source_uri='local:test', published_at='2026-01-01', unknown_date_reason=None,
                        retrieved_at='2026-01-02T00:00:00Z', jurisdiction='SIMULATED test only',
                        version='test-v1', reviewed_by='SYNTHETIC TEST REVIEWER' if reviewed else None,
                        reviewed_at='2026-01-03T00:00:00Z' if reviewed else None,
                        reuse_terms='Authored test content only',
                        content_sha256=hashlib.sha256(source.encode()).hexdigest(),
                        included_sections=['Evidence', 'Limits'], applicability_notes='Test only')
            entries.append({'path':path.name,'metadata':meta})
        manifest = root / 'manifest.json'
        manifest.write_text(json.dumps(dict(manifest_version=1,corpus_id='test-corpus',
                                           status='reviewed' if reviewed else 'staged', documents=entries)))
        return manifest
    return factory

# Deterministic stand-in for the Hugging Face embedding model (hybrid retrieval tests).
CONCEPTS = {
    'mule': 0, 'mules': 0, 'intermediary': 0, 'recruited': 0, 'recruits': 0,
    'structuring': 1, 'threshold': 1, 'below': 1, 'split': 1, 'smurfing': 1,
    'elder': 2, 'elderly': 2, 'senior': 2, 'older': 2,
    'crypto': 3, 'cryptocurrency': 3, 'virtual': 3,
    'sar': 4, 'report': 4, 'filing': 4,
}
DIMENSIONS = 64  # 5 concept dimensions, the rest for hashed ordinary words


class ConceptEmbedder:
    """Test-only: concept words share a dimension; other words are hashed apart, weakly."""

    def __init__(self, dense):
        self.dense, self.calls = dense, []

    def _vector(self, text):
        values = [0.0] * DIMENSIONS
        for word in text.lower().replace('.', ' ').replace(',', ' ').replace(';', ' ').split():
            if word in CONCEPTS:
                values[CONCEPTS[word]] += 1.0
            else:
                values[5 + zlib.crc32(word.encode()) % (DIMENSIONS - 5)] += 0.2
        norm = math.sqrt(sum(v * v for v in values))
        return [v / norm for v in values]

    def embed_documents(self, texts):
        self.calls.append(('documents', len(texts)))
        return [self._vector(text) for text in texts]

    def embed_query(self, text):
        self.calls.append(('query', text))
        return self._vector(text)


@pytest.fixture
def concept_embedder(monkeypatch):
    created = []

    def load(dense):
        if dense['library'] != 'test-concepts':
            raise AssertionError('tests must not load a real model')
        created.append(ConceptEmbedder(dense))
        return created[-1]

    from fraudlens.investigation import embeddings
    monkeypatch.setattr(embeddings, 'load_embedder', load)
    return created
