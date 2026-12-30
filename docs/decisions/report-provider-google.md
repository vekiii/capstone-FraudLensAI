# Google Gemini as the report provider

Date: 2026-12-04. Updated: 2026-12-30, after live runs with a free key.
Requested by: Vedran (free Google models instead of OpenAI).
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
GEMINI_MODEL=gemini-3.5-flash-lite
INVESTIGATION_MAX_OUTPUT_TOKENS=8192
INVESTIGATION_REQUEST_TIMEOUT_SECONDS=60
```

The model has no default; it must be named, as with OpenAI. Use
`gemini-3.5-flash-lite`: it wrote the most concrete reports in the live runs and its free
limits are high enough. `gemini-3.1-flash-lite` also works but needs the repair more
often. `gemini-3.8-flash`, the first suggestion, timed out in its only attempt and has a
much lower free request limit.

Set both limits as shown. The defaults are 4,096 output tokens and 30 s; live answers
reached 4,570 tokens, and thinking models spend output tokens on reasoning.

For dataset cases with real model scores, also use `INVESTIGATION_REPORT_PROMPT=v6`.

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
  application/json`. References are inlined; regex patterns and size limits are
  dropped, because Gemini otherwise rejects the schema ("too many states"). The local
  validator still checks the full original schema.
- Claims can only use evidence ids returned in the attempt, of the kind the validator
  accepts. Above 20 passages, `summary` and `risk_indicators` cannot cite procedures;
  the schema would be too large.
- A forced tool call is sent without the report schema. Gemini rejects the combination.
- Model turns are kept verbatim in the history, including `thoughtSignature`.
  Without them, thinking models return `MISSING_THOUGHT_SIGNATURE`.
- `finishReason` mapping:
  - `MAX_TOKENS` is an incomplete report;
  - safety-type reasons are a refusal;
  - malformed function calls are invalid output.
- HTTP status mapping:
  - 429 with a per-day `QuotaFailure` means the quota is exhausted and is not retried;
  - another 429 uses `RetryInfo` for the delay;
  - 503 without `RetryInfo` waits 2 s before the single retry;
  - 401/403 and `FAILED_PRECONDITION` mean no provider access;
  - 400/404 mean an unsupported capability.
- `store: false` turns off request logging.

## Behavior only for Gemini runs

Small Gemini models skipped evidence and repeated reads, so for this provider the
workflow also does the following. Other providers are unchanged.

- It forces `get_case_facts` first, then both account histories when history is available.
- It stops offering reads that are already done and keeps one request for the repair.
- It asks for English search queries, because the corpus is English.
- It adds the prompt `prompts/application/report-evidence-use-v1.md`, which asks for risk
  indicators based on the history instead of the score.
- When a history is too long, it shows the **newest** events. The others get the oldest
  ones. The choice is saved with the run (`history_selection`), so saved runs and the
  frozen evaluation do not change.

**Open team decision:** should OpenAI and the test provider also get the newest events?
The score is based on recent activity, so the newest events are more useful. The frozen
test `test_SAFE06_exact_frozen_history[INV-H07]` expects the oldest 50, so the change
needs a new evaluation version.

## Verification

Checked live on 2026-12-29 and 2026-12-30, on fixture and dataset cases and through the
app. With the final code, 13 of 13 dataset investigations finished. In the later manual
test, 1 of 3 attempts finished; the other two stopped on Google overload (503). Details,
numbers and unverified parts are in the
[live evidence](../../evidence/tasks/report-provider-google-live-2026-12-30.md).

To check a key, run the probe. It sends two synthetic requests and no case data:

```powershell
$env:PYTHONPATH = 'backend/src'
uv run --locked --group investigation python -m fraudlens.investigation.cli probe-provider --synthetic-only
```

## Limits

- **Overload.** The free tier returns 503 at times. The workflow retries once per
  attempt; after a second 503 the attempt fails and must be started again. More retries
  would change the agreed limits and need a team decision.
- **Rate limits.** The AI Studio page showed 15 requests per minute, 500 requests per day
  and 250,000 input tokens per minute for `gemini-3.5-flash-lite`. One investigation used
  37,000–118,000 input tokens, so running several at once can cause 429. The workflow
  retries only if the API asks to wait at most 2 s; a daily quota is not retried.
- **Quality.** Small models can still compare numbers wrongly, and recommended checks are
  often general. The analyst must open the cited evidence. Computing the comparisons in
  code would be more reliable, but it extends the evidence content.
- **Evaluation.** The report-quality evaluations in `evals/investigation` were run with
  OpenAI, not with Gemini.
