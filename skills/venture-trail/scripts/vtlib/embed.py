"""Turn texts into vectors, for search by meaning. Optional: without a provider everything else works as before.

Two providers run on this computer with a package you install yourself, two ask a server. Nothing is chosen for
you: a person names a provider in a command or in VENTURETRAIL_EMBED, for example `model2vec` or `ollama:nomic-embed-text`.
"""
import hashlib
import importlib.util
import json
import math
import os
from urllib.parse import urlsplit

from .values import require

DEFAULTS = dict(model2vec="minishlab/potion-base-32M", fastembed="BAAI/bge-small-en-v1.5", ollama="nomic-embed-text", openai="text-embedding-3-small")
LOCAL = ("model2vec", "fastembed")
BATCH = 64
_loaded = {}


def _unit(vector):
    size = math.sqrt(sum(x*x for x in vector))
    return [x/size for x in vector] if size else [0.0]*len(vector)


def _model2vec(texts, model):
    if model not in _loaded:
        from model2vec import StaticModel  # pylint: disable=import-outside-toplevel,import-error
        _loaded[model] = StaticModel.from_pretrained(model)
    return [list(map(float, v)) for v in _loaded[model].encode(texts)]


def _fastembed(texts, model):
    if model not in _loaded:
        from fastembed import TextEmbedding  # pylint: disable=import-outside-toplevel,import-error
        _loaded[model] = TextEmbedding(model)
    return [list(map(float, v)) for v in _loaded[model].embed(texts)]


def _ollama(texts, model):
    from .runners import _post  # pylint: disable=import-outside-toplevel
    base = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
    return _post((base if "://" in base else "http://"+base)+"/api/embed", dict(model=model, input=texts), {}, 120)["embeddings"]


def _openai(texts, model):
    from .runners import _key, _post  # pylint: disable=import-outside-toplevel
    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    here = urlsplit(base).hostname in ("localhost", "127.0.0.1", "::1")
    headers = {} if here and not os.environ.get("OPENAI_API_KEY") else {"Authorization": "Bearer "+_key("OPENAI_API_KEY")}
    return [r["embedding"] for r in sorted(_post(base+"/embeddings", dict(model=model, input=texts), headers, 120)["data"], key=lambda r: r["index"])]


ASK = dict(model2vec=_model2vec, fastembed=_fastembed, ollama=_ollama, openai=_openai)


def chosen(name=None):
    """The provider and model a person named, as (provider, model), or None when they named none."""
    name = name or os.environ.get("VENTURETRAIL_EMBED", "").strip()
    if not name or name == "off":
        return None
    provider, _, model = name.partition(":")
    require(provider in ASK, f"No embedding provider {provider!r}. Use one of: {', '.join(ASK)}")
    require(provider not in LOCAL or importlib.util.find_spec(provider), f"{provider} is not installed. Run: python3 -m pip install {provider}")
    return provider, model or DEFAULTS[provider]


def goes_to(choice):
    """Where the texts would be sent, in words."""
    if choice[0] in LOCAL:
        return "nowhere: it runs on this computer (the model itself is downloaded once)"
    given = os.environ.get(dict(ollama="OLLAMA_HOST", openai="OPENAI_BASE_URL")[choice[0]], "")
    host = urlsplit(given if "://" in given else "http://"+given).hostname if given else None
    return host or dict(ollama="Ollama on this computer", openai="api.openai.com")[choice[0]]


def key_of(choice, text):
    """A stable name for one text under one model, so its vector can be kept and reused."""
    return hashlib.sha256(json.dumps([*choice, text], ensure_ascii=False).encode()).hexdigest()


def vectors(texts, choice, kept=None, ask=None):
    """Unit vectors for texts, in order. `kept` is a dict-like store of earlier vectors by key_of. Only new texts are sent."""
    kept = {} if kept is None else kept
    keys = [key_of(choice, t) for t in texts]
    todo = list({k: t for k, t in zip(keys, texts) if k not in kept}.items())
    for start in range(0, len(todo), BATCH):
        part = todo[start:start+BATCH]
        got = (ask or ASK[choice[0]])([t for _, t in part], choice[1])
        require(isinstance(got, list) and len(got) == len(part) and len({len(v) for v in got}) == 1 and got[0], "The embedding provider returned an unusable answer")
        for (key, _), vector in zip(part, got):
            kept[key] = _unit(vector)
    return [kept[k] for k in keys]


def near(one, other):
    """Cosine similarity of two unit vectors."""
    return sum(a*b for a, b in zip(one, other))
