"""Chunker v2: heading-aware passages that are exact substrings of a reviewed section.

A ``## `` section (selected in the manifest) is cut into passages of roughly
``target_characters``. Blank-line blocks are the packing units; a block longer
than ``maximum_characters`` is split into pieces of at most ``target_characters``
at line breaks, then sentence ends, then whitespace. A ``###``..``######`` heading starts a new passage once the current
one has ``minimum_characters``, so a passage usually covers one subsection, and a
heading is never left at the end of a passage. Passage text is always an exact,
whitespace-trimmed slice of the section, so verbatim quotes stay checkable.
"""
import re

CHUNKER_V2 = {
    'version': 2,
    'normalization': 'CRLF-to-LF; no trim; reject BOM/bare CR',
    'section_boundaries': True,
    'subsection_boundaries': '###-###### headings start a passage once it has minimum_characters',
    'split_order': ['blank line', 'line break', 'sentence end', 'whitespace'],
    'target_characters': 1000,
    'minimum_characters': 300,
    'maximum_characters': 1600,
    'overlap_characters': 0,
    'maximum_passages': 5000,
}

PASSAGE_CEILING = 2400  # Passage.text maxLength in the wire contract
HEADING = re.compile(r'#{3,6} +(\S.*)')
BLOCK = re.compile(r'(?:[^\n]*\S[^\n]*(?:\n|\Z))+')
LINE = re.compile(r'[^\n]*\S[^\n]*')
SENTENCE_END = re.compile(r'[.!?;:]["”’)\]]*(?=\s)')


def _check(chunker):
    sizes = [chunker.get(key) for key in ('minimum_characters', 'target_characters', 'maximum_characters')]
    if (chunker.get('version') != 2 or any(type(size) is not int for size in sizes)
            or not 0 < sizes[0] <= sizes[1] <= sizes[2] <= PASSAGE_CEILING
            or chunker.get('overlap_characters') != 0):
        raise ValueError('Invalid chunker configuration')


def _trimmed(text, start, end):
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def _split_long(text, start, end, maximum):
    """Split [start, end) into pieces of at most ``maximum`` characters."""
    if end - start <= maximum:
        return [(start, end)]
    lines = [(start + m.start(), start + m.end()) for m in LINE.finditer(text[start:end])]
    if len(lines) > 1:
        return [piece for line in lines for piece in _split_long(text, *_trimmed(text, *line), maximum)]
    pieces, cursor = [], start
    while end - cursor > maximum:
        window = text[cursor:cursor + maximum + 1]
        cut = max((m.end() for m in SENTENCE_END.finditer(window) if m.end() <= maximum), default=0)
        if cut < maximum // 3:  # no usable sentence end: cut at the last whitespace
            cut = max(window.rfind(' ', 0, maximum + 1), window.rfind('\n', 0, maximum + 1))
            if cut < maximum // 3:
                cut = maximum
        piece = _trimmed(text, cursor, cursor + cut)
        if piece[1] > piece[0]:
            pieces.append(piece)
        cursor = _trimmed(text, cursor + cut, end)[0]
    if cursor < end:
        pieces.append((cursor, end))
    return pieces


def _units(text, target, maximum):
    units = []
    for match in BLOCK.finditer(text):
        start, end = _trimmed(text, match.start(), match.end())
        if start == end:
            continue
        pieces = [(start, end)] if end - start <= maximum else _split_long(text, start, end, target)
        for piece in pieces:
            first_line = text[piece[0]:piece[1]].split('\n', 1)[0]
            heading = HEADING.fullmatch(first_line.strip())
            if heading and '\n' in text[piece[0]:piece[1]]:
                # "### Heading\nbody" without a blank line: keep the heading as its own unit.
                cut = piece[0] + len(first_line)
                units.append(dict(start=piece[0], end=cut, heading=heading.group(1).strip()))
                rest = _trimmed(text, cut, piece[1])
                if rest[1] > rest[0]:
                    units.append(dict(start=rest[0], end=rest[1], heading=None))
            else:
                units.append(dict(start=piece[0], end=piece[1],
                                  heading=heading.group(1).strip() if heading else None))
    return units


def chunk_section(text, chunker=CHUNKER_V2):
    """Return passages ``{start, end, text, subsection}`` for one section body."""
    _check(chunker)
    minimum, target, maximum = (chunker['minimum_characters'], chunker['target_characters'],
                                chunker['maximum_characters'])
    groups, current = [], []

    def size(units):
        return units[-1]['end'] - units[0]['start'] if units else 0

    units = _units(text, target, maximum)
    for unit in units:
        if current:
            headings_only = all(u['heading'] for u in current)
            grown = unit['end'] - current[0]['start']
            if headings_only:
                close = grown > maximum  # only with an extremely long heading
            elif unit['heading']:
                close = size(current) >= minimum or grown > maximum
            else:
                close = grown > maximum or (grown > target and size(current) >= minimum)
            if close:
                carried = []
                while current and current[-1]['heading'] and not headings_only:
                    carried.insert(0, current.pop())  # never end a passage on a heading
                if current:
                    groups.append(current)
                current = carried
        current.append(unit)
    if current:
        groups.append(current)
    if len(groups) > 1 and size(groups[-1]) < minimum \
            and groups[-1][-1]['end'] - groups[-2][0]['start'] <= maximum:
        groups[-2:] = [groups[-2] + groups[-1]]

    headings = [u for u in units if u['heading']]
    passages = []
    for group in groups:
        start, end = group[0]['start'], group[-1]['end']
        active = [h['heading'] for h in headings if h['start'] <= start]
        passages.append(dict(start=start, end=end, text=text[start:end],
                             subsection=active[-1] if active else None))
    return passages
