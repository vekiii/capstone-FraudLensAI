"""Google Gemini report provider over the generateContent REST API (v1beta).

Field names follow the API discovery document (revision 20261203). The provider keeps
the same boundary as the OpenAI one: the projected conversation, the shared byte
budget, a bounded response, no hidden retries and no SDK. The free tier of the Gemini
API is meant for synthetic data only: Google states that free-tier content is used to
improve its products.

- Tools become ``functionDeclarations`` with ``parametersJsonSchema``.
- The report schema is sent as ``responseJsonSchema`` (references inlined, regex patterns and
  size limits dropped, evidence ids bound to this attempt); the unchanged local validator
  still checks the full schema. A forced tool call is sent without it.
- The model's content is kept verbatim in the history, including ``thoughtSignature``,
  which thinking models require on the next request.
- 429 errors carry ``RetryInfo``; a per-day quota is not retryable.
"""
import asyncio
import copy
import json
import re

from fraudlens.investigation.models import canonical
from fraudlens.investigation.provider import (
    ProviderError,
    Turn,
    _bounded_transport,
    compile_report_schema,
    project_conversation,
)
from fraudlens.investigation.repair import REPAIR_HINTS
from fraudlens.investigation.settings import MAX_PROVIDER_INPUT_BYTES

ENDPOINT = 'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
MODEL_ID = re.compile(r'[a-z0-9][a-z0-9.\-]{0,199}')
REFUSALS = frozenset({'SAFETY', 'RECITATION', 'LANGUAGE', 'BLOCKLIST', 'PROHIBITED_CONTENT', 'SPII'})
INVALID_OUTPUT = frozenset({'MALFORMED_FUNCTION_CALL', 'UNEXPECTED_TOOL_CALL', 'TOO_MANY_TOOL_CALLS',
                            'MALFORMED_RESPONSE'})


# Gemini compiles the schema into a decoding grammar and rejects it ("too many states")
# when these are present. The local validator still enforces every one of them.
UNSENT_KEYWORDS = frozenset({'pattern', 'format', 'minimum', 'maximum', 'minLength', 'maxLength',
                             'minItems', 'maxItems'})


def gemini_schema(evidence=()):
    """The provider report schema without $ref/$defs, regex patterns and size limits.

    ``evidence`` is the evidence returned so far in this attempt. With it, claims can only
    use existing evidence ids, of the kind the local validator accepts for that claim.
    """
    schema = compile_report_schema()
    definitions = schema.pop('$defs')

    def inline(node):
        if isinstance(node, list):
            return [inline(item) for item in node]
        if not isinstance(node, dict):
            return node
        if '$ref' in node:
            return inline(copy.deepcopy(definitions[node['$ref'].rsplit('/', 1)[-1]]))
        return {key: inline(value) for key, value in node.items() if key not in UNSENT_KEYWORDS}
    schema = inline(schema)
    if evidence:
        _bind_evidence(schema['properties'], evidence)
    return schema


def _bind_evidence(sections, evidence):
    kinds = {item['evidence_id']: item['kind'] for item in evidence}
    procedures = [ref for ref, kind in kinds.items() if kind == 'procedure']
    observed = [ref for ref, kind in kinds.items() if kind != 'procedure']
    base = sections['summary']['items']

    def claim(kind, refs):
        variant = copy.deepcopy(base)
        fields = variant['properties']
        fields['kind'] = dict(type='string', enum=[kind])
        assertions, quotes = fields['exact_assertions'], fields['quotes']
        fields['evidence_refs']['items'] = dict(type='string', enum=refs)
        assertions['description'] = (
            'Always []: procedure evidence has no facts.' if kind == 'procedure' else
            'Path/value pairs copied unchanged from the facts of an item in evidence_refs; otherwise [].')
        quotes['description'] = 'Usually []. A quote is an exact, unbroken substring of the cited text.'
        return variant

    allowed = {kind: claim(kind, refs) for kind, refs in (
        ('observation', observed), ('hypothesis', observed), ('procedure', procedures)) if refs}
    shared = [variant for kind, variant in allowed.items()
              if kind != 'procedure' or len(procedures) <= MAX_SHARED_PROCEDURES or not observed]
    for section in ('summary', 'risk_indicators'):
        sections[section]['items'] = dict(anyOf=shared)
    for section, kind in (('observed_facts', 'observation'), ('alternative_explanations', 'hypothesis'),
                          ('recommended_checks', 'procedure')):
        if kind in allowed:
            sections[section]['items'] = allowed[kind]
        else:
            sections[section]['description'] = f'Must be []: no evidence for a {kind} was returned.'
    sections['citations']['items'] = dict(type='string', enum=list(kinds))
    sections['citations']['description'] = 'Every evidence id used in the claims above, once each, and no others.'


# Listed evidence ids are what makes the grammar grow. Measured on both free Flash-Lite models:
# with procedures allowed in every section 25 passages work and 55 (the most that one attempt
# can collect) do not; with procedures only in recommended_checks 55 work too.
MAX_SHARED_PROCEDURES = 20

# The report prompt is Serbian and the corpus is English; small models otherwise search in
# Serbian or with words that match any document.
SEARCH_HINT = (
    ' Searches English AML guidance, regulations and red-flag lists. Always write the query in English, even though '
    'the report is in another language. Ask one specific question about a transaction pattern, red flag, missing '
    'customer information or reporting duty that the case facts or account history raise.')


def function_declarations(tools):
    return [dict(name=tool['name'],
                 description=tool['description'] + (SEARCH_HINT if tool['name'] == 'search_procedures' else ''),
                 parametersJsonSchema=tool['parameters'])
            for tool in tools]


def open_tools(tools, messages):
    """The tools that can still return something new: a repeated read only spends the budget."""
    calls = [item for item in messages if item['type'] == 'tool_call']
    done = {call['name'] for call in calls if call['name'] == 'get_case_facts'}
    if {call['arguments'].get('account_side') for call in calls} >= {'sender', 'receiver'}:
        done.add('get_account_history')
    return [tool for tool in tools if tool['name'] not in done]


def _retry_delay(value):
    match = re.fullmatch(r'(\d+(?:\.\d+)?)s', value) if isinstance(value, str) else None
    return float(match.group(1)) if match else 0


def _http_error(status, body):
    """Map a Gemini error response to a ProviderError without copying its message."""
    try:
        error = json.loads(body)['error']
        name = error.get('status') if isinstance(error.get('status'), str) else None
        details = [d for d in error.get('details') or [] if isinstance(d, dict)]
    except (ValueError, KeyError, TypeError, AttributeError):
        name, details = None, []
    delay = next((_retry_delay(d.get('retryDelay')) for d in details
                  if str(d.get('@type', '')).endswith('google.rpc.RetryInfo')), 0)
    daily = any('PerDay' in str(violation.get('quotaId', ''))
                for d in details if str(d.get('@type', '')).endswith('google.rpc.QuotaFailure')
                for violation in d.get('violations') or [] if isinstance(violation, dict))
    if status == 503 and not delay:
        delay = 2  # overloaded; an immediate retry usually fails again
    provider_code = name.lower() if name else None
    if status == 429:
        return ProviderError('provider_failure', retryable=not daily, retry_after=delay, diagnostic=dict(
            reason='quota_exhausted' if daily else 'rate_limit', http_status=status, provider_code=provider_code))
    diagnostic = dict(reason='http_error', http_status=status, provider_code=provider_code)
    if status in (401, 403) or name == 'FAILED_PRECONDITION':
        return ProviderError('provider_access', diagnostic=diagnostic)
    if status in (400, 404, 422):
        return ProviderError('unsupported_capability', diagnostic=diagnostic)
    return ProviderError('provider_failure', retryable=status >= 500, retry_after=delay, diagnostic=diagnostic)


class GoogleProvider:
    def __init__(self, api_key, model, prompt='', transport=None, *, request_timeout_cap=30, output_token_cap=4096):
        import httpx2
        if type(request_timeout_cap) is not int or request_timeout_cap not in (30, 45, 60):
            raise ProviderError('unsupported_capability')
        if type(output_token_cap) is not int or output_token_cap not in (4096, 8192):
            raise ProviderError('unsupported_capability')
        if not isinstance(model, str) or not MODEL_ID.fullmatch(model):
            raise ProviderError('unsupported_capability')
        if not api_key:
            raise ProviderError('provider_access')
        self.model, self.prompt, self._key = model, prompt, api_key
        self.request_timeout_cap, self.output_token_cap = request_timeout_cap, output_token_cap
        self.transport = _bounded_transport(transport or httpx2.AsyncHTTPTransport())
        self.client = httpx2.AsyncClient(transport=self.transport, trust_env=False, follow_redirects=False,
                                         timeout=30)
        self.history, self.seen, self.local_ids, self.counter = [], 0, set(), 0

    def _contents(self, messages):
        names = {item['call_id']: item['name'] for item in messages if item['type'] == 'tool_call'}
        pending = copy.deepcopy(self.history)
        for item in messages[self.seen:]:
            if item['type'] == 'context':
                pending.append(dict(role='user', parts=[dict(text=canonical(item['data']).decode())]))
            elif item['type'] == 'tool_result':
                if item['call_id'] not in names:
                    raise ProviderError('provider_input_invalid')
                response = dict(name=names[item['call_id']], response=item['result'])
                if item['call_id'] not in self.local_ids:
                    response = dict(id=item['call_id'], **response)
                part = dict(functionResponse=response)
                last = pending[-1] if pending else None
                if last and last['role'] == 'user' and all('functionResponse' in p for p in last['parts']):
                    last['parts'].append(part)  # parallel calls answer in one turn
                else:
                    pending.append(dict(role='user', parts=[part]))
            elif item['type'] == 'repair':
                instruction = 'Repair the draft: output_invalid. Use only supplied evidence.'
                if 'reason' in item:
                    instruction += ' ' + REPAIR_HINTS[item['reason']]
                pending.append(dict(role='user', parts=[dict(text=instruction)]))
            # tool_call items are already in the history as the model's own content
        return pending

    async def next_turn(self, conversation, tools, report_schema, remaining_limits):
        import httpx2

        from fraudlens.investigation.tools import definitions
        messages = project_conversation(conversation)
        if tools != definitions() or len(messages) < self.seen:
            raise ProviderError('provider_input_invalid')
        pending = self._contents(messages)
        choice = remaining_limits.get('tool_choice', 'auto')
        if choice == 'none':
            calling = dict(mode='NONE')
        elif isinstance(choice, dict) and choice.get('type') == 'function':
            calling = dict(mode='ANY', allowedFunctionNames=[choice['name']])
        else:
            calling = dict(mode='AUTO')
        generation = dict(maxOutputTokens=remaining_limits['max_output_tokens'])
        if calling['mode'] != 'ANY':  # Gemini rejects a forced call combined with a JSON response
            evidence = [item for message in messages if message['type'] == 'tool_result'
                        for item in message['result']['evidence']]
            generation.update(responseMimeType='application/json', responseJsonSchema=gemini_schema(evidence))
        payload = dict(contents=pending, tools=[dict(functionDeclarations=function_declarations(open_tools(tools, messages)))],
                       toolConfig=dict(functionCallingConfig=calling), generationConfig=generation, store=False)
        if self.prompt:
            payload['systemInstruction'] = dict(parts=[dict(text=self.prompt)])
        body = canonical(payload)
        limit = min(MAX_PROVIDER_INPUT_BYTES, remaining_limits['max_input_bytes'])
        timeout = min(self.request_timeout_cap, remaining_limits['request_timeout'])
        if timeout <= 0 or not 1 <= remaining_limits['max_output_tokens'] <= self.output_token_cap or len(body) > limit:
            raise ProviderError('budget_exhausted')
        self.transport.limit = min(2097152, remaining_limits['max_response_bytes'])
        self.transport.exceeded = False
        self.transport.input_limit = limit
        self.transport.input_exceeded = False
        headers = {'x-goog-api-key': self._key, 'Content-Type': 'application/json', 'Accept-Encoding': 'identity'}
        try:
            async with asyncio.timeout(timeout):
                async with self.client.stream('POST', ENDPOINT.format(model=self.model), content=body,
                                              headers=headers, timeout=timeout) as raw:
                    data = bytearray()
                    async for chunk in raw.aiter_bytes():
                        data.extend(chunk)
                        if len(data) > self.transport.limit:
                            raise ProviderError('provider_incomplete')
                    status = raw.status_code
        except ProviderError:
            raise
        except (TimeoutError, httpx2.TimeoutException):
            raise ProviderError('provider_failure', retryable=True, outcome_unknown=True,
                                diagnostic=dict(reason='request_timeout')) from None
        except httpx2.HTTPError:
            if self.transport.input_exceeded:
                raise ProviderError('budget_exhausted') from None
            if self.transport.exceeded:
                raise ProviderError('provider_incomplete') from None
            raise ProviderError('provider_failure', retryable=True, outcome_unknown=True,
                                diagnostic=dict(reason='connection_error')) from None
        if status != 200:
            raise _http_error(status, bytes(data))
        try:
            response = json.loads(data)
        except ValueError:
            raise ProviderError('provider_incomplete') from None
        return self._turn(response, pending, len(messages))

    def _turn(self, response, pending, seen):
        if not isinstance(response, dict):
            raise ProviderError('provider_incomplete')
        returned_model, usage = response.get('modelVersion'), response.get('usageMetadata')
        if returned_model is not None and (not isinstance(returned_model, str) or not 1 <= len(returned_model) <= 200):
            raise ProviderError('provider_incomplete')
        if usage is not None and not isinstance(usage, dict):
            raise ProviderError('provider_incomplete')
        request_id = response.get('responseId') if isinstance(response.get('responseId'), str) else None
        candidates = response.get('candidates')
        feedback = response.get('promptFeedback')
        if not candidates:
            if isinstance(feedback, dict) and feedback.get('blockReason'):
                self.history, self.seen = pending, seen
                return Turn('refusal', returned_model=returned_model, request_id=request_id, usage=usage)
            raise ProviderError('provider_incomplete')
        candidate = candidates[0]
        if not isinstance(candidate, dict):
            raise ProviderError('provider_incomplete')
        content = candidate.get('content') or {}
        parts = content.get('parts') or [] if isinstance(content, dict) else None
        if not isinstance(parts, list) or any(not isinstance(part, dict) for part in parts):
            raise ProviderError('provider_incomplete')
        finish = candidate.get('finishReason')
        self.history = pending + ([dict(role='model', parts=copy.deepcopy(parts))] if parts else [])
        self.seen = seen
        meta = dict(private_items=tuple(copy.deepcopy(parts)), returned_model=returned_model,
                    request_id=request_id, usage=usage)
        if finish == 'MAX_TOKENS':
            return Turn('incomplete', **meta)
        if finish in REFUSALS:
            return Turn('refusal', **meta)
        if finish in INVALID_OUTPUT:
            raise ProviderError('output_invalid')
        if finish not in (None, 'STOP', 'FINISH_REASON_UNSPECIFIED'):
            raise ProviderError('provider_failure')
        calls, texts = [], []
        for part in parts:
            if 'functionCall' in part:
                call = part['functionCall']
                if not isinstance(call, dict) or not isinstance(call.get('name'), str):
                    raise ProviderError('output_invalid')
                arguments = call.get('args', {})
                if not isinstance(arguments, dict):
                    raise ProviderError('output_invalid')
                call_id = call.get('id')
                if not isinstance(call_id, str) or not 1 <= len(call_id) <= 200:
                    self.counter += 1
                    call_id = f'gemini_call_{self.counter}'
                    self.local_ids.add(call_id)
                calls.append(dict(call_id=call_id, name=call['name'], arguments=arguments))
            elif isinstance(part.get('text'), str) and not part.get('thought'):
                texts.append(part['text'])
        if calls:
            return Turn('tools', calls=tuple(calls), **meta)
        try:
            draft = json.loads(''.join(texts))
        except (ValueError, TypeError):
            draft = {}  # The local validator rejects; one application-owned repair may follow.
        return Turn('draft', draft=draft, **meta)

    async def aclose(self):
        await self.client.aclose()
