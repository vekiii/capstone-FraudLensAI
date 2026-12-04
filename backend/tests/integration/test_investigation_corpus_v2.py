"""The investigation workflow runs end to end over the published v2 corpus (test provider).

Retrieval uses the repository's hybrid configuration with the deterministic test embedder
in place of the Hugging Face model, so the tools, workflow and API go through the
hybrid path without downloading a model.
"""
import asyncio
import json
from uuid import uuid4

import pytest
from conftest import DIMENSIONS
from fastapi.testclient import TestClient

from fraudlens.investigation import embeddings
from fraudlens.investigation.context import CaseContextReader
from fraudlens.investigation.knowledge import KnowledgeStore, stage
from fraudlens.investigation.models import ROOT, validate
from fraudlens.investigation.settings import InvestigationSettings
from fraudlens.investigation.workflow import InvestigationService
from fraudlens.main import create_app

V2 = ROOT / 'data/knowledge/fraudlens-aml-knowledge-v2'


@pytest.fixture
def v2_runtime(tmp_path, monkeypatch, concept_embedder):
    manifest = json.loads((V2 / 'manifest.json').read_text(encoding='utf-8'))
    missing = [e['path'] for e in manifest['documents'] if not (V2 / 'documents' / e['path']).exists()]
    if missing:
        pytest.skip(f'licensed documents not converted locally: {missing}')
    store = KnowledgeStore(tmp_path / 'runs.sqlite')
    corpus = store.publish(V2 / 'manifest.json')
    config = json.loads((V2 / 'retrieval.json').read_text(encoding='utf-8'))
    config['dense'] = dict(config['dense'], library='test-concepts', dimensions=DIMENSIONS)
    # Thresholds are model-specific; the test embedder's similarities are lower than Qwen3's.
    config['adequacy'] = dict(config['adequacy'], dense_minimum=0.2)
    embeddings.build_index(store, corpus, config['dense'])
    store.save_configuration(config)
    monkeypatch.setenv('INVESTIGATION_ENABLED', 'true')
    monkeypatch.setenv('INVESTIGATION_PROVIDER', 'test')
    monkeypatch.setenv('INVESTIGATION_STORE', str(store.repository.path))
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.delenv('OPENAI_MODEL', raising=False)
    settings = InvestigationSettings(enabled=True, store=store.repository.path, analyst='server-analyst')
    service = InvestigationService(store.repository, store, settings)
    app = create_app()
    app.state.investigation_service = service
    context = CaseContextReader().resolve('CASE-001', 'fixture', None)
    body = {k: context[k] for k in ('case_id', 'source_mode', 'snapshot_ref')}
    with TestClient(app) as client:
        yield client, service, body, store, corpus


def test_grounded_report_cites_v2_passages(v2_runtime):
    client, service, body, store, corpus = v2_runtime
    assert store.latest('corpus') == corpus == stage(V2 / 'manifest.json')['corpus_version']
    run = client.post('/api/investigation/runs', json=body, headers={'Idempotency-Key': str(uuid4())}).json()
    done = asyncio.run(service.work_once())
    assert done['state'] == 'ready_for_review'
    path = '/api/investigation/attempts/' + run['attempt_id']
    assert client.get(path).json() == done
    evidence = [item for item in service.evidence(run['attempt_id']) if item.get('passage')]
    assert evidence, 'the grounded scenario cites at least one procedure passage'
    for item in evidence:
        passage = validate('Passage', item['passage'])
        assert passage['corpus_version'] == corpus
        assert client.get(path + '/evidence/' + item['evidence_id']).json() == item


def test_knowledge_endpoints_serve_the_v2_corpus(v2_runtime):
    client, _, _, store, corpus = v2_runtime
    response = client.get('/api/knowledge/search', params={'q': 'funnel account cash deposits'})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['status'] == 'matched' and result['corpus_version'] == corpus
    assert any(hit['passage']['document']['reviewed_by'] is None for hit in result['hits'])
    first = result['hits'][0]['passage']
    assert client.get('/api/knowledge/passages/' + first['passage_id']).json() == first
    listed = client.get('/api/knowledge/documents')
    assert listed.status_code == 200, listed.text
    assert len(listed.json()['documents']) == len(store.corpus(corpus)['documents']) == 31
