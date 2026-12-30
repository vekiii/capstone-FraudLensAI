# Gemini report provider: live runs — 2026-12-29 and 2026-12-30

Branch `feature/gemini-live-reports`, commits `57cf4a4`, `b57cb27` and `4c34c6c` on top
of `b245b9f`. Not pushed. This continues the
[mocked-HTTP evidence](report-provider-google-2026-12-04.md); the design is in the
[decision](../../docs/decisions/report-provider-google.md).

Setup: Windows, CPU only, Python 3.14.7, a free Google AI Studio key, corpus v2 with
hybrid search. Only synthetic data was sent: fixture cases and IBM AML-Data cases from
`model-case-bridge-v1` (65 cases, manifest SHA-256 `16760ba3…d2004`). Dataset cases use
report prompt `v6`, 8,192 output tokens and a 60 s request timeout.

## What failed live and was fixed

| Problem | Fix | Commit |
| --- | --- | --- |
| Gemini rejects a forced tool call combined with a JSON report format, so the probe always failed | A forced call is sent without the report format | `57cf4a4` |
| `gemini-3.5-flash-lite` rejected the report schema ("too many states") | Size limits are not sent; the local validator still enforces the full schema | `57cf4a4` |
| Claims cited evidence that does not exist | Claims can only use evidence ids returned in the attempt | `57cf4a4` |
| The workflow capped requests at 30 s | The configured timeout applies up to 60 s | `57cf4a4` |
| A 503 was retried immediately | 2 s wait before the single retry | `57cf4a4` |
| A report was written without reading the case | `get_case_facts` is forced first | `b57cb27` |
| Searches were in Serbian, the corpus is English | The search tool asks for one specific English question | `b57cb27` |
| The bound schema was rejected from 10 passages on | Procedures are offered in fewer sections above 20 passages; works with 55 | `b57cb27` |
| Long histories showed only their oldest events | Gemini runs get the newest events | `4c34c6c` |
| The receiver's history was often not read | Both sides are required when history is available | `4c34c6c` |
| Repeated reads used up the 8 requests | Finished reads are no longer offered; one request is kept for the repair | `4c34c6c` |
| Risk indicators only repeated the score | [Prompt addendum](../../prompts/application/report-evidence-use-v1.md) asks for patterns in the history | `4c34c6c` |

## The cut histories

The 65 bridge cases have 130 account histories. The 16,000 B tool-result limit cut 65 of
them to 15–17 events, and those were the oldest ones. In 52 of the 65, the model saw no
event from the last 24 hours although there were some. With the newest events selected,
this happens in none of them. Counts and totals always covered the whole window.

The choice is stored per run (`history_selection` in the binding). Saved runs, the OpenAI
and test providers, and the frozen evaluation keep the oldest events:
`test_SAFE06_exact_frozen_history[INV-H07]` expects the first 50.

## Dataset cases, before and after `4c34c6c`

| | Before (`b57cb27`) | After |
| --- | --- | --- |
| Finished investigations | 8/8 | 13/13 |
| Both histories read | 3/8 | 12/12 |
| Risk indicators based on the history | 0/8 | 12/12 |

"After" is the same 8 cases, 4 cases not used while writing the prompt, and one run
through the API and worker, which is not in the last two rows. "Finished" means
`ready_for_review` or `needs_information`. These are small samples with one run per case,
not a quality evaluation. Intermediate versions had failures; they led to the last fixes.

- 247 amounts and times in the claims all exist in the run's evidence. 9 of them are not
  in the evidence item that the claim cites.
- Manual reading of 22 risk indicators found one wrong detail: row 2172456
  (`gemini-3.1-flash-lite`) gives 543.80 as the largest earlier amount instead of 1,011.06.
- Row 2959955 now reports the two inflows of 49,704.32 and 23,283.41 USD one minute before
  the transaction. The earlier report missed them.
- One investigation used 37,000–118,000 input tokens and took 18–40 s. The largest answer
  had 4,570 output tokens, more than the default limit of 4,096.

## Fixture cases (`b57cb27`)

11 of 12 runs finished (CASE-001 to CASE-003, two models, two runs each). The other one
got HTTP 503 twice in a row. Fixture cases were not run live again after `4c34c6c`.

## Models

- `gemini-3.5-flash-lite`: more concrete reports; the recommended model.
- `gemini-3.1-flash-lite`: works, but usually needs the repair because of citation lists.
- `gemini-3.8-flash` and `gemini-3.6-flash`: one attempt each, both ended after two 30 s
  timeouts, before the timeout fix. Not tried again.

## Manual test in the app, 2026-12-30

Milan ran the app by hand and reported that it seems to work. The local store holds three
attempts, all for row 2959955 with `gemini-3.5-flash-lite`:

| Start (UTC) | Result | Requests | Note |
| --- | --- | --- | --- |
| 15:01 | `failed` | 6 | 503 twice while drafting; the first search took 57 s |
| 15:04 | `failed` | 6 | Retry of the first attempt; evidence reused, 503 twice again |
| 15:08 | `ready_for_review` | 6 | 503 once, the automatic retry succeeded; search 15 s |

Both failures were Google overload, not an application error. No analyst review was saved.
The slow first search was not investigated; the likely cause is loading the embedding
model. It leaves less of the 120 s for the report.

## Tests

- Affected files, before committing `4c34c6c`: 127 passed.
- Full backend with that code: 1,524 passed, 26 failed, 31 errors, 6 skipped, in four
  parallel parts. The same 57 tests did not pass before the change: `lightgbm` is not
  installed here, Python is 3.14.7 instead of 3.14.10, and one test depends on CRLF.
- Ruff on `backend` passed.

## Not verified

- Report quality on a proper evaluation set; no second person has reviewed the reports.
- The score lookup on **Cases**, because `lightgbm` is missing on this machine.
- Local score contributions with Gemini: 2 of 4 runs hit HTTP 429 and the other two
  reports drifted to score technicalities, so the option was left off.
