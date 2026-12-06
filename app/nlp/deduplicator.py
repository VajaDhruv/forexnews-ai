import hashlib
import re
from datetime import datetime


STOPWORDS = {
    "the", "a", "an", "and", "or", "in", "on", "at", "to", "for", "of", "with",
    "by", "from", "as", "is", "are", "was", "were", "be", "this", "that", "after",
}


def compute_content_hash(title: str, published_at: datetime) -> str:
    """Create deterministic hash for exact deduplication (normalized title + date bucket)."""
    norm = re.sub(r"[^a-z0-9 ]", "", title.lower()).strip()
    norm = re.sub(r"\s+", " ", norm)
    date_bucket = published_at.strftime("%Y-%m-%d")
    return hashlib.sha256(f"{norm}|{date_bucket}".encode("utf-8")).hexdigest()


def tokenize(text: str) -> set[str]:
    words = set(re.findall(r"[a-z0-9]{2,}", text.lower()))
    return words - STOPWORDS


def jaccard_similarity(text_a: str, text_b: str) -> float:
    ta, tb = tokenize(text_a), tokenize(text_b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def assign_cluster_and_duplicate_flag(
    title: str,
    recent_articles: list[tuple[int, str, str | None]],
    similarity_threshold: float = 0.65,
) -> tuple[str, bool]:
    """
    Compare against recent articles [(id, title, cluster_id), ...].
    Returns (cluster_id, is_duplicate).
    """
    best_sim = 0.0
    best_cluster: str | None = None

    for art_id, other_title, other_cluster in recent_articles:
        sim = jaccard_similarity(title, other_title)
        if sim > best_sim:
            best_sim = sim
            best_cluster = other_cluster or f"CL-{art_id}"

    if best_sim >= 0.85 and best_cluster:
        return best_cluster, True
    if best_sim >= similarity_threshold and best_cluster:
        return best_cluster, False

    digest = hashlib.md5(title.lower().encode("utf-8")).hexdigest()[:10]
    return f"CL-{digest}", False
