"""Convert downloaded knowledge sources into sectioned Markdown for corpus v2.

Usage (from the repository root, after scripts/fetch_knowledge_sources.py):
    uv run --locked --group corpus python scripts/convert_knowledge_sources.py
    uv run --locked --group corpus python scripts/convert_knowledge_sources.py --only fincen-sar-faqs-2025

Input:  data/raw/knowledge-sources/<id>.<ext> listed in data/knowledge/sources/catalog.json
Output: data/knowledge/fraudlens-aml-knowledge-v2/documents/<id>.md        (public domain, tracked)
        data/knowledge/fraudlens-aml-knowledge-v2/documents/local/<id>.md  (licensed, ignored by Git)

Each output file has a "# title" line, a short provenance header, then "## " sections,
which is the structure fraudlens.investigation.knowledge.stage() splits on. Serbian
sources and sources marked "convert": false are skipped.

PDF conversion uses font size and weight to tell headings from body text, drops
running headers, page numbers, footnotes and side boxes (smaller fonts), and rebuilds
paragraphs. Per-document settings in DOCUMENT_SETTINGS handle layouts that differ
from the default FinCEN advisory layout. The output is a draft for human review.
"""
import argparse
import collections
import io
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'data/knowledge/sources/catalog.json'
OUTPUT = ROOT / 'data/knowledge/fraudlens-aml-knowledge-v2/documents'
LOCAL = OUTPUT / 'local'

BULLETS = '•▪◦●■□➢✓'
SENTENCE_END = re.compile(r'[.,;:?!”"]$')
HEADING_END = re.compile(r'[.,;?!”"]$')   # a heading may end with ":" but not with a sentence
MID_SENTENCE = re.compile(r'\w{2,}\. [A-Z]')  # "SAR. Rather ..." is prose, not a heading
PAGE_NUMBER = re.compile(r'^(page\s*)?\d{1,3}(\s*(of|/)\s*\d{1,3})?$', re.I)

# Defaults suit FinCEN advisories: 12 pt body, 14-18 pt headings, 10-11 pt footnotes
# and side boxes. Sizes are in points; None means "derive from the document".
DEFAULTS = dict(
    keep_min_size=None,      # drop characters smaller than this (default: body - 0.5)
    heading_min_size=None,   # blocks at least this large are headings (default: body + 1.5)
    bold_headings=False,     # short, fully bold body-size blocks without end punctuation
    font_headings=True,      # short body-size blocks set in a different font family
    bold_level=None,         # "##" or "###"; default "###" when size headings exist
    sublevel_patterns=[],    # bold/font headings matching these go one level deeper
    toplevel_patterns=[],    # headings matching these are always "##"
    heading_patterns=[],     # lines matching these become standalone headings
    pattern_level='##',
    indent_bullets=False,    # indented body blocks become "- " list items (unreliable; opt in)
    skip_pages=[],           # 1-based pages to ignore (covers, tables of contents)
    columns=1,               # 2 for two-column layouts
    x_tolerance=3,           # pdfplumber word-gap tolerance; lower it when words run together
    drop_patterns=[],        # lines matching these are removed (in addition to SIDE_BOX_LABELS)
    stop_at_heading=None,    # regex; stop at the first heading matching it
)

# Labels of the first-page side boxes in FinCEN advisories; their content is in smaller
# type and already dropped, so the labels would otherwise become empty headings.
SIDE_BOX_LABELS = [r'^Suspicious Activity Report \(SAR\)$', r'^(SAR )?Filing Request:?$',
                   r'^This (Advisory|Alert) should be( shared with:?)?$', r'^shared with:?$']

DOCUMENT_SETTINGS = {
    'fincen-sar-narrative-guidance-2003': dict(
        keep_min_size=10.5, skip_pages=[1, 2], bold_headings=True),
    'fincen-joint-sar-faqs-2021': dict(heading_patterns=[r'^Question \d+:'], font_headings=False),
    'fincen-sar-faqs-2025': dict(heading_patterns=[r'^Question \d+:'], font_headings=False),
    'fincen-fin-2007-g003-supporting-documentation': dict(bold_headings=True, bold_level='##'),
    'fincen-fin-2010-g006-sar-sharing-affiliates': dict(bold_headings=True, bold_level='##'),
    'fincen-sar-common-errors-2007': dict(bold_headings=True, bold_level='##'),
    'fincen-sar-filing-instructions': dict(
        keep_min_size=11.5, skip_pages=[1, 2, 3], bold_headings=True, bold_level='##',
        sublevel_patterns=[r'^\d+\.\d+', r'^Item\b'], drop_patterns=[r'^-{5,}']),
    'nbs-smernice-spn-2025-en': dict(keep_min_size=13.5, heading_min_size=20, bold_headings=True,
                                     bold_level='##'),
    'fincen-alert-pig-butchering-2023': dict(heading_rewrites=[(  # side-box topic list merged in
        r'^(Reminder of Relevant BSA Obligations and Tools for U\.S\. Financial Institutions) .+$',
        r'\1')]),
    'ffiec-appendix-f-red-flags': dict(nest_h4_after=r'May Indicate Terrorist Financing'),
    'ibm-aml-paper-2023': dict(keep_min_size=9.5, heading_min_size=11.5, x_tolerance=1.5,
                               stop_at_heading=r'^(\d+\s+)?References$',
                               toplevel_patterns=[r'^\d+ [A-Z]', r'^Abstract$', r'^Acknowledgments']),
}


# ---------------------------------------------------------------- PDF input

def open_pdf(path):
    pdf = pdfplumber.open(path)
    if len(pdf.pages):
        return pdf
    # Damaged cross-reference tables: pdfium repairs them when it re-saves the file.
    import pypdfium2
    buffer = io.BytesIO()
    pypdfium2.PdfDocument(str(path)).save(buffer)
    buffer.seek(0)
    return pdfplumber.open(buffer)


def dominant(values):
    return collections.Counter(values).most_common(1)[0][0]


def is_bold(fontname):
    return any(marker in fontname for marker in ('Bold', 'Black', 'Heavy', 'Semibold'))


def family(fontname):
    """'AYIMIX+CenturyGothic-Bold' -> 'CenturyGothic'."""
    return re.split(r'[-,]', fontname.split('+')[-1])[0]


def pdf_lines(pdf, settings):
    """Yield dicts for every text line, in reading order, with size and weight."""
    sizes = collections.Counter(round(c['size'], 1) for page in pdf.pages for c in page.chars
                                if c['text'].strip())
    body = dominant(sizes.elements())
    keep_min = settings['keep_min_size'] or body - 0.5
    lines = []
    for page in pdf.pages:
        if page.page_number in settings['skip_pages']:
            continue
        regions = [page]
        if settings['columns'] == 2:
            middle = page.width / 2
            regions = [page.crop((0, 0, middle, page.height)), page.crop((middle, 0, page.width, page.height))]
        for region in regions:
            kept = region.filter(lambda obj: obj.get('object_type') != 'char' or obj['size'] >= keep_min)
            for line in kept.extract_text_lines(return_chars=True, x_tolerance=settings['x_tolerance']):
                chars = [c for c in line['chars'] if c['text'].strip()]
                if not chars or not line['text'].strip():
                    continue
                lines.append(dict(
                    page=page.page_number, width=page.width, top=line['top'], bottom=line['bottom'],
                    x0=line['x0'], size=dominant(round(c['size'], 1) for c in chars),
                    family=dominant(family(c['fontname']) for c in chars),
                    bold=sum(is_bold(c['fontname']) for c in chars) / len(chars) > .9,
                    text=re.sub(r'\s+', ' ', line['text']).strip()))
    body_family = dominant(line['family'] for line in lines if line['size'] == body) if lines else None
    return lines, body, body_family


def drop_furniture(lines, page_count, settings):
    """Remove running headers/footers, page numbers and configured patterns."""
    def key(text):
        return re.sub(r'\d+', '#', text.lower())
    pages_with = collections.defaultdict(set)
    for line in lines:
        pages_with[key(line['text'])].add(line['page'])
    threshold = max(2, 0.3 * page_count)
    drops = [re.compile(p, re.I) for p in settings['drop_patterns'] + SIDE_BOX_LABELS]
    return [line for line in lines
            if not PAGE_NUMBER.match(line['text'])
            and len(line['text']) > 2
            and not (len(pages_with[key(line['text'])]) >= threshold and len(line['text']) < 100)
            and not any(p.search(line['text']) for p in drops)]


def pdf_blocks(lines, body, settings):
    """Group lines into heading and paragraph blocks."""
    heading_min = settings['heading_min_size'] or body + 1.5
    patterns = [re.compile(p) for p in settings['heading_patterns']]
    blocks = []
    for line in lines:
        pattern_heading = any(p.search(line['text']) for p in patterns)
        large = line['size'] >= heading_min
        bullet = line['text'][0] in BULLETS
        previous = blocks[-1] if blocks else None
        continues = (
            previous is not None and not pattern_heading and not bullet
            and previous['kind'] != 'pattern'
            and previous['large'] == large
            and previous['bold'] == line['bold']
            and previous['family'] == line['family']
            and (
                # same page, small vertical gap
                (previous['page'] == line['page']
                 and 0 <= line['top'] - previous['bottom'] < 0.75 * line['size'])
                # paragraph broken by a page break
                or (previous['page'] + 1 == line['page'] and not large
                    and not SENTENCE_END.search(previous['lines'][-1])
                    and line['text'][:1].islower())
            ))
        if continues:
            previous['lines'].append(line['text'])
            previous['bottom'], previous['page'] = line['bottom'], line['page']
        else:
            blocks.append(dict(kind='pattern' if pattern_heading else 'text', large=large,
                               bold=line['bold'], family=line['family'], size=line['size'],
                               page=line['page'], width=line['width'], x0=line['x0'],
                               bottom=line['bottom'], lines=[line['text']]))
    return blocks, heading_min


def page_margins(blocks):
    """Most common left edge of body paragraphs on each page (indented blocks are list items)."""
    edges = collections.defaultdict(list)
    for block in blocks:
        if block['kind'] == 'text' and not block['large']:
            edges[block['page']].append(round(block['x0']))
    if not edges:
        return {}
    document = dominant(x for values in edges.values() for x in values)
    # Use the document margin, except on pages laid out differently (e.g. a first page
    # whose text column starts to the right of a side box).
    return {page: dominant(values) if abs(dominant(values) - document) > 60 else document
            for page, values in edges.items()}


def join_lines(lines):
    text = ''
    for line in lines:
        if not text:
            text = line
        elif text.endswith('-') and not text.endswith(' -'):
            text += line  # keep the hyphen: these sources do not hyphenate words
        else:
            text += ' ' + line
    return text


def pdf_markdown(path, settings):
    with open_pdf(path) as pdf:
        lines, body, body_family = pdf_lines(pdf, settings)
        lines = drop_furniture(lines, len(pdf.pages), settings)
    blocks, heading_min = pdf_blocks(lines, body, settings)
    # A large block right after another large block of the same size, with no text in
    # between, is a centred list of topics under a heading (or a repeated heading).
    blocks = [b for i, b in enumerate(blocks)
              if not (i and b['large'] and blocks[i - 1]['large'] and blocks[i - 1]['size'] == b['size'])]
    margins = page_margins(blocks)
    toplevels = [re.compile(p) for p in settings['toplevel_patterns']]
    sublevels = [re.compile(p) for p in settings['sublevel_patterns']]
    heading_sizes = sorted({b['size'] for b in blocks if b['large']}, reverse=True)
    # A heading size that appears only on the first page is the document title.
    if heading_sizes and all(b['page'] == blocks[0]['page'] for b in blocks
                             if b['large'] and b['size'] == heading_sizes[0]):
        title_size = heading_sizes.pop(0)
        blocks = [b for b in blocks if not (b['large'] and b['size'] == title_size)]
    levels = {size: '##' if i == 0 else '###' for i, size in enumerate(heading_sizes)}
    bold_level = settings['bold_level'] or ('###' if heading_sizes else '##')
    stop = re.compile(settings['stop_at_heading'], re.I) if settings['stop_at_heading'] else None
    out = []
    for block in blocks:
        text = join_lines(block['lines'])
        short_heading = (len(text) <= 150 and not HEADING_END.search(text)
                         and not MID_SENTENCE.search(text) and text[0] not in BULLETS)
        if block['kind'] == 'pattern':
            level = settings['pattern_level']
        elif block['large']:
            level = levels.get(block['size'], '###')
        elif short_heading and len(text.split()) <= 14 and (
                (settings['bold_headings'] and block['bold'])
                or (settings['font_headings'] and block['family'] != body_family)):
            level = '###' if any(p.search(text) for p in sublevels) else bold_level
        else:
            level = None
        if level and not re.search(r'[A-Za-z]{3}', text):
            continue  # stray margin marks (e.g. a rotated arXiv stamp), not headings
        if level and any(p.search(text) for p in toplevels):
            level = '##'
        if level:
            if stop and stop.search(text):
                break
            out.append((level, text.rstrip(':').strip()))
        elif text[0] in BULLETS:
            out.append((None, '- ' + text[1:].strip()))
        elif settings['indent_bullets'] and block['x0'] > margins.get(block['page'], 0) + 6:
            out.append((None, '- ' + text))
        else:
            out.append((None, text))
    return out


# --------------------------------------------------------------- HTML input

class ECFRParser(HTMLParser):
    """Collect paragraphs (with indent level) from an eCFR renderer fragment."""

    def __init__(self):
        super().__init__()
        self.paragraphs, self.title, self._current, self._in, self._skip = [], None, None, None, 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ('script', 'style'):
            self._skip += 1
        elif tag == 'h4':
            self._in, self._current = 'title', []
        elif tag == 'p':
            match = re.search(r'indent-(\d)', attrs.get('class', ''))
            self._in, self._current = int(match.group(1)) if match else 0, []

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self._skip -= 1
        elif tag in ('h4', 'p') and self._in is not None:
            text = re.sub(r'\s+', ' ', ''.join(self._current)).strip()
            if self._in == 'title':
                self.title = text
            elif text:
                self.paragraphs.append((self._in, text))
            self._in, self._current = None, None

    def handle_data(self, data):
        if self._current is not None and not self._skip:
            self._current.append(data)


def ecfr_markdown(path):
    parser = ECFRParser()
    parser.feed(path.read_bytes().decode('utf-8'))
    words = sum(len(text.split()) for _, text in parser.paragraphs)
    if words < 400 or not any(level == 1 for level, _ in parser.paragraphs):
        return [('##', 'Rule text')] + [(None, text) for _, text in parser.paragraphs]
    out = []
    for level, text in parser.paragraphs:
        if level == 1:
            # "(a) General. Every bank shall ..." -> heading "(a) General", body keeps the text
            match = re.match(r'^(\([a-z]+\))\s+([^.—]{2,200}?)\s*[.—]\s*(.*)$', text)
            if match:
                out.append(('##', f'{match.group(1)} {match.group(2)}'))
                if match.group(3):
                    out.append((None, match.group(3)))
            else:
                out.append(('##', text.split(' ', 1)[0] + ' ' + ' '.join(text.split()[1:7]) + ' ...'))
                out.append((None, text))
        elif not out:
            out.extend([('##', 'Introductory text'), (None, text)])
        else:
            out.append((None, text))
    return out


class FFIECParser(HTMLParser):
    """Collect headings, paragraphs and list items from a saved FFIEC BSA/AML Manual page.

    Only the ``#manualcontent`` element is read. Footnotes (``sup.hasTooltip`` with a
    ``span.tooltiptext``) and the page's own ``h3`` title are dropped; glossary popovers
    keep their visible text.
    """

    BLOCKS = {'p', 'div', 'li', 'ul', 'ol', 'h3', 'h4', 'h5', 'h6', 'table', 'tr', 'br'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items, self._depth, self._skip, self._text = [], 0, [], []
        self._lists, self._heading = [], None

    def _flush(self):
        text = re.sub(r'\s+', ' ', ''.join(self._text)).strip()
        text = re.sub(r'\(\s+', '(', re.sub(r'\s+\)', ')', text))  # "( 31 USC" from line breaks
        self._text = []
        if not text:
            return
        if self._heading:
            self.items.append((self._heading, text))
        elif self._lists:
            kind, counter = self._lists[-1]
            indent = '  ' * (len(self._lists) - 1)
            marker = f'{counter}.' if kind == 'ol' else '-'
            self.items.append(('li', f'{indent}{marker} {text}'))
        else:
            self.items.append((None, text))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if not self._depth:
            if tag == 'div' and attrs.get('id') == 'manualcontent':
                self._depth = 1
            return
        if tag == 'div':
            self._depth += 1
        if self._skip:
            if tag == self._skip[-1][0]:
                self._skip[-1][1] += 1
            return
        classes = (attrs.get('class') or '').split()
        if tag in ('script', 'style') or 'hasTooltip' in classes or 'tooltiptext' in classes:
            self._skip.append([tag, 1])
            return
        if tag in self.BLOCKS:
            self._flush()
        if tag in ('h3', 'h4', 'h5', 'h6'):
            self._heading = tag
        elif tag in ('ul', 'ol'):
            self._lists.append([tag, 0])
        elif tag == 'li' and self._lists:
            self._lists[-1][1] += 1

    def handle_endtag(self, tag):
        if not self._depth:
            return
        if self._skip:
            if tag == self._skip[-1][0]:
                self._skip[-1][1] -= 1
                if not self._skip[-1][1]:
                    self._skip.pop()
            if tag == 'div':
                self._depth -= 1
            return
        if tag in self.BLOCKS:
            self._flush()
        if tag in ('h3', 'h4', 'h5', 'h6'):
            self._heading = None
        elif tag in ('ul', 'ol') and self._lists:
            self._lists.pop()
        if tag == 'div':
            self._depth -= 1

    def handle_data(self, data):
        if self._depth and not self._skip:
            self._text.append(data)


def ffiec_markdown(path, settings):
    parser = FFIECParser()
    parser.feed(path.read_bytes().decode('utf-8'))
    parser.close()
    out, nested = [], False
    for kind, text in parser.items:
        if kind == 'h3':
            continue  # the page title; the catalog title is used instead
        if kind == 'h4':
            if nested:
                out.append(('###', text))
                continue
            out.append(('##', text))
            pattern = settings.get('nest_h4_after')
            nested = bool(pattern and re.search(pattern, text))
        elif kind in ('h5', 'h6'):
            out.append(('###', text))
        elif kind == 'li':
            out.append(('li', text))
        else:
            out.append((None, text))
    return out


def markdown_file(path):
    """IBM README: keep the text, turn bold all-caps lines into sections."""
    out = [('##', 'Overview')]
    for line in path.read_text(encoding='utf-8').splitlines():
        stripped = line.strip()
        if not stripped or stripped == '<br>' or stripped.startswith('# '):
            continue
        heading = re.fullmatch(r'\*\*([A-Z][A-Z ]+)\*\*', stripped)
        if heading:
            out.append(('##', heading.group(1).title()))
        else:
            out.append((None, line.rstrip()))
    return out


# ------------------------------------------------------------------ output

def render(source, items):
    """Build the Markdown text, merging consecutive body lines and deduplicating sections."""
    header = [f"# {source['title']}", '',
              f"Source: {source['publisher']}, {source.get('landing_page') or source['url']}",
              f"Jurisdiction: {source['jurisdiction']}",
              f"Published: {source.get('published') or 'unknown'}",
              f"License: {source['license']}",
              'Converted automatically from the downloaded source; pending human review.', '']
    body, seen, current_has_text, last_base = [], collections.Counter(), False, None
    if items and items[0][0] != '##':
        items = [('##', 'Overview')] + items
    previous = None
    for level, text in items:
        if level == '##':
            if body and not current_has_text:
                seen[last_base] -= 1
                del body[-2:]  # the previous top-level heading had nothing under it
            name = last_base = text.rstrip(':').strip()
            seen[name] += 1
            if seen[name] > 1:
                name = f'{name} ({seen[name]})'
            body += [f'## {name}', '']
            current_has_text = False
        elif level == '###':
            body += [f'### {text}', '']
            current_has_text = True
        elif level == 'li':
            if previous == 'li':
                body.pop()  # keep list items together as one tight Markdown list
            body += [text, '']
            current_has_text = True
        else:
            body += [text, '']
            current_has_text = True
        previous = level
    while body and body[-1] == '':
        body.pop()
    return '\n'.join(header + body) + '\n'


def convert(source, raw_dir):
    sid = source['id']
    candidates = sorted(raw_dir.glob(sid + '.*'))
    if not candidates:
        raise FileNotFoundError(f'no downloaded file for {sid}')
    path = candidates[0]
    if path.suffix == '.pdf':
        settings = dict(DEFAULTS, **DOCUMENT_SETTINGS.get(sid, {}))
        items = pdf_markdown(path, settings)
    elif path.suffix == '.html' and sid.startswith('ecfr-'):
        items = ecfr_markdown(path)
    elif path.suffix == '.html' and sid.startswith('ffiec-'):
        items = ffiec_markdown(path, DOCUMENT_SETTINGS.get(sid, {}))
    elif path.suffix == '.md':
        items = markdown_file(path)
    else:
        raise ValueError(f'no converter for {path.name}')
    for pattern, replacement in DOCUMENT_SETTINGS.get(sid, {}).get('heading_rewrites', []):
        items = [(level, re.sub(pattern, replacement, text) if level in ('##', '###') else text)
                 for level, text in items]
    return render(source, items)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--only', nargs='+', metavar='ID', help='limit to these source ids')
    args = parser.parse_args()
    catalog = json.loads(CATALOG.read_text(encoding='utf-8'))
    raw_dir = ROOT / catalog['raw_directory']
    sources = [s for s in catalog['sources']
               if s['language'] == 'en' and s.get('convert', True)
               and (not args.only or s['id'] in args.only)]
    failures = 0
    for source in sources:
        target_dir = OUTPUT if source['redistribution'] == 'public_domain' else LOCAL
        try:
            text = convert(source, raw_dir)
        except FileNotFoundError as error:
            print(f'MISSING {source["id"]}: {error}')
            continue
        except Exception as error:  # noqa: BLE001 - report and continue with the rest
            failures += 1
            print(f'FAILED  {source["id"]}: {type(error).__name__}: {error}')
            continue
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / f"{source['id']}.md"
        target.write_bytes(text.encode('utf-8'))  # LF line endings, no BOM
        sections = text.count('\n## ')
        print(f'OK      {source["id"]}: {sections} sections, {len(text.split()):,} words '
              f'-> {target.relative_to(ROOT).as_posix()}')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
