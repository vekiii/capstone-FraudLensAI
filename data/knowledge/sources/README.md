# Knowledge source candidates

This folder lists candidate source documents for expanding the RAG corpus beyond
`fraudlens-aml-knowledge-v1`, which has six short documents (about 3 KB of text).

| File | Contents |
| --- | --- |
| `catalog.json` | One entry per source: URL, publisher, language, jurisdiction, license, whether its text may be committed (`redistribution`), and why it is relevant. |
| `catalog.lock.json` | Written by the download script: file name, size and SHA-256 of every downloaded file. |

## Download

```powershell
python scripts/fetch_knowledge_sources.py --extract
```

Raw files go to `data/raw/knowledge-sources/` and plain-text copies to
`data/raw/knowledge-sources/text/`. Both locations are ignored by Git. PDF text
extraction uses `pdftotext`, which ships with Git for Windows (`mingw64/bin`).
Compare the hashes in `catalog.lock.json` to confirm you have the same bytes.

FFIEC (`bsaaml.ffiec.gov`) serves a CAPTCHA to scripts. Open the two FFIEC URLs
from the catalog in a browser, save them as
`data/raw/knowledge-sources/ffiec-sar-overview.pdf` (or `.html`) and
`data/raw/knowledge-sources/ffiec-appendix-f-red-flags.pdf`, then rerun the
script to record their hashes.

## Source groups

- **sar-reporting**: FinCEN SAR narrative guidance, SAR FAQs (2021, 2025), filing instructions, supporting documentation, sharing guidance; FFIEC SAR overview.
- **typologies**: FinCEN advisories and alerts (money mules, funnel accounts, human trafficking, elder exploitation, corruption, Chinese money laundering networks, business email compromise, pig butchering); FFIEC Appendix F red flags.
- **regulation**: current eCFR sections of 31 CFR (bank SAR rule, AML program, beneficial ownership, structuring, CTR filing).
- **dataset**: IBM AML-Data README, license and paper.
- **serbia**: APML indicator lists and reporting recommendations, APML and NBS guidelines, the AML/CFT law (unofficial consolidation).

## License rules

Only public-domain text is committed.

- `public_domain`: US federal government works (FinCEN, eCFR, FFIEC). Converted Markdown is committed.
- `licensed`: everything under a license or with unclear reuse terms: IBM README and paper (Apache-2.0, arXiv), the Paragraf consolidation of the law, NBS and APML material. Raw files stay in `data/raw/`, and converted Markdown goes to `documents/local/`. Both are ignored by Git.

## Convert to Markdown

```powershell
uv run --locked --group corpus python scripts/convert_knowledge_sources.py
python scripts/build_knowledge_manifest_v2.py
```

`uv run` adds the `corpus` group without removing other groups. Do not use
`uv sync --group corpus` alone: it removes the `ml` and `investigation` groups.

Output goes to `data/knowledge/fraudlens-aml-knowledge-v2/documents/<id>.md`, or
to `documents/local/<id>.md` for licensed sources. Each file has a `# title`,
a provenance header, then `## ` sections, which is the structure
`fraudlens.investigation.knowledge.stage()` splits on. Serbian-language
sources are skipped for now.

The PDF converter uses font size, weight and family to find headings. It drops
running headers, page numbers, footnotes and side boxes, which are set in smaller
type, and rebuilds paragraphs. Layouts that differ from FinCEN advisories have
their own entries in `DOCUMENT_SETTINGS` inside the script. The output is
deterministic: the same input gives byte-identical files.

## From Markdown to corpus

`build_knowledge_manifest_v2.py` lists every converted document in
`fraudlens-aml-knowledge-v2/manifest.json`, the corpus the app uses. There is no
review step ([decision](../../../docs/decisions/rag-corpus-v2.md)): fix conversion
errors in the converter, and remove sections that should not be searchable from
`included_sections`. See [the v2 corpus README](../fraudlens-aml-knowledge-v2/README.md).
US sources are not Serbian law, and historical guidance must stay labelled as
historical.
