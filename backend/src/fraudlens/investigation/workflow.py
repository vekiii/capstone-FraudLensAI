"""Durable bounded investigation boundary; no work in ordinary creation/GET."""
import asyncio
import json
import os
import re
import sqlite3
import time
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fraudlens.investigation.context import CaseContextReader, HistoryReader, outbound_context
from fraudlens.investigation.contribution_sidecar import (
    SidecarInvalid,
    SidecarMissing,
    SidecarReader,
)
from fraudlens.investigation.models import SCHEMA, canonical, digest, validate
from fraudlens.investigation.provider import ProviderError, ScriptedProvider, safe_diagnostic
from fraudlens.investigation.repair import repair_reason
from fraudlens.investigation.report_policy import HUMAN_AUTHORITY_POLICY
from fraudlens.investigation.settings import InvestigationSettings
from fraudlens.investigation.tools import ToolExecutor, content_digest, definitions
from fraudlens.investigation.validation import validate_report

ACTIVE = {'gathering_evidence', 'drafting'}


def owner_dead(owner):
    """Only prove death for our PID-bearing owners; unknown owners expire by lease."""
    match = re.fullmatch(r'worker_(\d+)_[0-9a-f]{32}', owner or '')
    if not match:
        return False
    pid = int(match[1])
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return ctypes.get_last_error() == 87  # invalid PID; access denied is unknown
        try:
            code = wintypes.DWORD()
            return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value != 259
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        pass
    return False


def instant(timestamp=None):
    return datetime.fromtimestamp(timestamp if timestamp is not None else time.time(), UTC).isoformat().replace('+00:00', 'Z')


def event(db, attempt, operation, **values):
    db.execute('INSERT INTO audit_events(attempt_id,content) VALUES (?,?)',
               (attempt, canonical(dict(operation=operation, timestamp=instant(), **values)).decode()))


def _required_read(messages, context):
    """The tool that a small Gemini model must call next, or None when it may choose.

    Without this it wrote a report before reading the case, and 5 of 8 live reports on
    dataset cases never opened the receiver's history. One repeated side is tolerated.
    """
    calls = [item for item in messages if item['type'] == 'tool_call']
    if not calls:
        return 'get_case_facts'
    sides = {call['arguments'].get('account_side') for call in calls if call['name'] == 'get_account_history'}
    if context['history']['availability'] == 'available' and len(sides) < 2 and len(calls) < 4:
        return 'get_account_history'
    return None


class InvestigationService:
    def __init__(self, repository, knowledge, settings=None, provider_factory=None, history_reader=None):
        self.repo, self.knowledge = repository, knowledge
        self.settings = settings or InvestigationSettings()
        self.provider_factory = provider_factory or self._provider
        dataset_reader = None
        if self.settings.source == 'dataset':
            if self.settings.model_case_bridge_root is not None:
                from fraudlens.bridge_reader import BridgeReader
                dataset_reader = BridgeReader(
                    self.settings.model_case_bridge_root, self.settings.model_case_bridge_manifest_sha256,
                )
            else:
                from fraudlens.investigation.dataset import DatasetReader
                dataset_reader = DatasetReader(self.settings.dataset_run_store, self.settings.dataset_store,
                                               self.settings.dataset_score_source,
                                               history_index=self.settings.dataset_history_index,
                                               history_index_sha256=self.settings.dataset_history_index_sha256)
        self.context_reader = CaseContextReader(dataset_reader=dataset_reader)
        self.history_reader = history_reader or (HistoryReader(dataset_reader=dataset_reader)
                                                 if dataset_reader is not None else None)
        self.semantic_selector = None
        self.sidecar_reader = (SidecarReader(self.settings.local_contribution_path,
                                           self.settings.local_contribution_sha256)
            if self.settings.local_contribution_path is not None else None)

    def _local_contribution(self, context):
        if self.sidecar_reader is None or context['source_mode'] != 'dataset':
            return 'unavailable', None
        try:
            binding = self.context_reader.dataset_reader._binding(case_id=context['case_id'])
            return 'available', self.sidecar_reader.read(binding, context)
        except SidecarMissing:
            return 'unavailable', None
        except (SidecarInvalid, ValueError, OSError, KeyError, TypeError):
            return 'invalid', None

    def _provider(self, binding):
        if binding['provider_mode'] == 'test':
            return ScriptedProvider(binding.get('test_scenario', 'grounded'))
        if binding['provider_mode'] == 'google':
            from fraudlens.investigation.provider_google import GoogleProvider
            limits = binding.get('limits', {})
            timeout = limits.get('request_timeout_seconds', 30)
            return GoogleProvider(self.settings.google_api_key.get_secret_value(), binding['requested_model'],
                                  prompt=binding['prompt'],
                                  request_timeout_cap=30 if timeout <= 30 else 45 if timeout <= 45 else 60,
                                  output_token_cap=8192 if limits.get('max_output_tokens', 4096) > 4096 else 4096)
        from fraudlens.investigation.provider import OpenAIProvider
        cap_args = {'request_timeout_cap': 45} if (binding.get('semantic_profile') in ('v7', 'v8')
            and binding.get('limits', {}).get('request_timeout_seconds', 30) > 30) else {}
        if binding.get('limits', {}).get('request_timeout_seconds', 30) > 45:
            cap_args['request_timeout_cap'] = 60
        if binding.get('report_strict_sections') is True:
            cap_args['strict_case_sections'] = True
        if binding.get('report_parallel_tools') is True:
            cap_args['parallel_tools'] = True
        if binding.get('report_reasoning_effort') is not None:
            cap_args['reasoning_effort'] = binding['report_reasoning_effort']
        if binding.get('limits', {}).get('max_output_tokens', 4096) > 4096:
            cap_args['output_token_cap'] = 8192
        return OpenAIProvider(self.settings.api_key.get_secret_value(), binding['requested_model'],
                              prompt=binding['prompt'], **cap_args)

    def events(self, attempt_id):
        with self.repo.connection() as db:
            return [json.loads(row[0]) for row in db.execute(
                'SELECT content FROM audit_events WHERE attempt_id=? ORDER BY id', (attempt_id,))]

    def binding(self, attempt_id):
        return next(item for item in self.events(attempt_id) if item['operation'] == 'binding')

    def context(self, attempt_id):
        row = self.repo.get(attempt_id)
        with self.repo.connection() as db:
            data = db.execute('SELECT content FROM contexts WHERE revision=?', (row['context_revision'],)).fetchone()
        return validate('InvestigationContext', json.loads(data[0]))

    def create(self, request, actor, request_key):
        request = validate('CreateRequest', request)
        UUID(request_key)
        with self.repo.connection() as db:
            saved = db.execute("SELECT payload_digest,response FROM request_keys WHERE actor=? AND operation='create' AND request_key=?",
                               (actor, request_key)).fetchone()
        if saved:
            row = json.loads(saved[1])
            context = self.context(row['attempt_id'])
            if saved[0] != digest(dict(context=context, payload=request)):
                raise ValueError('request_conflict')
            return self._project(row, context, [self.binding(row['attempt_id'])], [])
        context = self.context_reader.resolve(request['case_id'], request['source_mode'], request['snapshot_ref'])
        corpus, retrieval = self.knowledge.latest('corpus'), self.knowledge.latest('retrieval')
        self.knowledge.corpus(corpus)
        self.knowledge.configuration(retrieval)
        if self.settings.provider == 'openai' and not self.settings.api_key.get_secret_value():
            raise ValueError('provider_unavailable')
        if self.settings.provider == 'google' and not self.settings.google_api_key.get_secret_value():
            raise ValueError('provider_unavailable')
        from fraudlens.investigation.models import ROOT
        prompt_version = self.settings.report_prompt
        base_version = 'v6' if prompt_version == 'v7' else prompt_version
        prompt_dir = ROOT / 'prompts/application'
        prompt = (prompt_dir / f'investigation-{base_version}.md').read_text(encoding='utf-8')
        if prompt_version == 'v7':
            prompt += '\n\n' + (prompt_dir / 'investigation-missing-evidence-v1.md').read_text(encoding='utf-8')
        if self.settings.provider == 'google':
            prompt += '\n\n' + (prompt_dir / 'report-evidence-use-v1.md').read_text(encoding='utf-8')
        if self.settings.semantic_retrieval:
            prompt += '\n\n' + (ROOT / 'prompts/application/semantic-worker-addendum-v1.md').read_text(encoding='utf-8')
        if self.settings.report_parallel_tools:
            prompt += '\n\n' + (ROOT / 'prompts/application/report-parallel-history-v1.md').read_text(encoding='utf-8')
        if self.settings.report_strict_sections:
            prompt += '\n\n' + (ROOT / 'prompts/application/report-source-sections-v1.md').read_text(encoding='utf-8')
        limits = {key: getattr(self.settings, key) for key in (
            'max_provider_requests', 'max_tool_calls', 'total_timeout_seconds', 'request_timeout_seconds',
            'max_input_bytes', 'max_output_tokens', 'max_response_bytes')}
        binding = dict(corpus_version=corpus, retrieval_version=retrieval, prompt=prompt,
                       prompt_version=digest(prompt), limits=limits, timestamp=instant(),
                       provider_mode=self.settings.provider, requested_model=(
                           self.settings.model.get_secret_value() if self.settings.provider == 'openai'
                           else self.settings.google_model.get_secret_value() if self.settings.provider == 'google'
                           else None),
                       test_scenario=getattr(self.settings, 'test_scenario', 'grounded'),
                       report_policy=HUMAN_AUTHORITY_POLICY)
        if self.sidecar_reader is not None:
            contribution_status, sidecar = self._local_contribution(context)
            binding['local_contribution_status'] = contribution_status
            if sidecar is not None:
                binding['local_contribution_sidecar'] = sidecar
        if self.settings.report_parallel_tools:
            binding['report_parallel_tools'] = True
        if self.settings.report_strict_sections:
            binding['report_strict_sections'] = True
        if self.settings.report_reasoning_effort is not None:
            binding['report_reasoning_effort'] = self.settings.report_reasoning_effort
        if prompt_version in ('v6', 'v7'):
            binding['history_bounds_version'] = 1
        if self.settings.provider == 'google':
            # A cut history otherwise shows only its oldest events. Bound per run: saved
            # evidence and the frozen evaluation keep the original selection.
            binding['history_selection'] = 'newest'
        if self.settings.semantic_retrieval:
            from fraudlens.investigation.retrieval_semantic_v6 import (
                policy_identity,
                request_payload,
            )
            passages = self.knowledge.passages(corpus)
            profile_args = {'profile': self.settings.semantic_profile} if self.settings.semantic_profile != 'v6' else {}
            request_payload('Validate semantic source pool', passages, binding['requested_model'], **profile_args)
            binding['semantic_policy_version'] = policy_identity(binding['requested_model'], passages, **profile_args)
            if profile_args:
                binding['semantic_profile'] = self.settings.semantic_profile
            from fraudlens.investigation.semantic_runtime import runtime_revision
            binding['semantic_runtime_revision'] = runtime_revision()
        row = self.repo.create(context, actor, 'create', request_key, request, binding=binding)
        # Repository keeps the original creation row, even after worker progress.
        return self._project(row, context, [self.binding(row['attempt_id'])], [])

    def _reconcile(self, attempt_id):
        with self.repo.transaction() as db:
            row = db.execute('SELECT state,revision FROM attempts WHERE attempt_id=?', (attempt_id,)).fetchone()
            lease = db.execute('SELECT attempt_id,expires,owner FROM worker_lease WHERE singleton=1').fetchone()
            if row and row[0] in ACTIVE and (lease[0] != attempt_id or lease[1] < time.time() or owner_dead(lease[2])):
                self._failure(db, attempt_id, row[1], 'interrupted')

    def _failure(self, db, attempt_id, revision, code, unknown=False, diagnostic=None):
        allowed = SCHEMA['$defs']['Failure']['properties']['code']['enum']
        code = code if code in allowed else 'context_unavailable'
        pending = db.execute("SELECT 1 FROM provider_dispatches WHERE attempt_id=? AND outcome IN ('pending','unknown')",
                             (attempt_id,)).fetchone()
        event(db, attempt_id, 'failure', failure=validate('Failure', dict(code=code,
            message='Investigation ended with a controlled limitation or failure.', outcome_unknown=unknown or bool(pending))),
            **({'diagnostic': safe_diagnostic(diagnostic)} if diagnostic else {}))
        db.execute("UPDATE provider_dispatches SET outcome='unknown' WHERE attempt_id=? AND outcome='pending'", (attempt_id,))
        self.repo._transition(db, attempt_id, revision, 'failed')

    def fail(self, attempt_id, code, unknown=False, diagnostic=None):
        with self.repo.transaction() as db:
            row = db.execute('SELECT state,revision FROM attempts WHERE attempt_id=?', (attempt_id,)).fetchone()
            if row and row[0] in ACTIVE | {'created'}:
                self._failure(db, attempt_id, row[1], code, unknown, diagnostic)

    def read(self, attempt_id):
        validate('AttemptId', attempt_id)
        self._reconcile(attempt_id)
        # One SQLite read snapshot prevents mixed state/report projections under polling.
        with self.repo.connection() as db:
            db.execute('BEGIN')
            return self._transaction_view(db, attempt_id)

    def _project(self, row, context, events, steps):
        attempt_id = row['attempt_id']
        binding = next(item for item in events if item['operation'] == 'binding')
        latest = {item['operation']: item for item in events}
        trace = [dict(sequence=i + 1, name=item['name'],
                      status='failed' if item['status'] == 'reserved' else item['status'],
                      elapsed_ms=item.get('elapsed_ms', 0), evidence_refs=item.get('evidence_refs', []))
                 for i, item in enumerate(steps)]
        completed = [item for item in events if item['operation'] == 'dispatch_result']
        returned_model = next((item['returned_model'] for item in reversed(completed)
                               if item.get('returned_model')), None)
        review = latest.get('analyst_review', {}).get('review')
        report = latest.get('report', {}).get('report')
        if report and review:
            report = dict(report, semantic_review='reviewed_with_notes')
        return validate('RunView', dict(contract_version=1, run_id=row['run_id'], attempt_id=attempt_id,
            parent_attempt_id=binding.get('parent_attempt_id'), case_id=context['case_id'], context_revision=row['context_revision'],
            source_mode=context['source_mode'], snapshot_ref=context['snapshot_ref'],
            corpus_version=binding['corpus_version'], retrieval_version=binding['retrieval_version'],
            provider_mode=binding['provider_mode'], requested_model=binding['requested_model'],
            returned_model=returned_model, state=row['state'], revision=row['revision'],
            created_at=instant(row['created_at']), updated_at=next(
                (item['timestamp'] for item in reversed(events) if 'timestamp' in item), instant(row['created_at'])),
            budget=dict(provider_requests=row['provider_requests'], tool_calls=len(steps),
                repairs=sum(item['operation'] == 'repair' for item in events),
                transient_retries=sum(item['operation'] == 'transient_retry' for item in events),
                deadline=latest.get('worker_started', {}).get('deadline')),
            trace=trace, report=report, review=review,
            failure=latest.get('failure', {}).get('failure')))

    def _transaction_view(self, db, attempt_id):
        db.row_factory = sqlite3.Row
        record = db.execute('SELECT * FROM attempts WHERE attempt_id=?', (attempt_id,)).fetchone()
        if record is None:
            raise ValueError('Investigation not found')
        row = dict(record)
        context = json.loads(db.execute('SELECT content FROM contexts WHERE revision=?', (row['context_revision'],)).fetchone()[0])
        events = [json.loads(r[0]) for r in db.execute('SELECT content FROM audit_events WHERE attempt_id=? ORDER BY id', (attempt_id,))]
        steps = [json.loads(r[0]) for r in db.execute('SELECT content FROM tool_steps WHERE attempt_id=? ORDER BY sequence', (attempt_id,))]
        result = self._project(row, context, events, steps)
        db.row_factory = None
        return result

    def cancel(self, attempt_id, revision, actor, key):
        self.read(attempt_id)
        payload = dict(attempt_id=attempt_id, revision=revision)
        with self.repo.transaction() as db:
            replay = self.repo.replay(db, actor, 'cancel', key, payload)
            if replay:
                return replay
            row = db.execute('SELECT state,revision FROM attempts WHERE attempt_id=?', (attempt_id,)).fetchone()
            if row[1] != revision:
                raise ValueError('revision_conflict')
            if row[0] not in ACTIVE | {'created'}:
                raise ValueError('invalid_transition')
            pending = db.execute("SELECT 1 FROM provider_dispatches WHERE attempt_id=? AND outcome IN ('pending','unknown')", (attempt_id,)).fetchone()
            if pending:
                event(db, attempt_id, 'failure', failure=dict(code='interrupted',
                      message='Cancelled; prior provider outcome and spend may be unknown.', outcome_unknown=True))
            db.execute("UPDATE provider_dispatches SET outcome='unknown' WHERE attempt_id=? AND outcome='pending'", (attempt_id,))
            self.repo._transition(db, attempt_id, revision, 'cancelled')
            event(db, attempt_id, 'cancel', actor=actor)
            result = self._transaction_view(db, attempt_id)
            self.repo.remember(db, actor, 'cancel', key, payload, result)
            return result

    def retry(self, attempt_id, revision, reuse, actor, key):
        validate('RetryRequest', dict(reuse_evidence=reuse))
        parent = self.read(attempt_id)
        payload = dict(attempt_id=attempt_id, revision=revision, reuse_evidence=reuse)
        # Replay succeeds even if dependencies have changed since the accepted action.
        with self.repo.connection() as db:
            replay = self.repo.replay(db, actor, 'retry', key, payload)
            if replay:
                return replay
        context = self.context_reader.resolve(parent['case_id'], parent['source_mode'], parent['snapshot_ref'])
        if context['context_revision'] != parent['context_revision']:
            raise ValueError('stale_snapshot')
        binding = dict(self.binding(attempt_id))
        current_contribution_status, current_sidecar = self._local_contribution(context)
        if reuse and binding.get('local_contribution_sidecar') is not None and (
                current_sidecar != binding['local_contribution_sidecar']):
            raise ValueError('stale_snapshot')
        if not reuse:
            binding.pop('local_contribution_sidecar', None)
            if self.sidecar_reader is not None:
                binding['local_contribution_status'] = current_contribution_status
                if current_sidecar is not None:
                    binding['local_contribution_sidecar'] = current_sidecar
        corpus, retrieval = self.knowledge.latest('corpus'), self.knowledge.latest('retrieval')
        self.knowledge.corpus(corpus)
        self.knowledge.configuration(retrieval)
        if reuse and (corpus != binding['corpus_version'] or retrieval != binding['retrieval_version']):
            raise ValueError('stale_snapshot')
        if binding.get('semantic_policy_version'):
            from fraudlens.investigation.retrieval_semantic_v6 import policy_identity
            profile_args = {'profile': binding['semantic_profile']} if binding.get('semantic_profile', 'v6') != 'v6' else {}
            policy = policy_identity(binding['requested_model'], self.knowledge.passages(corpus), **profile_args)
            if reuse and policy != binding['semantic_policy_version']:
                raise ValueError('stale_snapshot')
            binding['semantic_policy_version'] = policy
            from fraudlens.investigation.semantic_runtime import runtime_revision
            if reuse and binding.get('semantic_runtime_revision') != runtime_revision():
                raise ValueError('stale_snapshot')
            binding['semantic_runtime_revision'] = runtime_revision()
        items = self.evidence(attempt_id) if reuse else []
        # Recompute facts/history and resolve exact archived passages; digest alone is insufficient.
        executor = ToolExecutor(self.repo, attempt_id, '', context, self.knowledge, corpus, retrieval,
            history_reader=self.history_reader if (binding.get('history_bounds_version') == 1
                or binding.get('local_contribution_sidecar') is not None) else None,
            history_bounds=binding.get('history_bounds_version') == 1,
            local_sidecar=binding.get('local_contribution_sidecar'),
            newest_history=binding.get('history_selection') == 'newest')
        for item in items:
            if item['content_sha256'] != content_digest(item):
                raise ValueError('stale_snapshot')
            if item['kind'] == 'procedure':
                if item['passage'] != self.knowledge.passage(corpus, item['passage']['passage_id']):
                    raise ValueError('stale_snapshot')
            else:
                expected, _ = (executor._case() if item['kind'] == 'case_fact' else
                               executor._history(json.loads(item['text'].split('\n', 1)[-1])['account_side']))
                if item['content_sha256'] not in {one['content_sha256'] for one in expected}:
                    raise ValueError('stale_snapshot')
        binding.update(corpus_version=corpus, retrieval_version=retrieval,
                       parent_attempt_id=attempt_id, timestamp=instant())
        child = 'att_' + uuid4().hex
        with self.repo.transaction() as db:
            replay = self.repo.replay(db, actor, 'retry', key, payload)
            if replay:
                return replay
            state, current_revision = db.execute('SELECT state,revision FROM attempts WHERE attempt_id=?', (attempt_id,)).fetchone()
            if current_revision != revision:
                raise ValueError('revision_conflict')
            if state not in ('failed', 'cancelled', 'needs_information'):
                raise ValueError('invalid_transition')
            # Reserve the parent revision atomically so two distinct retries cannot fork it.
            db.execute('UPDATE attempts SET revision=revision+1 WHERE attempt_id=? AND revision=?', (attempt_id, revision))
            db.execute('INSERT INTO attempts VALUES (?,?,?,?,?,?,?)',
                       (child, parent['run_id'], parent['context_revision'], 'created', 1, 0, time.time()))
            event(db, attempt_id, 'retry_child', child_attempt_id=child, actor=actor)
            event(db, child, 'binding', **{k: v for k, v in binding.items() if k not in ('operation', 'timestamp')})
            event(db, child, 'retry', parent_attempt_id=attempt_id, prior_provider_requests=parent['budget']['provider_requests'],
                  prior_outcome_unknown=bool(parent['failure'] and parent['failure']['outcome_unknown']),
                  notice='Explicit retry may incur additional spend; prior usage is not assumed zero.', actor=actor)
            for item in items:
                copied = dict(item, evidence_id='ev_' + uuid4().hex, attempt_id=child, created_at=instant())
                validate('Evidence', copied)
                db.execute('INSERT INTO evidence_items VALUES (?,?,?)', (copied['evidence_id'], child, canonical(copied).decode()))
                event(db, child, 'evidence_reused', evidence_id=copied['evidence_id'], parent_evidence_id=item['evidence_id'])
            result = self._transaction_view(db, child)
            self.repo.remember(db, actor, 'retry', key, payload, result)
            return result

    def evidence(self, attempt_id):
        self.repo.get(attempt_id)
        with self.repo.connection() as db:
            return [validate('Evidence', json.loads(row[0])) for row in db.execute(
                'SELECT content FROM evidence_items WHERE attempt_id=? ORDER BY rowid', (attempt_id,))]

    def _claim(self, attempt_id, owner, seconds):
        return self.repo.claim(attempt_id, owner, seconds)

    async def _semantic_find(self, attempt_id, owner, binding, provider, query, deadline):
        from fraudlens.investigation.provider import Turn
        from fraudlens.investigation.retrieval_semantic_v6 import (
            policy_identity,
            project_selection,
            request_payload,
        )
        limits = binding['limits']
        remaining = min(deadline - time.monotonic(), limits['request_timeout_seconds'], 30)
        if remaining <= 0 or self.read(attempt_id)['budget']['provider_requests'] >= limits['max_provider_requests']:
            raise ProviderError('budget_exhausted')
        passages = self.knowledge.passages(binding['corpus_version'])
        if self.knowledge.latest('corpus') != binding['corpus_version']:
            raise ProviderError('stale_snapshot')
        from fraudlens.investigation.semantic_runtime import runtime_revision
        if binding.get('semantic_runtime_revision') != runtime_revision():
            raise ProviderError('stale_snapshot')
        profile_args = {'profile': binding['semantic_profile']} if binding.get('semantic_profile', 'v6') != 'v6' else {}
        policy = policy_identity(binding['requested_model'], passages, **profile_args)
        if policy != binding['semantic_policy_version'] or provider.model != binding['requested_model']:
            raise ProviderError('stale_snapshot')
        payload = request_payload(query, passages, binding['requested_model'], **profile_args)
        if len(canonical(payload)) > limits['max_input_bytes'] or limits['max_output_tokens'] < 2048:
            raise ProviderError('budget_exhausted')
        sequence = self.repo.reserve_dispatch(attempt_id, owner)
        try:
            if hasattr(provider, 'transport'):
                provider.transport.input_limit = limits['max_input_bytes']
                provider.transport.limit = limits['max_response_bytes']
            async with asyncio.timeout(remaining):
                if self.semantic_selector is not None:
                    selection, audit = await self.semantic_selector(provider, query, passages)
                else:
                    from fraudlens.investigation.semantic_response_audit import audited_selection
                    def capture(raw):
                        with self.repo.transaction() as db:
                            state = db.execute('SELECT state FROM attempts WHERE attempt_id=?', (attempt_id,)).fetchone()
                            event(db, attempt_id, 'semantic_raw_response', sequence=sequence,
                                  late=not state or state[0] not in ACTIVE, raw_response=raw)
                    selection, audit = await audited_selection(provider, query, passages, capture, **profile_args)
            original = self.context(attempt_id)
            current_context = self.context_reader.resolve(original['case_id'], original['source_mode'], original['snapshot_ref'])
            if current_context['context_revision'] != original['context_revision']:
                raise ProviderError('stale_snapshot')
            if self.knowledge.latest('corpus') != binding['corpus_version']:
                raise ProviderError('stale_snapshot')
            if binding['semantic_runtime_revision'] != runtime_revision():
                raise ProviderError('stale_snapshot')
            if time.monotonic() >= deadline:
                raise ProviderError('budget_exhausted')
            result = project_selection(query, passages, selection, binding['corpus_version'], policy)
            turn = Turn('draft', returned_model=audit.get('returned_model'), request_id=audit.get('request_id'),
                        usage=audit.get('usage'))
            self._dispatch_result(attempt_id, sequence, 'completed', turn, owner)
            with self.repo.transaction() as db:
                event(db, attempt_id, 'semantic_selection', sequence=sequence, policy_version=policy,
                      selection=selection)
            return result
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            try:
                self._dispatch_result(attempt_id, sequence, 'unknown', owner=owner)
            except ValueError:
                pass
            code = ('budget_exhausted' if isinstance(exc, TimeoutError) else
                    exc.code if isinstance(exc, ProviderError) else 'context_unavailable')
            raise ProviderError(code, outcome_unknown=True) from None

    def _dispatch_result(self, attempt_id, sequence, outcome, turn=None, owner=None, diagnostic=None):
        with self.repo.transaction() as db:
            row = db.execute('SELECT state FROM attempts WHERE attempt_id=?', (attempt_id,)).fetchone()
            lease = db.execute('SELECT attempt_id,owner,expires FROM worker_lease WHERE singleton=1').fetchone()
            if (not row or row[0] not in ACTIVE or lease[0] != attempt_id
                    or (owner is not None and lease[1] != owner) or lease[2] < time.time()):
                raise ValueError('stale_worker')
            changed = db.execute("UPDATE provider_dispatches SET outcome=? WHERE attempt_id=? AND sequence=? AND outcome='pending'",
                                 (outcome, attempt_id, sequence)).rowcount
            if not changed:
                raise ValueError('stale_worker')
            event(db, attempt_id, 'dispatch_result', sequence=sequence, outcome=outcome,
                  returned_model=turn.returned_model if turn else None,
                  request_id=turn.request_id if turn else None, usage=turn.usage if turn else None,
                  private_items=list(turn.private_items) if turn else [],
                  **({'diagnostic': safe_diagnostic(diagnostic)} if diagnostic else {}))

    def _complete(self, attempt_id, owner, report):
        with self.repo.transaction() as db:
            row = db.execute('SELECT state,revision FROM attempts WHERE attempt_id=?', (attempt_id,)).fetchone()
            lease = db.execute('SELECT attempt_id,owner,expires FROM worker_lease WHERE singleton=1').fetchone()
            if row[0] != 'drafting' or lease[:2] != (attempt_id, owner) or lease[2] < time.time():
                raise ValueError('stale_worker')
            content = dict(attempt_id=attempt_id, context_revision=report['context_revision'], draft=report['draft'])
            db.execute('INSERT INTO reports VALUES (?,?,?)',
                       (report['report_id'], attempt_id, canonical(content).decode()))
            event(db, attempt_id, 'report', report=report)
            self.repo._transition(db, attempt_id, row[1], report['draft']['outcome'])
            db.execute('UPDATE worker_lease SET attempt_id=NULL,owner=NULL,expires=NULL WHERE singleton=1 AND owner=?', (owner,))

    async def work_once(self):
        with self.repo.connection() as db:
            active = [row[0] for row in db.execute("SELECT attempt_id FROM attempts WHERE state IN ('gathering_evidence','drafting')")]
        for attempt in active:
            self._reconcile(attempt)
        with self.repo.connection() as db:
            row = db.execute("SELECT attempt_id FROM attempts WHERE state='created' ORDER BY created_at,attempt_id LIMIT 1").fetchone()
        if row is None:
            return None
        attempt_id, owner = row[0], f'worker_{os.getpid()}_' + uuid4().hex
        binding, context = self.binding(attempt_id), self.context(attempt_id)
        limits = binding['limits']
        try:
            expires = self._claim(attempt_id, owner, limits['total_timeout_seconds'])
        except ValueError:
            return None
        deadline = time.monotonic() + max(0, expires - time.time())
        status, sidecar = self._local_contribution(context)
        if (binding.get('local_contribution_status') != 'available'
                or sidecar is None
                or sidecar != binding.get('local_contribution_sidecar')):
            sidecar = None
        projected = outbound_context(context, self.repo.get(attempt_id)['run_id'])
        if sidecar is not None:
            projected['notice'] = ('Synthetic benchmark; published v2 explanation was unavailable. '
                'A separately verified local log-odds contribution sidecar is available through case facts. '
                'Contributions are not causal findings or a calibrated probability.')
        messages = [dict(type='context', data=projected)]
        retries, repairs = 0, 0
        provider = None
        try:
            if binding.get('report_policy') not in (None, HUMAN_AUTHORITY_POLICY):
                raise ProviderError('unsupported_capability')
            self.context_reader.resolve(context['case_id'], context['source_mode'], context['snapshot_ref'])
            provider = self.provider_factory(binding)
            executor = ToolExecutor(self.repo, attempt_id, owner, context, self.knowledge,
                                    binding['corpus_version'], binding['retrieval_version'],self.history_reader,
                                    history_bounds=binding.get('history_bounds_version') == 1,
                                    local_sidecar=sidecar,
                                    newest_history=binding.get('history_selection') == 'newest')
            while True:
                view = self.read(attempt_id)
                remaining = deadline - time.monotonic()
                if view['state'] not in ACTIVE or remaining <= 0:
                    raise ProviderError('budget_exhausted')
                if view['budget']['provider_requests'] >= limits['max_provider_requests']:
                    raise ProviderError('budget_exhausted')
                sequence = self.repo.reserve_dispatch(attempt_id, owner)
                cap = 45 if binding.get('semantic_profile') in ('v7', 'v8') else 30
                if binding.get('history_bounds_version') == 1 and binding.get('semantic_profile') == 'v8':
                    cap = 60
                if binding['provider_mode'] == 'google':
                    cap = 60  # free Gemini models can take over 30 s; the configured timeout still applies
                request_limits = dict(request_timeout=min(cap, limits['request_timeout_seconds'], remaining),
                    max_input_bytes=limits['max_input_bytes'], max_output_tokens=limits['max_output_tokens'],
                    max_response_bytes=limits['max_response_bytes'])
                required = _required_read(messages, context) if binding['provider_mode'] == 'google' else None
                if required:
                    request_limits['tool_choice'] = dict(type='function', name=required)
                # Gemini drafts often need the one allowed repair, so gathering stops a request earlier.
                spare = int(binding['provider_mode'] == 'google' and not required)
                if repairs or sequence >= limits['max_provider_requests'] - spare:
                    # Tool gathering cannot consume the last chance to draft.
                    request_limits['tool_choice'] = 'none'
                try:
                    async with asyncio.timeout(request_limits['request_timeout']):
                        turn = await provider.next_turn(messages, definitions(), SCHEMA['$defs']['ReportDraft'], request_limits)
                except (TimeoutError, ProviderError) as error:
                    exc = (ProviderError('provider_failure', retryable=True, outcome_unknown=True,
                           diagnostic=dict(reason='request_timeout')) if isinstance(error, TimeoutError) else error)
                    if deadline - time.monotonic() <= 0:
                        # An expired lease cannot accept a dispatch-result write.
                        raise ProviderError('budget_exhausted', outcome_unknown=exc.outcome_unknown,
                                            diagnostic=dict(reason='attempt_timeout')) from None
                    self._dispatch_result(attempt_id, sequence, 'unknown' if exc.outcome_unknown else 'failed',
                                          owner=owner, diagnostic=exc.diagnostic)
                    if (exc.retryable and retries == 0 and 0 <= exc.retry_after <= 2
                            and exc.code != 'provider_access' and sequence < limits['max_provider_requests']):
                        retries += 1
                        with self.repo.transaction() as db:
                            event(db, attempt_id, 'transient_retry',
                                  **({'diagnostic': safe_diagnostic(exc.diagnostic)} if exc.diagnostic else {}))
                        async with asyncio.timeout(max(0, deadline - time.monotonic())):
                            await asyncio.sleep(exc.retry_after)
                        continue
                    raise exc from None
                self._dispatch_result(attempt_id, sequence, 'completed', turn, owner)
                if time.monotonic() >= deadline:
                    raise ProviderError('budget_exhausted')
                if turn.kind in ('refusal', 'incomplete'):
                    raise ProviderError('provider_' + turn.kind)
                if turn.kind == 'tools' and turn.calls:
                    for call in turn.calls:
                        if self.read(attempt_id)['budget']['tool_calls'] >= limits['max_tool_calls']:
                            raise ProviderError('budget_exhausted')
                        if time.monotonic() >= deadline:
                            raise ProviderError('budget_exhausted')
                        try:
                            if call['name'] == 'search_procedures' and binding.get('semantic_policy_version'):
                                async def semantic_query(query):
                                    return await self._semantic_find(attempt_id, owner, binding, provider, query, deadline)
                                result = await executor.execute_semantic(call['call_id'], call['arguments'], semantic_query)
                            else:
                                result = executor.execute(call['call_id'], call['name'], call['arguments'])
                        except ValueError as exc:
                            if 'budget' in str(exc):
                                raise ProviderError('budget_exhausted') from None
                            raise ProviderError('tool_result_too_large' if str(exc) == 'tool_result_too_large' else 'context_unavailable') from None
                        messages.extend([dict(type='tool_call', **call),
                                         dict(type='tool_result', call_id=call['call_id'], result=result)])
                    continue
                if turn.kind != 'draft' or turn.draft is None:
                    raise ProviderError('provider_incomplete')
                with self.repo.transaction() as db:
                    current = db.execute('SELECT state,revision FROM attempts WHERE attempt_id=?', (attempt_id,)).fetchone()
                    if current[0] == 'gathering_evidence':
                        self.repo._transition(db, attempt_id, current[1], 'drafting')
                        event(db, attempt_id, 'state', state='drafting')
                    elif current[0] != 'drafting':
                        raise ProviderError('interrupted')
                try:
                    report = validate_report(turn.draft, self.evidence(attempt_id), attempt_id,
                        context['context_revision'], context, binding['corpus_version'],
                        report_policy=binding.get('report_policy'))
                except ValueError as exc:
                    if repairs:
                        raise ProviderError('output_invalid') from None
                    repairs += 1
                    reason = repair_reason(exc)
                    with self.repo.transaction() as db:
                        event(db, attempt_id, 'repair', reason=reason)
                    messages.append(dict(type='repair', code='output_invalid', reason=reason))
                    continue
                self._complete(attempt_id, owner, report)
                break
        except ProviderError as exc:
            self.fail(attempt_id, exc.code, exc.outcome_unknown, exc.diagnostic)
        except TimeoutError:
            self.fail(attempt_id, 'budget_exhausted')
        except (ValueError, OSError, KeyError):
            self.fail(attempt_id, 'stale_snapshot')
        except asyncio.CancelledError:
            self.fail(attempt_id, 'interrupted', True)
            raise
        finally:
            if provider is not None and hasattr(provider, 'aclose'):
                # Closing a transport must not strand the CLI after state is saved.
                # asyncio cancellation is cooperative; host suspension/blocking code
                # still cannot be bounded by an in-process coroutine timeout.
                status = None
                try:
                    async with asyncio.timeout(min(1, max(0, deadline - time.monotonic()))):
                        await provider.aclose()
                except TimeoutError:
                    status = 'timeout'
                except Exception:
                    status = 'failed'
                if status:
                    with self.repo.transaction() as db:
                        event(db, attempt_id, 'provider_cleanup', status=status)
        return self.read(attempt_id)
