"""Bulk metadata projections and deterministic expected-period coverage.

Never opens CSV bytes, feature vectors, model artifacts, labels or passage text.
"""
from __future__ import annotations

import json
import math
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from uuid import uuid4

from fraudlens.coverage.models import Association, Expectation, combine, instant, now
from fraudlens.csv_pipeline.observability import safe_code

HISTORY_COLUMNS = (
    'document_id', 'filename', 'document_type', 'category', 'uploaded_by', 'actor_kind',
    'uploaded_at', 'size_bytes', 'status', 'completed_at', 'source_count', 'accepted_count',
    'rejected_count', 'duplicate_count', 'error', 'version', 'job_id', 'dataset_id',
    'chunk_count', 'extraction_status', 'chunking_status', 'embedding_status',
    'indexing_status', 'retrieval_available', 'title',
    'last_processing_at', 'last_indexed_at',
)
HISTORY_FILTERS = {'q', 'category', 'uploader', 'document_type', 'entity', 'source', 'status',
                   'uploaded_from', 'uploaded_to', 'period_start', 'period_end',
                   'sort', 'direction', 'offset', 'limit'}
PERIOD_FILTERS = {'entity', 'period_start', 'period_end', 'frequency', 'offset', 'limit', 'gaps_only'}


def _clean(item):
    result = dict(item)
    result['error'] = safe_code(result['error'])
    if result['retrieval_available'] is not None:
        result['retrieval_available'] = bool(result['retrieval_available'])
    return result


def _page(query):
    offset, limit = query.get('offset', '0'), query.get('limit', '25')
    if (not str(offset).isascii() or not str(offset).isdecimal()
            or not str(limit).isascii() or not str(limit).isdecimal()):
        raise ValueError('invalid page')
    offset, limit = int(offset), int(limit)
    if offset > 1_000_000 or not 1 <= limit <= 100:
        raise ValueError('invalid page')
    return offset, limit


class CoverageService:
    def __init__(self, repository, knowledge=None, knowledge_status='unavailable'):
        self.repo = repository
        self.knowledge = knowledge
        self.knowledge_status = knowledge_status

    @contextmanager
    def projection(self):
        """One SQL snapshot of CSV metadata; RAG reads are a separate bulk snapshot."""
        with self.repo.connection() as db:
            db.execute('BEGIN')
            db.execute('CREATE TEMP TABLE history (' + ','.join(
                name + (' INTEGER' if name in {'size_bytes', 'source_count', 'accepted_count',
                'rejected_count', 'duplicate_count', 'chunk_count', 'retrieval_available'}
                        else ' TEXT') for name in HISTORY_COLUMNS) + ', PRIMARY KEY(document_id))')
            db.execute('''INSERT INTO history SELECT
                'csv:'||j.id,m.filename,'text/csv','csv',m.user_id,
                coalesce(m.actor_kind,'unknown'),j.created_at_utc,b.size_bytes,
                CASE WHEN j.status IN ('queued','running') THEN 'pending'
                     WHEN j.status IN ('failed','blocked') THEN 'failed'
                     WHEN d.id IS NULL THEN 'unknown'
                     WHEN d.accepted_count=0 THEN 'partial'
                     WHEN d.rejected_count+d.duplicate_count>0 THEN 'partial'
                     ELSE 'complete' END,
                CASE WHEN j.status IN ('succeeded','failed','blocked') THEN j.updated_at_utc END,
                d.source_count,d.accepted_count,d.rejected_count,d.duplicate_count,j.reason,
                j.request_fingerprint,j.id,j.dataset_id,NULL,NULL,NULL,NULL,NULL,NULL,NULL,
                CASE WHEN j.attempt>0 THEN j.updated_at_utc END,NULL
                FROM jobs j JOIN source_blobs b ON b.digest=j.source_digest
                LEFT JOIN coverage_upload_metadata m ON m.job_id=j.id
                LEFT JOIN datasets d ON d.id=j.dataset_id WHERE j.kind='quality' ''')
            if self.knowledge is not None:
                try:
                    self._rag_projection(db)
                except (sqlite3.Error, ValueError, OSError, TypeError):
                    db.execute("DELETE FROM history WHERE category='rag'")
                    self.knowledge_status = 'unavailable'
            db.execute('CREATE INDEX history_uploaded ON history(uploaded_at,document_id)')
            db.execute('CREATE INDEX history_category_status ON history(category,status)')
            yield db
            db.rollback()

    def _rag_projection(self, target):
        with self.knowledge.repository.connection() as db:
            db.execute('BEGIN')
            latest = db.execute('SELECT corpus_version FROM corpus_versions ORDER BY rowid DESC LIMIT 1').fetchone()
            config = db.execute('SELECT content FROM retrieval_configs ORDER BY rowid DESC LIMIT 1').fetchone()
            configured = False
            if config:
                value = json.loads(config[0])
                configured = (value.get('algorithm') == 'bm25' and value.get('k1') == 1.2
                              and value.get('b') == .75 and value.get('maximum_results') == 5
                              and type(value.get('adequacy_cutoff')) in (int, float)
                              and math.isfinite(value['adequacy_cutoff']) and value['adequacy_cutoff'] >= 0
                              and value.get('variant', 'baseline') in
                              {'baseline', 'title_glossary', 'english_coverage_v4', 'english_coverage_v5'}
                              and value.get('query_normalization', 'legacy') in
                              {'legacy', 'sr_cyrillic_to_latin_v1'})
                if value.get('variant') == 'title_glossary':
                    glossary = value.get('glossary', {})
                    configured = configured and (glossary.get('status') == 'reviewed'
                        and bool(glossary.get('reviewed_by')) and bool(glossary.get('reviewed_at'))
                        and isinstance(glossary.get('terms'), dict))
            # Only metadata fields are selected; passage contents never enter Python.
            rows = db.execute('''WITH chunk_counts AS (
                SELECT corpus_version,json_extract(content,'$.document.doc_id') AS doc_id,
                count(*) AS n FROM passages GROUP BY corpus_version,doc_id)
                SELECT d.corpus_version,d.doc_id,
                json_extract(d.content,'$.title'),json_extract(d.content,'$.version'),
                coalesce(c.n,0) FROM documents d LEFT JOIN chunk_counts c
                ON c.corpus_version=d.corpus_version AND c.doc_id=d.doc_id
                ORDER BY d.corpus_version,d.doc_id''').fetchall()
            has_receipts = db.execute("SELECT 1 FROM sqlite_master WHERE name='coverage_publications'").fetchone()
            receipts = dict(db.execute('SELECT corpus_version,received_at FROM coverage_publications')) if has_receipts else {}
            has_document_receipts = db.execute("SELECT 1 FROM sqlite_master WHERE name='coverage_document_receipts'").fetchone()
            document_receipts = {(r[0], r[1]): (r[2], r[3]) for r in db.execute(
                'SELECT corpus_version,doc_id,filename,size_bytes FROM coverage_document_receipts')} if has_document_receipts else {}
            for corpus, doc_id, title, version, chunks in rows:
                available = bool(latest and corpus == latest[0] and configured and chunks > 0)
                receipt = instant(receipts[corpus]) if corpus in receipts else None
                filename, size = document_receipts.get((corpus, doc_id), (None, None))
                values = (
                    f'rag:{corpus}:{doc_id}', filename, 'text/markdown', 'rag', None,
                    'system' if receipt else 'unknown', receipt, size,
                    'complete' if available else 'partial', None,
                    None, None, None, None, None, version, None, None, chunks,
                    'complete', 'complete' if chunks else 'unknown', 'not_applicable',
                    'complete' if available else 'unknown', int(available), title, None, None,
                )
                target.execute('INSERT INTO history VALUES (' + ','.join('?' for _ in values) + ')', values)
            has_failures = db.execute("SELECT 1 FROM sqlite_master WHERE name='coverage_ingestion_failures'").fetchone()
            if has_failures:
                failures = db.execute('SELECT id,filename,received_at FROM coverage_ingestion_failures').fetchall()
                for identity, filename, received in failures:
                    values = dict.fromkeys(HISTORY_COLUMNS)
                    values.update(document_id='rag-failure:' + identity, filename=filename,
                        document_type='application/json', category='rag', actor_kind='system',
                        uploaded_at=instant(received), status='failed', error='STAGE_FAILED',
                        version=identity, extraction_status='unknown', chunking_status='unknown',
                        embedding_status='not_applicable', indexing_status='failed',
                        retrieval_available=0, title='Rejected RAG publication attempt')
                    target.execute('INSERT INTO history VALUES (' + ','.join('?' for _ in HISTORY_COLUMNS) + ')',
                                   [values[k] for k in HISTORY_COLUMNS])
            self.knowledge_status = 'available'

    def _where(self, query):
        if set(query) - HISTORY_FILTERS:
            raise ValueError('unknown history filter')
        terms, values = [], []
        for field, column in (('category', 'category'), ('uploader', 'uploaded_by'),
                              ('document_type', 'document_type'), ('status', 'status')):
            if field in query and query[field]:
                value = query[field]
                if len(value) > 180:
                    raise ValueError('oversized filter')
                if field == 'uploader' and value == 'unknown':
                    terms.append('h.uploaded_by IS NULL')
                else:
                    terms.append(f'h.{column}=?')
                    values.append(value)
        if query.get('category') and query['category'] not in {'csv', 'rag', 'other'}:
            raise ValueError('invalid category')
        if query.get('status') and query['status'] not in {'complete', 'partial', 'pending', 'failed', 'unknown'}:
            raise ValueError('invalid status')
        if query.get('q'):
            if len(query['q']) > 180:
                raise ValueError('oversized search')
            terms.append('(instr(lower(coalesce(h.filename,\'\')),lower(?))>0 OR '
                         'instr(lower(h.document_id),lower(?))>0 OR '
                         'instr(lower(coalesce(h.title,\'\')),lower(?))>0)')
            values.extend([query['q']] * 3)
        for field, operator in (('uploaded_from', '>='), ('uploaded_to', '<')):
            if query.get(field):
                terms.append(f'julianday(h.uploaded_at){operator}julianday(?)')
                values.append(instant(query[field]))
        association, bindings = ['a.document_id=h.document_id'], []
        for field in ('entity', 'source'):
            if query.get(field):
                from fraudlens.coverage.models import safe_label
                association.append(f'a.{field}=?')
                bindings.append(safe_label(query[field]))
        for field, operator in (('period_start', '<='), ('period_end', '>=')):
            if query.get(field):
                association.append(f'julianday(a.{field}){operator}julianday(?)')
                bindings.append(instant(query[field]))
        if bindings:
            terms.append('EXISTS(SELECT 1 FROM coverage_associations a WHERE ' + ' AND '.join(association) + ')')
            values.extend(bindings)
        for left, right in (('uploaded_from', 'uploaded_to'), ('period_start', 'period_end')):
            if query.get(left) and query.get(right) and instant(query[left]) >= instant(query[right]):
                raise ValueError('reversed filter interval')
        return (' WHERE ' + ' AND '.join(terms) if terms else ''), values

    def uploads(self, query, *, export=False):
        offset, limit = _page(query)
        where, values = self._where(query)
        sort = query.get('sort', 'uploaded_at')
        direction = query.get('direction', 'desc')
        if sort not in {'uploaded_at', 'filename', 'status'} or direction not in {'asc', 'desc'}:
            raise ValueError('invalid sort')
        with self.projection() as db:
            total = db.execute('SELECT count(*) FROM history h' + where, values).fetchone()[0]
            if export:
                if total > 10_000:
                    raise ValueError('export exceeds limit')
                offset, limit = 0, 10_000
            rows = db.execute('SELECT h.* FROM history h' + where +
                              f' ORDER BY h.{sort} IS NULL,h.{sort} {direction},h.document_id ASC LIMIT ? OFFSET ?',
                              [*values, limit, offset]).fetchall()
            items = [_clean(row) for row in rows]
            associations = self._associations(db, [r['document_id'] for r in rows])
            for item in items:
                item['associations'] = associations.get(item['document_id'], [])
        return {'contract_version': 1, 'items': items, 'total': total,
                'offset': offset, 'limit': limit, 'rag_source_status': self.knowledge_status}

    @staticmethod
    def _associations(db, ids=None):
        result = {}
        if ids == []:
            return result
        where = (' WHERE document_id IN (' + ','.join('?' for _ in ids) + ')') if ids is not None else ''
        rows = db.execute('SELECT * FROM coverage_associations' + where + ' ORDER BY linked_at,id', ids or [])
        for row in rows:
            result.setdefault(row['document_id'], []).append(dict(row))
        return result

    def detail(self, document_id):
        with self.projection() as db:
            row = db.execute('SELECT * FROM history WHERE document_id=?', (document_id,)).fetchone()
            if row is None:
                raise KeyError('document not found')
            associations = self._associations(db, [document_id]).get(document_id, [])
            audit = [dict(row) for row in db.execute(
                'SELECT * FROM coverage_audit_events WHERE document_id=? ORDER BY id LIMIT 500', (document_id,))]
            for event in audit:
                event['reason'] = safe_code(event['reason'])
            if row['category'] == 'rag' and row['uploaded_at']:
                audit.insert(0, {'id': 0, 'document_id': document_id,
                    'event_type': 'publication_rejected' if document_id.startswith('rag-failure:') else 'corpus_published',
                    'occurred_at': row['uploaded_at'], 'previous_status': None,
                    'new_status': 'failed' if document_id.startswith('rag-failure:') else 'published',
                    'user_id': None, 'actor_kind': 'system', 'reason': safe_code(row['error'])})
            reason_counts = {}
            if row['dataset_id']:
                reason_counts = dict(db.execute('SELECT primary_reason,count(*) FROM row_outcomes '
                    'WHERE dataset_id=? AND primary_reason IS NOT NULL GROUP BY primary_reason', (row['dataset_id'],)))
        return {'contract_version': 1, 'document': _clean(row), 'associations': associations,
                'audit': audit, 'validation_errors': reason_counts}

    def associate(self, declaration: Association):
        self.detail(declaration.document_id)
        body = declaration.model_dump()
        with self.repo.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            fields = ('document_id', 'entity', 'source', 'period_start', 'period_end')
            values = [body[k] for k in fields]
            old = db.execute('SELECT id FROM coverage_associations WHERE ' +
                             ' AND '.join(f'{k}=?' for k in fields), values).fetchone()
            identity = old[0] if old else str(uuid4())
            if not old:
                timestamp = now()
                db.execute('INSERT INTO coverage_associations VALUES (?,?,?,?,?,?,?)',
                           [identity, *values, timestamp])
                db.execute('INSERT INTO coverage_audit_events(document_id,event_type,occurred_at,'
                           'actor_kind,reason,entity,source,period_start,period_end) VALUES (?,?,?,?,?,?,?,?,?)',
                           (declaration.document_id, 'period_associated', timestamp, 'unknown', None,
                            declaration.entity, declaration.source, declaration.period_start, declaration.period_end))
            db.commit()
        return {'association_id': identity}

    def configure(self, declaration: Expectation):
        start = datetime.fromisoformat(declaration.period_start.replace('Z', '+00:00'))
        end = datetime.fromisoformat(declaration.period_end.replace('Z', '+00:00'))
        step = {'monthly': 1, 'quarterly': 3, 'yearly': 12}[declaration.frequency]
        if (start.day != 1 or end.day != 1 or any((d.hour, d.minute, d.second, d.microsecond) != (0, 0, 0, 0)
                for d in (start, end)) or (start.month - 1) % step or (end.month - 1) % step):
            raise ValueError('calendar must be aligned')
        periods = []
        cursor = start
        while cursor < end:
            if len(periods) >= 120:
                raise ValueError('calendar exceeds limit')
            month = cursor.year * 12 + cursor.month - 1 + step
            after = cursor.replace(year=month // 12, month=month % 12 + 1)
            periods.append((instant(cursor.isoformat()), instant(after.isoformat())))
            cursor = after
        required = json.dumps(sorted([r.model_dump() for r in declaration.required_sources],
                                     key=lambda r: (r['category'], r['source'])), sort_keys=True)
        operations = json.dumps(declaration.operations)
        ids = []
        with self.repo.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            for left, right in periods:
                old = db.execute('SELECT * FROM coverage_expectations WHERE entity=? AND period_start=? AND period_end=?',
                                 (declaration.entity, left, right)).fetchone()
                if old:
                    if (old['required_sources'] != required or old['operations'] != operations
                            or old['label'] != declaration.label or old['frequency'] != declaration.frequency):
                        db.rollback()
                        raise RuntimeError('expectation_conflict')
                    ids.append(old['id'])
                    continue
                # Overlapping definitions for one entity would double-count coverage.
                overlap = db.execute('SELECT 1 FROM coverage_expectations WHERE entity=? '
                    'AND period_start<? AND period_end>?', (declaration.entity, right, left)).fetchone()
                count = db.execute('SELECT count(*) FROM coverage_expectations').fetchone()[0]
                if overlap or count >= 120:
                    db.rollback()
                    raise RuntimeError('expectation_conflict')
                identity = str(uuid4())
                db.execute('INSERT INTO coverage_expectations VALUES (?,?,?,?,?,?,?,?,?)',
                           (identity, declaration.entity, declaration.label, declaration.frequency,
                            left, right, required, operations, now()))
                db.execute('INSERT INTO coverage_audit_events(document_id,event_type,occurred_at,'
                           'actor_kind,entity,period_start,period_end) VALUES (?,?,?,?,?,?,?)',
                           ('expectation:' + identity, 'expectation_created', now(), 'unknown',
                            declaration.entity, left, right))
                ids.append(identity)
            db.commit()
        return {'expectation_ids': ids}

    def _period(self, expected, documents, associations, predictions):
        required = json.loads(expected['required_sources'])
        operations = json.loads(expected['operations'])
        groups, availability, processing, rag_states, missing = [], [], [], [], []
        unknown_requirements = []
        executions, screening_states, reasons = [], [], []
        for requirement in required:
            category, source = requirement['category'], requirement['source']
            matches = []
            for doc_id, links in associations.items():
                for link in links:
                    if (link['entity'] == expected['entity'] and link['source'] == source
                            and link['period_start'] <= expected['period_start']
                            and link['period_end'] >= expected['period_end']):
                        document = documents.get(doc_id)
                        if document and document['category'] == category:
                            matches.append((document, link))
            matches.sort(key=lambda pair: (pair[1]['linked_at'], pair[0]['uploaded_at'] or '', pair[0]['document_id']))
            groups.extend(d['document_id'] for d, _ in matches)
            # A new associated version supersedes old evidence for this source/period.
            latest = matches[-1] if matches else None
            current_version = (latest[0].get('version') or latest[0]['dataset_id']) if latest else None
            current_matches = [(d, link) for d, link in matches
                               if (d.get('version') or d['dataset_id']) == current_version]
            current_datasets = {d['dataset_id'] for d, _ in current_matches}
            unavailable = category == 'rag' and self.knowledge_status != 'available'
            availability.append('complete' if latest else 'unknown' if unavailable else 'missing')
            known_ready = category == 'csv' and any(d['status'] == 'complete' for d, _ in current_matches)
            processing.append('complete' if known_ready else latest[0]['status'] if latest
                              else 'unknown' if unavailable else 'missing')
            if not latest and not unavailable:
                missing.append(f'{category}:{source}')
            elif not latest:
                unknown_requirements.append(f'{category}:{source}')
            if category == 'rag':
                rag_states.append(('complete' if latest[0]['retrieval_available'] else 'unknown') if latest else
                                  'unknown' if unavailable else 'missing')
            if category != 'csv' or 'prediction' not in operations:
                continue
            relevant_datasets = {d['dataset_id'] for d, _ in matches}
            runs = [p for p in predictions if p['dataset_id'] in relevant_datasets
                    and p['period_id'] == expected['id']
                    and instant(p['coverage_start_utc']) <= expected['period_start']
                    and instant(p['coverage_end_utc']) >= expected['period_end']]
            executions.extend({k: p[k] for k in ('id', 'status', 'prediction_count', 'updated_at_utc')}
                              for p in runs)
            runs.sort(key=lambda p: (p['updated_at_utc'], p['id']))
            successful = [p for p in runs if p['status'] == 'succeeded'
                          and p['dataset_id'] in current_datasets]
            if not latest or not runs:
                screening_states.append('missing')
            elif not successful:
                if any(p['status'] == 'succeeded' for p in runs):
                    screening_states.append('partial')
                    reasons.append('stale_screening')
                else:
                    screening_states.append('pending' if runs[-1]['status'] in ('queued', 'running') else 'failed')
            else:
                run = successful[-1]
                # Only actual row reconciliation can establish completed screening.
                full = (run['period_prediction_count'] > 0
                        and run['period_prediction_count'] == run['period_feature_count']
                        and run['period_prediction_count'] == run['period_scoreable_count']
                        and run['rejected_count'] == run['duplicate_count'] == run['period_warmup_count'] == 0
                        and run['continuous'] == 1 and run['preparation_status'] == 'complete')
                # Associations bind evidence after the fact; only newer received data,
                # not the act of linking existing data, invalidates a completed run.
                input_time = min(instant(d['uploaded_at']) for d, _ in current_matches)
                rag_times = [instant(d['uploaded_at']) for d in documents.values()
                             if d['category'] == 'rag' and d['uploaded_at'] and any(
                                 link['entity'] == expected['entity']
                                 and link['period_start'] <= expected['period_start']
                                 and link['period_end'] >= expected['period_end']
                                 and any(req['category'] == 'rag' and req['source'] == link['source'] for req in required)
                                 for link in associations.get(d['document_id'], []))]
                stale = max([input_time, *rag_times]) > instant(run['updated_at_utc'])
                screening_states.append('complete' if full and not stale else 'partial')
                if stale:
                    reasons.append('stale_screening')
                elif not full:
                    reasons.append('unscored_or_rejected_rows')
        screening = combine(screening_states)
        if operations and screening != 'complete':
            missing.append('screening:prediction')
        dimensions = {'availability': combine(availability), 'processing': combine(processing),
                      'rag': combine(rag_states), 'screening': screening}
        overall = combine(list(dimensions.values()))
        if not groups and all(s == 'missing' for s in availability):
            overall = 'missing'
        completed = sum(s == 'complete' for s in screening_states)
        return {**dict(expected), 'required_sources': required, 'operations': operations,
                **dimensions, 'overall': overall,
                'document_ids': sorted(set(groups)), 'missing_requirements': missing,
                'unknown_requirements': unknown_requirements,
                'executions': executions, 'reasons': sorted(set(reasons)),
                'screening_percentage': round(completed / len(screening_states) * 100, 2) if screening_states else None,
                'last_screening_at': max((r['updated_at_utc'] for r in executions if r['status'] == 'succeeded'), default=None)}

    def periods(self, query, *, export=False):
        if set(query) - PERIOD_FILTERS:
            raise ValueError('unknown period query')
        offset, limit = _page(query)
        if export:
            offset, limit = 0, 120
        frequency = query.get('frequency', 'monthly')
        if frequency not in {'monthly', 'quarterly', 'yearly'}:
            raise ValueError('invalid frequency')
        if query.get('gaps_only', 'false') not in {'true', 'false'}:
            raise ValueError('invalid gap selector')
        terms, args = [], []
        if query.get('entity'):
            terms.append('entity=?')
            args.append(query['entity'])
        for field, op in (('period_start', '>='), ('period_end', '<=')):
            if query.get(field):
                terms.append(f'{field}{op}?')
                args.append(instant(query[field]))
        if query.get('period_start') and query.get('period_end') and instant(query['period_start']) >= instant(query['period_end']):
            raise ValueError('reversed period filter')
        with self.projection() as db:
            configured = db.execute('SELECT count(*) FROM coverage_expectations').fetchone()[0] > 0
            expected = db.execute('SELECT * FROM coverage_expectations' +
                (' WHERE ' + ' AND '.join(terms) if terms else '') + ' ORDER BY period_start,entity,id', args).fetchall()
            documents = {r['document_id']: _clean(r) for r in db.execute('SELECT * FROM history')}
            associations = self._associations(db)
            predictions = [dict(row) for row in db.execute('''SELECT e.id AS period_id,
                p.id,p.status,p.prediction_count,p.updated_at_utc,
                r.dataset_id,r.coverage_start_utc,r.coverage_end_utc,r.continuous,r.warmup_count,
                r.scoreable_count,r.status AS preparation_status,d.source_count,d.rejected_count,d.duplicate_count,
                count(f.event_id) AS period_feature_count,coalesce(sum(f.is_scoreable),0) AS period_scoreable_count,
                coalesce(sum(f.warmup),0) AS period_warmup_count,count(pr.prediction_id) AS period_prediction_count
                FROM coverage_expectations e JOIN preparation_runs r
                  ON julianday(r.coverage_start_utc)<=julianday(e.period_start)
                  AND julianday(r.coverage_end_utc)>=julianday(e.period_end)
                JOIN prediction_runs p ON p.preparation_id=r.id
                JOIN datasets d ON d.id=r.dataset_id
                LEFT JOIN feature_records f ON f.preparation_id=r.id
                  AND julianday(f.occurred_at_utc)>=julianday(e.period_start)
                  AND julianday(f.occurred_at_utc)<julianday(e.period_end)
                LEFT JOIN predictions pr ON pr.prediction_run_id=p.id AND pr.record_number=f.record_number
                GROUP BY e.id,p.id''')]
            items = [self._period(e, documents, associations, predictions) for e in expected]
        if frequency != 'monthly':
            items = self._group(items, frequency)
        # A base yearly/quarterly definition stays whole in a monthly view.
        counts = {status: sum(i['overall'] == status for i in items) for status in
                  ('complete', 'partial', 'missing', 'pending', 'failed', 'not_applicable', 'unknown')}
        percentage = round(counts['complete'] / len(items) * 100, 2) if items and not counts['unknown'] else None
        screening_counts = {status: sum(i['screening'] == status for i in items) for status in counts}
        last_screening = max((i['last_screening_at'] for i in items if i['last_screening_at']), default=None)
        if query.get('gaps_only') == 'true':
            items = [i for i in items if i['overall'] not in {'complete', 'not_applicable'}]
        return {'contract_version': 1, 'items': items[offset:offset + limit], 'total': len(items),
                'offset': offset, 'limit': limit, 'expectations_configured': configured,
                'coverage_percentage': percentage, 'counts': counts,
                'screening_counts': screening_counts, 'last_successful_screening': last_screening,
                'rag_source_status': self.knowledge_status}

    @staticmethod
    def _group(items, frequency):
        groups = {}
        for item in items:
            date = datetime.fromisoformat(item['period_start'].replace('Z', '+00:00'))
            key = (item['entity'], date.year, (date.month - 1) // 3 if frequency == 'quarterly' else 0)
            groups.setdefault(key, []).append(item)
        result = []
        for members in groups.values():
            first = members[0]
            row = {**first, 'frequency': frequency, 'label': frequency.title() + ' coverage',
                   'period_end': max(m['period_end'] for m in members),
                   'constituent_ids': [m['id'] for m in members]}
            for dimension in ('availability', 'processing', 'rag', 'screening', 'overall'):
                row[dimension] = combine([m[dimension] for m in members])
            for field in ('document_ids', 'missing_requirements', 'unknown_requirements', 'reasons'):
                row[field] = sorted({x for m in members for x in m[field]})
            row['executions'] = [x for m in members for x in m['executions']]
            values = [m['screening_percentage'] for m in members if m['screening_percentage'] is not None]
            row['screening_percentage'] = round(sum(values) / len(values), 2) if values else None
            row['last_screening_at'] = max((m['last_screening_at'] for m in members if m['last_screening_at']), default=None)
            result.append(row)
        return result

    def overview(self, query):
        where, args = self._where(query)
        with self.projection() as db:
            counts = dict(db.execute('SELECT status,count(*) FROM history h' + where + ' GROUP BY status', args))
            categories = dict(db.execute('SELECT category,count(*) FROM history h' + where + ' GROUP BY category', args))
            failed_publications = db.execute('SELECT count(*) FROM history h' + where +
                (' AND ' if where else ' WHERE ') + "document_id LIKE 'rag-failure:%'", args).fetchone()[0]
            latest = db.execute('SELECT max(uploaded_at) FROM history h' + where +
                (' AND ' if where else ' WHERE ') + "status='complete'", args).fetchone()[0]
        period_query = {k: v for k, v in query.items() if k in PERIOD_FILTERS and k not in {'offset', 'limit'}}
        periods = self.periods({**period_query, 'limit': '100'})
        return {'contract_version': 1, 'total_documents': sum(counts.values()) - failed_publications,
                'csv_imports': categories.get('csv', 0),
                'rag_documents': categories.get('rag', 0) - failed_publications if self.knowledge_status == 'available' else None,
                'rag_failed_publications': failed_publications if self.knowledge_status == 'available' else None,
                'processed_documents': counts.get('complete', 0), 'pending_documents': counts.get('pending', 0),
                'failed_documents': counts.get('failed', 0) - failed_publications, 'partial_documents': counts.get('partial', 0),
                'fully_screened_periods': periods['screening_counts']['complete'],
                'partially_screened_periods': periods['screening_counts']['partial'],
                'missing_periods': periods['counts']['missing'],
                'coverage_percentage': periods['coverage_percentage'], 'last_successful_upload': latest,
                'last_successful_screening': periods['last_successful_screening'],
                'rag_source_status': self.knowledge_status,
                'metrics_scope': 'known_records', 'expectations_configured': periods['expectations_configured']}
