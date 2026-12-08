# Synthetic CSV pipeline fixtures

These five deterministic files are label-free, synthetic contract fixtures for Feature 008. They are small reviewable inputs, not real transactions, approved calibration/evaluation data, model evidence, or proof of model quality. No labels, targets, holdout answers, calibration values, or private records are present. The expected ledgers below were computed directly from the authored rows and the frozen `csv-and-quality-v1` rules; they are reference expectations, not output produced by an implementation under test.

All non-empty files use UTF-8, comma-separated fields, the exact v1 header and CRLF record separators. Each input is under the byte, record, and field limits. File hashes are SHA-256 of the exact bytes, before decoding or newline normalization.

## Frozen file ledger

| File | SHA-256 | Expected file result | source | accepted | rejected | duplicate | empty |
|---|---|---|---:|---:|---:|---:|---|
| `mixed.csv` | `0cca9c27586292141b3fa200b0d7080a7c1350273013840c711d0bb37ee800b1` | completed quality report | 4 | 1 | 2 | 1 | false |
| `clean.csv` | `ae686b925aaf5eea3b869aa8835c696465ef7485262148067cf0cf658444ce40` | completed quality report | 3 | 3 | 0 | 0 | false |
| `empty.csv` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | completed empty quality report; file reason `EMPTY_FILE` | 0 | 0 | 0 | 0 | true |
| `header-only.csv` | `701c1ab08a41eb8ddf83593da458ada95c922e6a76386d5e1949cd2be8077176` | completed empty quality report; valid header | 0 | 0 | 0 | 0 | true |
| `invalid.csv` | `60f12a8e48aa52a01dcaf0c2fca1152ce8c100f034cd2b23c653b3bd5edf08c7` | failed structural parse; `MALFORMED_CSV`, null row totals, no dataset | null | null | null | null | n/a |


## `mixed.csv` row ledger

Record number is the one-based data-record ordinal. The duplicate has the same event ID and identical canonical facts as record 1. Record 4 reuses that valid ID with changed payment amount. Record 2 has otherwise valid earlier fields and fails the amount-paid check.

| Record | Event ID | Outcome | Primary reason |
|---:|---|---|---|
| 1 | `mix-001` | accepted | none |
| 2 | `mix-002` | rejected | `INVALID_AMOUNT_PAID` |
| 3 | `mix-001` | duplicate | `DUPLICATE_IDENTICAL` |
| 4 | `mix-001` | rejected | `EVENT_ID_CONFLICT` |

Expected mixed counts reconcile: `4 = 1 + 2 + 1`. Expected reason counts: `INVALID_AMOUNT_PAID: 1`, `EVENT_ID_CONFLICT: 1`; duplicate count is represented by `DUPLICATE_IDENTICAL: 1` in row outcomes.

## `clean.csv` row ledger and time coverage

| Record | Event ID | Outcome | Primary reason |
|---:|---|---|---|
| 1 | `clean-001` | accepted | none |
| 2 | `clean-002` | accepted | none |
| 3 | `clean-003` | accepted | none |

Expected counts reconcile: `3 = 3 + 0 + 0`. Event timestamps run from `2024-01-01T00:00:00Z` through `2024-01-03T00:00:00Z`, an elapsed span of 48 hours (greater than 24 hours). The fixture contains no coverage declaration; the pipeline must require coverage separately when preparing data.

## Empty and structural-invalid inputs

`empty.csv` is zero bytes. `header-only.csv` contains only the exact v1 header and a final CRLF. Both produce an empty report with zero row counts and must not be prepared or scored. `invalid.csv` ends inside a quoted field; strict CSV parsing must fail the whole file with `MALFORMED_CSV` and null row totals, without publishing a dataset.

No expected model scores, calibration outputs, labels, or evaluation metrics are defined by these fixtures.
