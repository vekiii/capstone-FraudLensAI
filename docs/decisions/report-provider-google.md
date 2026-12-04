# Google Gemini as the report provider

Date: 2026-12-04. Requested by: Vedran (free Google models instead of OpenAI).
Scope: the investigation report provider. Semantic v6–v8 search stays OpenAI-only.

## Decision

`INVESTIGATION_PROVIDER=google` writes reports with a Gemini model through the
Gemini API `generateContent` REST endpoint (`v1beta`), using a free API key from
Google AI Studio. `provider_google.py` implements the same boundary as the OpenAI
provider:

- the projected conversation;
- the 100,000 B input cap;
- a bounded response;
- no hidden retries;
- the local report validator with one repair.

No new dependency: the provider uses `httpx2` from the `investigation` group.

## Configuration

In `.env`, which Git ignores:

```text
INVESTIGATION_PROVIDER=google
GEMINI_API_KEY=<key from https://aistudio.google.com>
GEMINI_MODEL=gemini-3.8-flash
INVESTIGATION_MAX_OUTPUT_TOKENS=8192
```

The model has no default; it must be named, as with OpenAI. On 2026-12-04 Google's
pricing page listed `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite` and
`gemini-4-hydrogen` with free input and output, and the models page marks the 3.x
models as stable. `gemini-3.8-flash` is the suggested starting point: a stable Flash
model, with the faster Flash-Lite as the alternative. Google provider settings allow 8,192
output tokens and a 60 s request timeout, because thinking models spend output tokens
on reasoning.

## Data on the free tier

Google states that free-tier content is used to improve its products. The paid tier
does not use it. FraudLens sends only synthetic data: the IBM AML-Data benchmark,
fixture cases and public guidance, so the free tier is acceptable here. Before any
real customer data is processed, the provider must move to the paid tier, or to
another service with a data-processing agreement.

## API details (from the v1beta discovery document, revision 20261203)

- Tools are sent as `functionDeclarations` with `parametersJsonSchema`. Tool choice
  maps to `functionCallingConfig.mode`: AUTO, NONE, or ANY with
  `allowedFunctionNames`.
- The report schema is sent as `responseJsonSchema` with `responseMimeType:
  application/json`. References are inlined and regex `pattern`s are dropped; the
  local validator still checks the full original schema.
- Model turns are kept verbatim in the history, including `thoughtSignature`.
  Without them, thinking models return `MISSING_THOUGHT_SIGNATURE`.
- `finishReason` mapping:
  - `MAX_TOKENS` is an incomplete report;
  - safety-type reasons are a refusal;
  - malformed function calls are invalid output.
- HTTP status mapping:
  - 429 with a per-day `QuotaFailure` means the quota is exhausted and is not retried;
  - another 429 uses `RetryInfo` for the delay;
  - 401/403 and `FAILED_PRECONDITION` mean no provider access;
  - 400/404 mean an unsupported capability.
- `store: false` turns off request logging.

## Not yet verified

No live request was made, because there is no Gemini key on this machine. All 33
tests use mocked HTTP in the documented format. Google documents combining
structured output with function calling as a preview feature of the Gemini 3 and 4
series. If a model rejects it, the probe reports `unsupported_capability`. To verify
with a real key:

```powershell
$env:PYTHONPATH = 'backend/src'
uv run --locked --group investigation python -m fraudlens.investigation.cli probe-provider --synthetic-only
```

The probe sends two synthetic requests (a tool call and an empty report) and no case
data.

## Limits

- Free-tier rate limits are low. A report takes up to 8 requests, and the workflow
  retries once, and only if the API asks to wait at most 2 s. A longer `RetryInfo`
  delay or a daily quota ends the attempt; start it again later.
- Report quality with Gemini has not been measured. The report-quality evaluations
  in `evals/investigation` were run with OpenAI.
