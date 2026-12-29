"""Gemini generateContent over mocked HTTP only: request shape, tools, continuation, errors.

The request and response field names follow the v1beta discovery document
(revision 20261203). No real key or network is used.
"""
import asyncio
import json

import httpx2
import pytest

from fraudlens.investigation.context import CaseContextReader, outbound_context
from fraudlens.investigation.models import SCHEMA, canonical
from fraudlens.investigation.provider import ProviderError, compile_report_schema
from fraudlens.investigation.provider_google import (
    GoogleProvider,
    function_declarations,
    gemini_schema,
)
from fraudlens.investigation.tools import definitions

KEY = 'TEST-KEY-NOT-REAL'
MODEL = 'gemini-test-flash'
URL = f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent'
LIMITS = dict(request_timeout=1, max_input_bytes=100000, max_output_tokens=4096, max_response_bytes=2097152)
RESULT = dict(status='completed', evidence=[], returned_count=0, eligible_count=0, truncated=False)


def messages():
    return [dict(type='context', data=outbound_context(
        CaseContextReader().resolve('CASE-001', 'fixture', None), 'inv_' + 'a' * 32))]


def reply(parts, finish='STOP', **extra):
    return dict(candidates=[dict(content=dict(role='model', parts=parts), finishReason=finish, index=0)],
                modelVersion='gemini-test-flash-001', responseId='resp-1',
                usageMetadata=dict(promptTokenCount=10, candidatesTokenCount=5, totalTokenCount=15), **extra)


def draft_text():
    return json.dumps(dict(outcome='needs_information', summary=[], observed_facts=[], indicators=[],
                           procedures=[], missing_information=[], limitations=[], hypotheses=[], citations=[]))


def run(handler, steps, limits=None):
    """steps: list of conversation lists; returns the turns."""
    async def main():
        provider = GoogleProvider(KEY, MODEL, prompt='SYSTEM PROMPT', transport=httpx2.MockTransport(handler))
        try:
            return [await provider.next_turn(step, definitions(), SCHEMA['$defs']['ReportDraft'], limits or LIMITS)
                    for step in steps]
        finally:
            await provider.aclose()
    return asyncio.run(main())


def test_request_shape_and_draft():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx2.Response(200, json=reply([dict(text=draft_text())]))

    [turn] = run(handler, [messages()])
    request = seen[0]
    body = json.loads(request.content)
    assert str(request.url) == URL and request.method == 'POST'
    assert request.headers['x-goog-api-key'] == KEY and KEY.encode() not in request.content
    assert request.headers['accept-encoding'] == 'identity'
    assert body['systemInstruction'] == {'parts': [{'text': 'SYSTEM PROMPT'}]}
    assert body['contents'] == [{'role': 'user', 'parts': [{'text': canonical(messages()[0]['data']).decode()}]}]
    declarations = body['tools'][0]['functionDeclarations']
    assert [d['name'] for d in declarations] == [t['name'] for t in definitions()]
    assert all(d['parametersJsonSchema'] == t['parameters'] for d, t in zip(declarations, definitions()))
    assert body['toolConfig'] == {'functionCallingConfig': {'mode': 'AUTO'}}
    config = body['generationConfig']
    assert config['maxOutputTokens'] == 4096 and config['responseMimeType'] == 'application/json'
    assert config['responseJsonSchema'] == gemini_schema()
    assert body['store'] is False
    assert turn.kind == 'draft' and turn.draft == json.loads(draft_text())
    assert (turn.returned_model, turn.request_id) == ('gemini-test-flash-001', 'resp-1')
    assert turn.usage['totalTokenCount'] == 15


def test_gemini_schema_inlines_references_and_drops_limits():
    schema = gemini_schema()
    text = json.dumps(schema)
    assert '$ref' not in text and '$defs' not in text and '"pattern"' not in text
    original = compile_report_schema()
    assert schema['required'] == original['required'] and schema['properties'].keys() == original['properties'].keys()
    claim = schema['properties']['summary']['items']
    assert claim['additionalProperties'] is False
    # Live 2026-12-29: gemini-3.5-flash-lite answers 400 "too many states" when the size limits are
    # sent. The local validator still enforces them.
    assert not any(f'"{key}"' in text for key in ('maxItems', 'minItems', 'maxLength', 'minLength'))
    assert 'maxLength' in json.dumps(original)


CASE, HISTORY, PROCEDURE = ('ev_' + c * 32 for c in 'abc')


def found(evidence_id, kind):
    return dict(evidence_id=evidence_id, kind=kind, text='T', facts=[], returned_count=1, eligible_count=1,
                truncated=False)


def variants(items):
    """Claim variants of a section as {kind: allowed evidence ids}."""
    return {v['properties']['kind']['enum'][0]: v['properties']['evidence_refs']['items']['enum']
            for v in items.get('anyOf', [items])}


def test_schema_offers_only_evidence_returned_in_this_attempt():
    # Live 2026-12-29: the model mistyped an evidence id, cited a procedure for an observation and
    # invented facts for a procedure; each one makes the local validator reject the whole report.
    schema = gemini_schema([found(CASE, 'case_fact'), found(HISTORY, 'history'), found(PROCEDURE, 'procedure'),
                            found(PROCEDURE, 'procedure')])
    sections = schema['properties']
    assert variants(sections['observed_facts']['items']) == {'observation': [CASE, HISTORY]}
    assert variants(sections['alternative_explanations']['items']) == {'hypothesis': [CASE, HISTORY]}
    assert variants(sections['recommended_checks']['items']) == {'procedure': [PROCEDURE]}
    everything = {'observation': [CASE, HISTORY], 'hypothesis': [CASE, HISTORY], 'procedure': [PROCEDURE]}
    assert variants(sections['summary']['items']) == variants(sections['risk_indicators']['items']) == everything
    assert sections['citations']['items']['enum'] == [CASE, HISTORY, PROCEDURE]
    check = sections['recommended_checks']['items']['properties']
    # Ids are listed once per claim: repeating them made Gemini reject the schema from 10 passages on.
    assert check['quotes']['items']['properties']['evidence_ref'] == {'type': 'string'}
    assert check['exact_assertions']['items']['properties']['evidence_ref'] == {'type': 'string'}
    assert 'always []' in check['exact_assertions']['description'].lower()
    assert gemini_schema() == gemini_schema([])  # no evidence yet: the unbound shape


@pytest.mark.parametrize('count,shared', [(20, True), (21, False), (55, False)])
def test_schema_shrinks_after_many_searches(count, shared):
    # Live 2026-12-29, both free Flash-Lite models: 25 passages work and 55 fail ("too many states")
    # when summary and risk_indicators may also cite procedures; without that, 55 work.
    passages = [found(f'ev_{i:032x}', 'procedure') for i in range(count)]
    sections = gemini_schema([found(CASE, 'case_fact'), *passages])['properties']
    ids = [item['evidence_id'] for item in passages]
    assert variants(sections['recommended_checks']['items']) == {'procedure': ids}
    for section in ('summary', 'risk_indicators'):
        assert ('procedure' in variants(sections[section]['items'])) is shared
    assert sections['citations']['items']['enum'] == [CASE, *ids]


def test_schema_without_procedures_asks_for_no_recommended_checks():
    sections = gemini_schema([found(CASE, 'case_fact')])['properties']
    assert variants(sections['summary']['items']) == {'observation': [CASE], 'hypothesis': [CASE]}
    assert '[]' in sections['recommended_checks']['description']
    assert sections['citations']['items']['enum'] == [CASE]


def test_request_binds_the_schema_to_returned_evidence():
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx2.Response(200, json=reply([dict(functionCall=dict(id='fc-1', name='get_case_facts', args={}))]
                                               if len(seen) == 1 else [dict(text=draft_text())]))

    item = found(CASE, 'case_fact')
    result = dict(RESULT, evidence=[item], returned_count=1, eligible_count=1)
    later = messages() + [dict(type='tool_call', call_id='fc-1', name='get_case_facts', arguments={}),
                          dict(type='tool_result', call_id='fc-1', result=result)]
    run(handler, [messages(), later])
    schemas = [body['generationConfig']['responseJsonSchema'] for body in seen]
    assert schemas == [gemini_schema(), gemini_schema([item])]


def test_search_tool_asks_for_specific_english_queries():
    # Live 2026-12-29: with a Serbian prompt the model once searched the English corpus in Serbian
    # (no_match) and otherwise used queries such as "review" or "fixture".
    shared = {tool['name']: tool['description'] for tool in definitions()}
    sent = {tool['name']: tool['description'] for tool in function_declarations(definitions())}
    assert sent['search_procedures'].startswith(shared['search_procedures'])
    assert 'in English' in sent['search_procedures'] and 'red flag' in sent['search_procedures']
    assert {name for name in shared if sent[name] != shared[name]} == {'search_procedures'}


def test_forced_tool_call_is_sent_without_the_report_format():
    # Live 2026-12-29: 400 "Forced function calling (ANY mode) with a response mime type:
    # 'application/json' is unsupported".
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx2.Response(200, json=reply([dict(functionCall=dict(id='p', name='get_case_facts', args={}))]))

    run(handler, [messages()], dict(LIMITS, tool_choice={'type': 'function', 'name': 'get_case_facts'}))
    assert seen[0]['generationConfig'] == {'maxOutputTokens': 4096}


def test_tool_round_trip_keeps_model_content_and_thought_signature():
    seen = []
    first = [dict(functionCall=dict(id='fc-1', name='get_case_facts', args={}), thoughtSignature='SIG-1'),
             dict(functionCall=dict(id='fc-2', name='get_account_history', args={'account_side': 'sender'}))]

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx2.Response(200, json=reply(first if len(seen) == 1 else [dict(text=draft_text())]))

    conversation = messages()
    later = conversation + [dict(type='tool_call', call_id='fc-1', name='get_case_facts', arguments={}),
                            dict(type='tool_call', call_id='fc-2', name='get_account_history',
                                 arguments={'account_side': 'sender'}),
                            dict(type='tool_result', call_id='fc-1', result=RESULT),
                            dict(type='tool_result', call_id='fc-2', result=RESULT)]
    tools, draft = run(handler, [conversation, later])
    assert tools.kind == 'tools'
    assert tools.calls == ({'call_id': 'fc-1', 'name': 'get_case_facts', 'arguments': {}},
                           {'call_id': 'fc-2', 'name': 'get_account_history', 'arguments': {'account_side': 'sender'}})
    contents = seen[1]['contents']
    assert contents[1] == {'role': 'model', 'parts': first}  # verbatim, signature included
    assert contents[2] == {'role': 'user', 'parts': [
        {'functionResponse': {'id': 'fc-1', 'name': 'get_case_facts', 'response': RESULT}},
        {'functionResponse': {'id': 'fc-2', 'name': 'get_account_history', 'response': RESULT}}]}
    assert len(contents) == 3 and draft.kind == 'draft'


def test_function_call_without_id_gets_a_local_id_that_is_not_sent_back():
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        parts = [dict(functionCall=dict(name='get_case_facts', args={}))] if len(seen) == 1 else [dict(text=draft_text())]
        return httpx2.Response(200, json=reply(parts))

    conversation = messages()

    async def main():
        provider = GoogleProvider(KEY, MODEL, transport=httpx2.MockTransport(handler))
        try:
            first = await provider.next_turn(conversation, definitions(), {}, LIMITS)
            call = first.calls[0]
            assert call['call_id'].startswith('gemini_call_')
            follow = conversation + [dict(type='tool_call', **call),
                                     dict(type='tool_result', call_id=call['call_id'], result=RESULT)]
            await provider.next_turn(follow, definitions(), {}, LIMITS)
        finally:
            await provider.aclose()
    asyncio.run(main())
    assert seen[1]['contents'][2] == {'role': 'user', 'parts': [
        {'functionResponse': {'name': 'get_case_facts', 'response': RESULT}}]}


@pytest.mark.parametrize('choice,expected', [
    ('none', {'mode': 'NONE'}),
    ({'type': 'function', 'name': 'get_case_facts'}, {'mode': 'ANY', 'allowedFunctionNames': ['get_case_facts']}),
])
def test_tool_choice_mapping(choice, expected):
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx2.Response(200, json=reply([dict(text=draft_text())]))

    run(handler, [messages()], dict(LIMITS, tool_choice=choice))
    assert seen[0]['toolConfig'] == {'functionCallingConfig': expected}


def test_repair_instruction_is_a_user_turn():
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx2.Response(200, json=reply([dict(text=draft_text())]))

    conversation = messages() + [dict(type='repair', code='output_invalid')]
    run(handler, [conversation])
    assert seen[0]['contents'][1]['role'] == 'user'
    assert seen[0]['contents'][1]['parts'][0]['text'].startswith('Repair the draft: output_invalid.')


@pytest.mark.parametrize('payload,kind', [
    (reply([dict(text='{"partial')], finish='MAX_TOKENS'), 'incomplete'),
    (reply([], finish='SAFETY'), 'refusal'),
    (dict(promptFeedback=dict(blockReason='PROHIBITED_CONTENT'), modelVersion='m', responseId='r'), 'refusal'),
])
def test_finish_reasons(payload, kind):
    [turn] = run(lambda request: httpx2.Response(200, json=payload), [messages()])
    assert turn.kind == kind


def test_malformed_function_call_and_unparseable_text():
    with pytest.raises(ProviderError, match='output_invalid'):
        run(lambda request: httpx2.Response(200, json=reply([], finish='MALFORMED_FUNCTION_CALL')), [messages()])
    [turn] = run(lambda request: httpx2.Response(200, json=reply([dict(text='not json')])), [messages()])
    assert turn.kind == 'draft' and turn.draft == {}  # the local validator rejects; one repair may follow


def error(status, code, message='PRIVATE-CANARY', details=()):
    return httpx2.Response(status, json={'error': {'code': status, 'status': code, 'message': message,
                                                   'details': list(details)}})


RETRY = {'@type': 'type.googleapis.com/google.rpc.RetryInfo', 'retryDelay': '1.5s'}
DAILY = {'@type': 'type.googleapis.com/google.rpc.QuotaFailure',
         'violations': [{'quotaId': 'GenerateRequestsPerDayPerProjectPerModel-FreeTier'}]}


@pytest.mark.parametrize('response,code,retryable,retry_after,reason', [
    (error(429, 'RESOURCE_EXHAUSTED', details=[RETRY]), 'provider_failure', True, 1.5, 'rate_limit'),
    (error(429, 'RESOURCE_EXHAUSTED', details=[DAILY, RETRY]), 'provider_failure', False, 1.5, 'quota_exhausted'),
    (error(403, 'PERMISSION_DENIED'), 'provider_access', False, 0, 'http_error'),
    (error(400, 'FAILED_PRECONDITION'), 'provider_access', False, 0, 'http_error'),
    (error(404, 'NOT_FOUND'), 'unsupported_capability', False, 0, 'http_error'),
    (error(400, 'INVALID_ARGUMENT'), 'unsupported_capability', False, 0, 'http_error'),
    (error(503, 'UNAVAILABLE'), 'provider_failure', True, 2, 'http_error'),  # overloaded: wait before a retry
    (error(503, 'UNAVAILABLE', details=[RETRY]), 'provider_failure', True, 1.5, 'http_error'),
    (error(500, 'INTERNAL'), 'provider_failure', True, 0, 'http_error'),
])
def test_http_errors(response, code, retryable, retry_after, reason):
    with pytest.raises(ProviderError) as caught:
        run(lambda request: response, [messages()])
    assert (caught.value.code, caught.value.retryable, caught.value.retry_after) == (code, retryable, retry_after)
    assert caught.value.diagnostic['reason'] == reason
    assert caught.value.diagnostic['http_status'] == response.status_code
    assert 'PRIVATE-CANARY' not in str(caught.value) and 'PRIVATE-CANARY' not in json.dumps(caught.value.diagnostic)


def test_oversized_input_never_reaches_transport():
    def handler(request):
        pytest.fail('oversized request must not be sent')
    with pytest.raises(ProviderError, match='budget_exhausted'):
        run(handler, [messages()], dict(LIMITS, max_input_bytes=1000))


def test_oversized_response_is_incomplete():
    big = reply([dict(text='x' * 5000)])
    with pytest.raises(ProviderError, match='provider_incomplete'):
        run(lambda request: httpx2.Response(200, json=big), [messages()], dict(LIMITS, max_response_bytes=1000))


@pytest.mark.parametrize('key,model', [('', MODEL), (KEY, ''), (KEY, 'models/../secret'), (KEY, 'x' * 201)])
def test_rejects_missing_key_or_invalid_model(key, model):
    with pytest.raises(ProviderError):
        GoogleProvider(key, model)


# ------------------------------------------------------------- settings and workflow

@pytest.fixture
def clean_env(monkeypatch):
    for name in ('INVESTIGATION_PROVIDER', 'GEMINI_API_KEY', 'GEMINI_MODEL', 'OPENAI_API_KEY', 'OPENAI_MODEL',
                 'INVESTIGATION_MAX_OUTPUT_TOKENS', 'INVESTIGATION_REQUEST_TIMEOUT_SECONDS'):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_settings_read_gemini_variables_and_hide_the_key(clean_env):
    from fraudlens.investigation.settings import load_settings
    clean_env.setenv('INVESTIGATION_PROVIDER', 'google')
    clean_env.setenv('GEMINI_API_KEY', KEY)
    clean_env.setenv('GEMINI_MODEL', MODEL)
    clean_env.setenv('INVESTIGATION_MAX_OUTPUT_TOKENS', '8192')
    clean_env.setenv('INVESTIGATION_REQUEST_TIMEOUT_SECONDS', '60')
    settings = load_settings()
    assert settings.provider == 'google' and settings.google_model.get_secret_value() == MODEL
    assert settings.google_api_key.get_secret_value() == KEY and KEY not in repr(settings)
    assert (settings.max_output_tokens, settings.request_timeout_seconds) == (8192, 60)


@pytest.mark.parametrize('values', [
    dict(provider='google', google_api_key=KEY),                                     # no model
    dict(provider='google', google_api_key=KEY, google_model=MODEL, report_parallel_tools=True),
    dict(provider='google', google_api_key=KEY, google_model=MODEL, semantic_retrieval=True),
    dict(provider='openai', model='m', max_output_tokens=8192),                       # unchanged OpenAI rule
])
def test_invalid_google_settings(values):
    from fraudlens.investigation.settings import InvestigationSettings
    with pytest.raises(ValueError):
        InvestigationSettings(**values)


def test_workflow_builds_the_google_provider_from_the_binding():
    from fraudlens.investigation.settings import InvestigationSettings
    from fraudlens.investigation.workflow import InvestigationService
    service = object.__new__(InvestigationService)
    service.settings = InvestigationSettings(provider='google', google_api_key=KEY, google_model=MODEL)
    provider = service._provider(dict(provider_mode='google', requested_model=MODEL, prompt='P',
                                      limits=dict(request_timeout_seconds=60, max_output_tokens=8192)))
    assert isinstance(provider, GoogleProvider) and provider.model == MODEL and provider.prompt == 'P'
    assert (provider.request_timeout_cap, provider.output_token_cap) == (60, 8192)
    asyncio.run(provider.aclose())


@pytest.mark.parametrize('values,expected', [
    (dict(provider='google', google_api_key=KEY, google_model=MODEL, request_timeout_seconds=60), 60),
    (dict(provider='google', google_api_key=KEY, google_model=MODEL), 30),
    (dict(provider='openai', api_key=KEY, model='m'), 30),
])
def test_workflow_gives_google_its_configured_request_timeout(tmp_path, knowledge_factory, values, expected):
    from uuid import uuid4

    from fraudlens.investigation.knowledge import KnowledgeStore
    from fraudlens.investigation.models import ROOT
    from fraudlens.investigation.settings import InvestigationSettings
    from fraudlens.investigation.workflow import InvestigationService
    knowledge = KnowledgeStore(tmp_path / 'runtime.sqlite')
    knowledge.publish(knowledge_factory('missing evidence money'))
    knowledge.save_configuration(json.loads((ROOT / 'data/knowledge/fraudlens-aml-knowledge-v1/retrieval.json')
                                            .read_text()))
    service = InvestigationService(knowledge.repository, knowledge, InvestigationSettings(**values))
    limits = []

    class Capture:
        async def next_turn(self, conversation, tools, report_schema, remaining_limits):
            limits.append(remaining_limits['request_timeout'])
            raise ProviderError('provider_access')

    service.provider_factory = lambda binding: Capture()
    context = CaseContextReader().resolve('CASE-001', 'fixture', None)
    service.create(dict(case_id=context['case_id'], source_mode='fixture', snapshot_ref=context['snapshot_ref']),
                   'local-analyst', str(uuid4()))
    asyncio.run(service.work_once())
    assert limits == [expected]


def test_gemini_must_read_the_case_before_it_can_write_a_report(tmp_path, knowledge_factory):
    # Live 2026-12-29: the model skipped every tool and wrote a report without evidence. It was
    # rejected, and the repair turn may not call tools, so the attempt could not recover.
    from uuid import uuid4

    from fraudlens.investigation.knowledge import KnowledgeStore
    from fraudlens.investigation.models import ROOT
    from fraudlens.investigation.provider import Turn, scripted_draft
    from fraudlens.investigation.settings import InvestigationSettings
    from fraudlens.investigation.workflow import InvestigationService
    knowledge = KnowledgeStore(tmp_path / 'runtime.sqlite')
    knowledge.publish(knowledge_factory('missing evidence money'))
    knowledge.save_configuration(json.loads((ROOT / 'data/knowledge/fraudlens-aml-knowledge-v1/retrieval.json')
                                            .read_text()))
    choices = {}
    for mode, values in (('google', dict(google_api_key=KEY, google_model=MODEL)), ('openai', dict(api_key=KEY, model='m'))):
        service = InvestigationService(knowledge.repository, knowledge, InvestigationSettings(provider=mode, **values))
        seen = choices[mode] = []

        class Capture:
            async def next_turn(self, conversation, tools, report_schema, remaining_limits, seen=seen):
                seen.append(remaining_limits.get('tool_choice'))
                if len(conversation) == 1:
                    return Turn('tools', calls=(dict(call_id='c', name='get_case_facts', arguments={}),))
                return Turn('draft', draft=scripted_draft(conversation, 'needs_information'))

        service.provider_factory = lambda binding, provider=Capture: provider()
        context = CaseContextReader().resolve('CASE-001', 'fixture', None)
        service.create(dict(case_id=context['case_id'], source_mode='fixture', snapshot_ref=context['snapshot_ref']),
                       'local-analyst', str(uuid4()))
        assert asyncio.run(service.work_once())['state'] == 'needs_information'
    assert choices == {'google': [{'type': 'function', 'name': 'get_case_facts'}, None], 'openai': [None, None]}


@pytest.mark.parametrize('failures,requests,state', [
    (1, 3, 'needs_information'),  # one retry after 2 s, then tool call and report
    (2, 2, 'failed'),             # the contract allows one transient retry per attempt
])
def test_overloaded_model_is_retried_once_after_a_wait(
        tmp_path, knowledge_factory, monkeypatch, failures, requests, state):
    from uuid import uuid4

    from fraudlens.investigation import workflow
    from fraudlens.investigation.knowledge import KnowledgeStore
    from fraudlens.investigation.models import ROOT
    from fraudlens.investigation.provider import scripted_draft
    from fraudlens.investigation.settings import InvestigationSettings
    knowledge = KnowledgeStore(tmp_path / 'runtime.sqlite')
    knowledge.publish(knowledge_factory('missing evidence money'))
    knowledge.save_configuration(json.loads((ROOT / 'data/knowledge/fraudlens-aml-knowledge-v1/retrieval.json')
                                            .read_text()))
    service = workflow.InvestigationService(knowledge.repository, knowledge, InvestigationSettings(
        provider='google', google_api_key=KEY, google_model=MODEL))
    waits, sent = [], []

    async def no_wait(seconds):
        waits.append(seconds)

    monkeypatch.setattr(workflow.asyncio, 'sleep', no_wait)

    def handler(request):
        sent.append(json.loads(request.content))
        if len(sent) <= failures:
            return error(503, 'UNAVAILABLE')
        if len(sent) == failures + 1:
            return httpx2.Response(200, json=reply([dict(functionCall=dict(id='c', name='get_case_facts', args={}))]))
        return httpx2.Response(200, json=reply([dict(text=json.dumps(scripted_draft([], 'needs_information')))]))

    service.provider_factory = lambda binding: GoogleProvider(KEY, MODEL, transport=httpx2.MockTransport(handler))
    context = CaseContextReader().resolve('CASE-001', 'fixture', None)
    service.create(dict(case_id=context['case_id'], source_mode='fixture', snapshot_ref=context['snapshot_ref']),
                   'local-analyst', str(uuid4()))
    done = asyncio.run(service.work_once())
    assert (done['state'], len(sent), done['budget']['provider_requests']) == (state, requests, requests)
    assert waits == [2]


def test_investigation_reaches_review_with_gemini_shaped_responses(tmp_path, knowledge_factory):
    from uuid import uuid4

    from fraudlens.investigation.knowledge import KnowledgeStore
    from fraudlens.investigation.models import ROOT
    from fraudlens.investigation.provider import scripted_draft
    from fraudlens.investigation.settings import InvestigationSettings
    from fraudlens.investigation.workflow import InvestigationService
    knowledge = KnowledgeStore(tmp_path / 'runtime.sqlite')
    knowledge.publish(knowledge_factory('missing evidence money'))
    knowledge.save_configuration(json.loads((ROOT / 'data/knowledge/fraudlens-aml-knowledge-v1/retrieval.json')
                                            .read_text()))
    calls = [('get_case_facts', {}), ('get_account_history', {'account_side': 'sender'}),
             ('search_procedures', {'query': 'missing evidence'})]
    seen = []

    def handler(request):
        body = json.loads(request.content)
        seen.append(body)
        if len(seen) <= len(calls):
            name, args = calls[len(seen) - 1]
            return httpx2.Response(200, json=reply([dict(functionCall=dict(id=f'fc-{len(seen)}', name=name, args=args),
                                                          thoughtSignature=f'SIG-{len(seen)}')]))
        conversation = [dict(type='tool_result', result=part['functionResponse']['response'])
                        for content in body['contents'] for part in content['parts'] if 'functionResponse' in part]
        return httpx2.Response(200, json=reply([dict(text=json.dumps(scripted_draft(conversation, 'grounded')))]))

    settings = InvestigationSettings(provider='google', google_api_key=KEY, google_model=MODEL)
    service = InvestigationService(knowledge.repository, knowledge, settings)
    bindings = []

    def factory(binding):
        bindings.append(binding)
        return GoogleProvider(KEY, binding['requested_model'], prompt=binding['prompt'],
                              transport=httpx2.MockTransport(handler))
    service.provider_factory = factory
    context = CaseContextReader().resolve('CASE-001', 'fixture', None)
    created = service.create(dict(case_id=context['case_id'], source_mode='fixture',
                                  snapshot_ref=context['snapshot_ref']), 'local-analyst', str(uuid4()))
    done = asyncio.run(service.work_once())
    assert done['state'] == 'ready_for_review', done.get('failure')
    assert done['provider_mode'] == 'google' and done['requested_model'] == MODEL
    assert done['returned_model'] == 'gemini-test-flash-001' and done['budget']['provider_requests'] == 4
    assert bindings[0]['provider_mode'] == 'google' and created['attempt_id'] == done['attempt_id']
    # every later request carries the earlier model turns verbatim, signatures included
    assert [p.get('thoughtSignature') for c in seen[-1]['contents'] if c['role'] == 'model'
            for p in c['parts']] == ['SIG-1', 'SIG-2', 'SIG-3']


def test_synthetic_probe_with_google(clean_env):
    from fraudlens.investigation.provider import probe_provider, scripted_draft
    from fraudlens.investigation.settings import InvestigationSettings
    seen = []

    def handler(request):
        body = json.loads(request.content)
        seen.append(body)
        if len(seen) == 1:
            assert body['toolConfig'] == {'functionCallingConfig': {'mode': 'ANY',
                                                                    'allowedFunctionNames': ['get_case_facts']}}
            assert 'responseMimeType' not in body['generationConfig']
            return httpx2.Response(200, json=reply([dict(functionCall=dict(id='p1', name='get_case_facts', args={}))]))
        assert body['toolConfig'] == {'functionCallingConfig': {'mode': 'NONE'}}
        assert body['generationConfig']['responseMimeType'] == 'application/json'
        return httpx2.Response(200, json=reply([dict(text=json.dumps(scripted_draft([], 'needs_information')))]))

    settings = InvestigationSettings(provider='google', google_api_key=KEY, google_model=MODEL)
    result = asyncio.run(probe_provider(settings, transport=httpx2.MockTransport(handler)))
    assert result['status'] == 'capability_probe_passed' and result['requested_model'] == MODEL
    assert len(seen) == 2


def test_cli_probe_needs_a_real_provider(clean_env, capsys):
    from fraudlens.investigation.cli import main
    clean_env.setenv('INVESTIGATION_PROVIDER', 'test')
    assert main(['probe-provider', '--synthetic-only']) == 2
    assert 'unavailable' in capsys.readouterr().out
