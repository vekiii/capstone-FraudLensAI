# Google Gemini report provider — 2026-12-04

Branch `feature/rag-corpus-v2`, on top of `eb4f378`. Nothing committed. Instruction 10
in the [prompt record](../../prompts/development/2026-12-03-rag-corpus-v2.md); design in
the [decision](../../docs/decisions/report-provider-google.md).

## Sources checked before implementing

- The Gemini API v1beta discovery document
  (`https://generativelanguage.googleapis.com/$discovery/rest?version=v1beta`,
  revision 20261203). It confirms `models.generateContent` and the fields `contents`,
  `systemInstruction`, `tools.functionDeclarations[].parametersJsonSchema`,
  `toolConfig.functionCallingConfig.mode` (AUTO/ANY/NONE/VALIDATED),
  `generationConfig.responseJsonSchema`, `thinkingConfig`, `FunctionCall.id`,
  `Part.thoughtSignature`, `store`, the `finishReason` values and `usageMetadata`.
- The Google AI Studio documentation pages (pricing, models, structured output,
  function calling), now served from aistudio.google.com/docs. A subagent read them;
  parts of the pages were truncated and summarized. Recorded facts: free-tier
  content is used to improve Google's products; `gemini-3.8-flash`,
  `gemini-3.6-flash`, `gemini-3.5-flash-lite` and `gemini-4-hydrogen` are free;
  combining structured output with function calling is a preview feature of the
  Gemini 3 and 4 series.

## What was built

| Unit | Files |
| --- | --- |
| Provider | `backend/src/fraudlens/investigation/provider_google.py` |
| Settings | `settings.py`: `provider: google`, `GEMINI_API_KEY`, `GEMINI_MODEL`; Google allows 8,192 output tokens and 60 s |
| Workflow | `workflow.py`: binding records `provider_mode: google` and the model; `_provider` builds `GoogleProvider` |
| Probe | `provider.probe_provider` and `cli probe-provider` use Google when `provider=google` |
| Contract | `RunView.provider_mode` enum adds `google` (`schemas.json`, `web/src/investigation/contracts.ts`) |
| Diagnostics | lower-cased Gemini status names are allowed as safe provider codes |

## Tests

- RED: `test_investigation_google.py` failed at collection (no
  `provider_google`).
- GREEN: 33 passed, all over mocked HTTP:
  - request shape;
  - schema projection;
  - tool round trip with verbatim model content and thought signatures;
  - function calls without an id;
  - tool-choice mapping;
  - repair turn;
  - finish reasons;
  - seven HTTP error mappings (no error message leaks);
  - input and response caps;
  - settings;
  - provider built from the binding;
  - a full fixture investigation to `ready_for_review` with four Gemini-shaped
    responses;
  - the synthetic probe;
  - the CLI refusal without a key.
- A first version of the CLI change refused the probe for `provider=test`, which
  broke `test_investigation_probe.py`. That check was removed: the probe still uses
  OpenAI unless `provider=google`. The probe, Google and settings tests then passed
  (118).
- Full backend, `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest backend/tests`,
  before that fix: 1,517 passed, 23 failed, 39 skipped, 4 errors (the 22 known
  artifact and bridge failures plus that probe test). After the fix: 1,518 passed,
  22 failed, 39 skipped, 4 errors, all of them the known artifact and bridge failures.
  Ruff passed. Web: 301 passed, build passed.

## Not verified

No live Gemini request: there is no key on this machine. Still unverified:
- that the chosen model accepts `responseJsonSchema` together with tools;
- the real free-tier rate limits;
- report quality.

The first check is `cli probe-provider --synthetic-only` with a key in `.env`.
