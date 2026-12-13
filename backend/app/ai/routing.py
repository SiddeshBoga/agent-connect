"""Local embedding and reranking adapters. The deterministic fallback is explicitly heuristic."""
import hashlib, math, re
import importlib.util
from functools import lru_cache
from app.core.config import settings

@lru_cache(maxsize=1)
def _models():
    try:
        from sentence_transformers import SentenceTransformer, CrossEncoder
        return SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2"), CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
    except Exception:
        return None, None

def embedding(text: str) -> list[float]:
    model, _ = _models()
    if model:
        return model.encode(text, normalize_embeddings=True).tolist()
    # Explicit dev fallback: deterministic token-vector approximation, not a transformer embedding.
    values = [0.0] * 384
    for token in re.findall(r"[a-z0-9]+", text.lower()):
        digest = hashlib.sha256(token.encode()).digest()
        index = int.from_bytes(digest[:4], "big") % 384
        values[index] += 1.0 if digest[4] & 1 else -1.0
    norm = math.sqrt(sum(x*x for x in values)) or 1
    return [x / norm for x in values]

def score_pair(post: str, interests: str) -> float:
    _, model = _models()
    if model:
        # MS MARCO rerankers expect (query, passage) and return unbounded logits.
        # Use the interest profile as the query and post as the passage, then map
        # the logit into [0, 1] so ROUTING_THRESHOLD has the same scale in both
        # transformer and development-fallback modes.
        logit = float(model.predict([(interests, post)])[0])
        logit = max(-30.0, min(30.0, logit))
        return 1.0 / (1.0 + math.exp(-logit))
    a = set(re.findall(r"[a-z0-9]+", post.lower())); b = set(re.findall(r"[a-z0-9]+", interests.lower()))
    return len(a & b) / max(1, min(len(a), len(b)))

def model_status() -> str:
    # Health and dashboard requests must never trigger model imports or downloads.
    # The embedding/reranker models load lazily when routing actually needs them.
    if _models.cache_info().currsize:
        model, reranker = _models()
        return "loaded" if model and reranker else "development-fallback"
    if importlib.util.find_spec("sentence_transformers") is None:
        return "development-fallback"
    return "available-not-loaded"
