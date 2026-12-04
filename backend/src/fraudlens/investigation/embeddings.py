"""Dense passage embeddings: a pinned Hugging Face model and a versioned vector index.

The index lives in the investigation SQLite store next to the corpus it was built
from: one float32 vector per passage, immutable, keyed by an index version that
covers the corpus and every setting that changes the stored vectors (model,
revision, dimensions, text template, sequence length, normalization). Search
settings such as the query prompt or candidate counts belong to the retrieval
configuration, not to the index.

Search is exact cosine similarity over the whole matrix. At this corpus size
(hundreds to tens of thousands of passages) that takes milliseconds and needs no
approximate-nearest-neighbour service; ``KnowledgeStore.embedding_index`` is the
boundary to replace if the corpus ever outgrows it.

The model runs locally through sentence-transformers (``embeddings`` dependency
group). It is downloaded once into the Hugging Face cache at the pinned revision
and loaded from that cache afterwards.
"""
import math
import string
import threading
import time

from fraudlens.investigation.models import digest

INDEX_FORMAT = 1
IDENTITY_KEYS = ('library', 'model', 'revision', 'dtype', 'dimensions', 'max_seq_length', 'normalize',
                 'document_template')
TEMPLATE_FIELDS = {'title', 'headings', 'text'}
_LOCK = threading.Lock()
_EMBEDDERS = {}


class EmbeddingUnavailable(ValueError):
    pass


def check_template(template):
    if not isinstance(template, str) or not template or len(template) > 200:
        raise EmbeddingUnavailable('Invalid document template')
    try:
        parts = [(name, spec, conversion) for _, name, spec, conversion in string.Formatter().parse(template)
                 if name is not None]
    except ValueError as exc:
        raise EmbeddingUnavailable('Invalid document template') from exc
    fields = {name for name, _, _ in parts}
    if any(spec or conversion for _, spec, conversion in parts):
        raise EmbeddingUnavailable('Invalid document template')
    if not fields or not fields <= TEMPLATE_FIELDS or 'text' not in fields:
        raise EmbeddingUnavailable('Invalid document template')


def identity(dense):
    return {key: dense[key] for key in IDENTITY_KEYS}


def index_version(corpus_version, dense):
    return digest({'format': INDEX_FORMAT, 'corpus_version': corpus_version, 'embedding': identity(dense)})


def document_text(passage, context, template):
    """Text that is embedded for a passage: title and heading path give it context."""
    headings = (context or {}).get('heading_path') or [passage['section']]
    return template.format(title=passage['document']['title'], headings=' > '.join(headings),
                           text=passage['text'])


class SentenceTransformerEmbedder:
    """A pinned sentence-transformers model on CPU (or GPU when torch finds one)."""

    def __init__(self, dense):
        import torch
        from sentence_transformers import SentenceTransformer
        self.dense = dense
        options = dict(revision=dense['revision'], model_kwargs={'dtype': getattr(torch, dense['dtype'])})
        try:  # use the cached pinned revision without contacting the Hub
            self.model = SentenceTransformer(dense['model'], local_files_only=True, **options)
        except OSError:
            self.model = SentenceTransformer(dense['model'], **options)
        self.model.max_seq_length = dense['max_seq_length']

    def _encode(self, texts, prompt=None):
        vectors = self.model.encode(list(texts), prompt=prompt, batch_size=8,
                                    normalize_embeddings=self.dense['normalize'],
                                    convert_to_numpy=True, show_progress_bar=False)
        return [[float(v) for v in row] for row in vectors]

    def embed_documents(self, texts):
        return self._encode(texts)

    def embed_query(self, text):
        return self._encode([text], prompt=self.dense['query_prompt'])[0]


def load_embedder(dense):
    """Return the process-wide embedder for this model (loaded on first use)."""
    if dense['library'] != 'sentence-transformers':
        raise EmbeddingUnavailable('Unsupported embedding library')
    key = digest(identity(dense) | {'query_prompt': dense['query_prompt']})
    with _LOCK:
        if key not in _EMBEDDERS:
            try:
                _EMBEDDERS[key] = SentenceTransformerEmbedder(dense)
            except ImportError as exc:
                raise EmbeddingUnavailable(
                    'Embedding model unavailable: install the embeddings dependency group') from exc
        return _EMBEDDERS[key]


def checked_vector(values, dense):
    if len(values) != dense['dimensions'] or not all(isinstance(v, float) and math.isfinite(v)
                                                    for v in values):
        raise EmbeddingUnavailable('Embedding has the wrong shape or a non-finite value')
    if dense['normalize'] and abs(math.fsum(v * v for v in values) - 1) > 1e-3:
        raise EmbeddingUnavailable('Embedding is not normalized')
    return values


def embed_query(dense, query):
    embedder = load_embedder(dense)
    with _LOCK:  # one forward pass at a time per process
        return checked_vector([float(v) for v in embedder.embed_query(query)], dense)


def build_index(store, corpus_version, dense, batch=64):
    """Embed every passage of the corpus once; an existing index is reused."""
    check_template(dense['document_template'])
    version = index_version(corpus_version, dense)
    if store.has_embedding_index(version):
        return version
    corpus = store.corpus(corpus_version)
    passages, context = corpus['passages'], corpus.get('passage_context', {})
    texts = [document_text(p, context.get(p['passage_id']), dense['document_template']) for p in passages]
    embedder = load_embedder(dense)
    started, vectors = time.monotonic(), []
    for start in range(0, len(texts), batch):
        with _LOCK:
            rows = embedder.embed_documents(texts[start:start + batch])
        vectors.extend(checked_vector([float(v) for v in row], dense) for row in rows)
    if len(vectors) != len(passages):
        raise EmbeddingUnavailable('Embedding count does not match the corpus')
    meta = dict(format=INDEX_FORMAT, corpus_version=corpus_version, embedding=identity(dense),
                count=len(vectors), seconds=round(time.monotonic() - started, 1))
    store.save_embedding_index(version, meta, [p['passage_id'] for p in passages], vectors)
    return version
