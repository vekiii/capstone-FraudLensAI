from fraudlens.coverage.service import CoverageService
from fraudlens.investigation.knowledge import KnowledgeStore


def test_rag_metadata_readiness_and_historical_unknown_dates(client, knowledge_factory, tmp_path):
    store = KnowledgeStore(tmp_path / 'knowledge.sqlite')
    version = store.publish(knowledge_factory('PRIVATE document text is never projected'))
    service = CoverageService(client.app.state.csv_pipeline_repository, store)
    before = service.uploads({'category': 'rag'})
    assert before['total'] == 6
    assert all(not item['retrieval_available'] for item in before['items'])
    store.save_configuration({'algorithm': 'bm25', 'k1': 1.2, 'b': .75, 'maximum_results': 5, 'adequacy_cutoff': .1})
    ready = service.uploads({'category': 'rag'})
    assert all(item['retrieval_available'] for item in ready['items'])
    assert all(item['chunk_count'] == 2 and item['embedding_status'] == 'not_applicable' for item in ready['items'])
    assert all(item['uploaded_by'] is None and item['actor_kind'] == 'system' for item in ready['items'])
    assert 'PRIVATE document text' not in str(ready) and 'SYNTHETIC TEST REVIEWER' not in str(ready)
    assert all(item['completed_at'] is None for item in ready['items'])
    with store.repository.connection() as db:
        # Emulate pre-feature schema, preserving corpus/document metadata.
        db.execute('DROP TABLE coverage_publications')
        db.execute('DROP TABLE coverage_document_receipts')
    legacy = service.uploads({})
    assert all(item['uploaded_at'] is None and item['actor_kind'] == 'unknown' for item in legacy['items'])
    assert service.uploads({'uploaded_from': '2026-01-01T00:00:00Z'})['total'] == 0
    assert version in ready['items'][0]['document_id']


def test_replaced_corpus_stays_in_history_but_is_not_active_retrieval(client, knowledge_factory, tmp_path):
    store = KnowledgeStore(tmp_path / 'knowledge.sqlite')
    previous = store.publish(knowledge_factory('old version'))
    current = store.publish(knowledge_factory('new version'))
    store.save_configuration({'algorithm': 'bm25', 'k1': 1.2, 'b': .75, 'maximum_results': 5, 'adequacy_cutoff': .1})
    result = CoverageService(client.app.state.csv_pipeline_repository, store).uploads({})
    assert result['total'] == 12
    assert all(not d['retrieval_available'] for d in result['items'] if previous in d['document_id'])
    assert all(d['retrieval_available'] for d in result['items'] if current in d['document_id'])


def test_failed_rag_publication_has_safe_attempt_receipt(client, knowledge_factory, tmp_path):
    import pytest
    store = KnowledgeStore(tmp_path / 'knowledge.sqlite')
    with pytest.raises(ValueError):
        store.publish(knowledge_factory(reviewed=False))
    history = CoverageService(client.app.state.csv_pipeline_repository, store).uploads({})
    assert history['total'] == 1
    item = history['items'][0]
    assert item['status'] == 'failed' and item['retrieval_available'] is False
    assert item['error'] == 'STAGE_FAILED' and item['actor_kind'] == 'system'
    assert item['uploaded_by'] is None
    assert 'knowledge.sqlite' not in str(history) and 'Complete reviewed corpus' not in str(history)
