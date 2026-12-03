# RAG corpus v2: sources, conversion, manifest v2 and chunker v2 — 2026-12-03

Branch `feature/rag-corpus-v2` from `main` at `bee6ff9`. Nothing committed.
Instructions: [prompt record](../../prompts/development/2026-12-03-rag-corpus-v2.md).
Environment: Windows 10, Python 3.14 (uv), pdfplumber 0.11.11 in the new `corpus`
dependency group.

## What was built

| Unit | Files |
| --- | --- |
| Source catalog and download | `data/knowledge/sources/catalog.json`, `catalog.lock.json`, `scripts/fetch_knowledge_sources.py` |
| PDF/HTML to Markdown | `scripts/convert_knowledge_sources.py` |
| Manifest v2 | `scripts/build_knowledge_manifest_v2.py`, `data/knowledge/fraudlens-aml-knowledge-v2/manifest.json`, `README.md`, `retrieval.json` |
| Chunker v2 and staging | `backend/src/fraudlens/investigation/chunking.py`, `knowledge.py` (`_stage_v2`, draft refusal in `publish`), `cli.py` |
| Tests | `backend/tests/unit/test_investigation_knowledge_v2.py` |

## Sources

32 catalogued sources, all downloaded and hashed in `catalog.lock.json`. The two
FFIEC pages were saved by hand from a browser (FFIEC serves a CAPTCHA to scripts);
their retrieval time is the saved file's modification time. Licensed sources (IBM,
arXiv, NBS, APML, Paragraf) are kept out of Git: raw files under `data/raw/`,
converted text under `documents/local/`, both ignored. Scanned APML PDFs and Serbian
sources are not converted yet, as instructed.

## Conversion

`uv run --locked --group corpus python -I -X utf8 scripts/convert_knowledge_sources.py`
converted 25 English sources: 22 public-domain files and 3 licensed local files.
A second run produced byte-identical output. Fixes this session:

- FFIEC HTML parser: reads only `#manualcontent`, drops footnote tooltips, maps
  `h4` to `##` and `h5`/`h6` to `###`, keeps lists. In Appendix F, the `h4`
  headings after "…May Indicate Terrorist Financing" become its subsections.
- Pig-butchering alert: a side-box topic list was merged into a 198-character
  heading; a per-document rewrite restores the heading.

The converted text is a draft: no document has been reviewed against its source.

## Manifest v2 and chunker v2

`python -I -X utf8 scripts/build_knowledge_manifest_v2.py` wrote 31 documents
(6 authored v1 documents with their existing review, 25 pending) with status
`draft`. `--check` then reported the manifest up to date.

`prepare-knowledge --stage-only` on v2:
`Validated draft corpus: corpus_9956f7c6577d735e19b65d23c036884bc14ba9b1cab5da48d9867e517ed6e9c5 868`.
Without `--stage-only` it printed
`Draft corpus: every document needs a completed review before publication.` and
exited 2 without creating the store. On v1, `--stage-only` gave
`corpus_2fa1aa3379fadf2749300897ef79b9239c2ced2da311b370a8974d709b0bfaf3 6`, the
identity already recorded in `evals/capstone/manifest.json`, so v1 is unchanged.

Passage statistics on the v2 draft: 868 passages; length 86 to 1,592 characters,
median 820; none ends on a heading; staging takes 0.66 s and is deterministic.

## Tests

RED: the new test module failed at collection (`No module named
'fraudlens.investigation.chunking'`), then the manifest tests failed with
`Invalid manifest` once the chunker existed. GREEN: the v2 module and the existing
knowledge tests passed, 40 passed and 1 skipped. The skipped test is the
repository-manifest check, which was skipped because the manifest did not exist
yet. It runs now.

Full backend suite after `uv sync --locked --all-groups` (an earlier
`uv sync --group corpus` had removed the `ml` and `investigation` groups; the
README now uses `uv run`), with `PYTHONUTF8=1 uv run --no-sync pytest backend/tests`:
**1,431 passed, 33 failed, 33 skipped, 4 errors**. None of the failures is in
knowledge, retrieval or the CLI:

- `test_artifacts`, `test_resource_guard`, `test_local_contribution_flow`: `Python
  runtime version mismatch` with the stored model artifacts (local Python 3.14.3),
  missing trusted artifact root or bridge source on this machine.
- `test_capstone_execution` (11): `No module named 'evals'`, which only happens with
  `uv run pytest`. With `.venv/Scripts/python.exe -m pytest` it passed, together with
  both knowledge test modules: 53 passed.

The same four failing modules, run on a clean `HEAD` (`bee6ff9`) worktree with
`python -m pytest`: 22 failed, 27 passed, 4 errors. These are the same artifact and
bridge failures, so they existed before this change.

## Limits and pending

- Human review of the 25 converted documents (`review` blocks in the manifest).
- No embedding index, hybrid retrieval or v2 evaluation set yet; the BM25 cutoff
  in `retrieval.json` is the v1 heuristic, not evaluated on v2.
- The v6 LLM selection path accepts at most 20 passages and does not scale to v2.
- Contributors rebuild the licensed local files themselves; `content_sha256`
  shows whether their rebuild matches.
