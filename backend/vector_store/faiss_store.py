"""
FAISS-based vector store (drop-in replacement for ChromaDB).
Uses IndexFlatIP (inner-product = cosine on L2-normalised vectors).
Persisted as:
  <persist_dir>/incidents.index   - FAISS binary index
  <persist_dir>/incidents_meta.json - parallel list of metadata dicts
"""
import os
import json
import logging
import numpy as np
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

# Lazy import so tests don't crash when faiss isn't installed yet
_faiss = None

def _get_faiss():
    global _faiss
    if _faiss is None:
        import faiss
        _faiss = faiss
    return _faiss


# ── Paths ─────────────────────────────────────────────────────────────────────

def _index_path(persist_dir: str) -> str:
    return os.path.join(persist_dir, "incidents.index")

def _meta_path(persist_dir: str) -> str:
    return os.path.join(persist_dir, "incidents_meta.json")


# ── Load / Save ───────────────────────────────────────────────────────────────

def _load_store(persist_dir: str):
    """Return (faiss_index, metadata_list). Creates empty store if not found."""
    faiss = _get_faiss()
    os.makedirs(persist_dir, exist_ok=True)
    idx_path = _index_path(persist_dir)
    meta_path = _meta_path(persist_dir)

    if os.path.exists(idx_path) and os.path.exists(meta_path):
        index = faiss.read_index(idx_path)
        with open(meta_path, "r", encoding="utf-8") as f:
            metadata = json.load(f)
        logger.info(f"FAISS store loaded: {index.ntotal} incidents")
    else:
        # 384 = MiniLM-L6-v2 embedding dim; use inner product (cosine on normalised)
        index = faiss.IndexFlatIP(384)
        metadata = []
        logger.info("FAISS store initialised (empty)")
    return index, metadata


def _save_store(index, metadata: list, persist_dir: str):
    faiss = _get_faiss()
    os.makedirs(persist_dir, exist_ok=True)
    faiss.write_index(index, _index_path(persist_dir))
    with open(_meta_path(persist_dir), "w", encoding="utf-8") as f:
        json.dump(metadata, f)


# ── Public API ────────────────────────────────────────────────────────────────

def add_incident_to_store(
    incident_id: str,
    embedding: np.ndarray,
    metadata: Dict[str, Any],
    persist_dir: str = "./faiss_db",
):
    """Add one incident embedding + metadata to the store."""
    index, meta_list = _load_store(persist_dir)

    vec = embedding.astype(np.float32).reshape(1, -1)
    # L2-normalise so inner product == cosine similarity
    faiss = _get_faiss()
    faiss.normalize_L2(vec)

    index.add(vec)
    meta_list.append({"id": incident_id, **{k: str(v) for k, v in metadata.items()}})
    _save_store(index, meta_list, persist_dir)
    logger.info(f"Added incident {incident_id} → store now has {index.ntotal} items")


def search_similar_incidents(
    query_embedding: np.ndarray,
    top_k: int = 5,
    persist_dir: str = "./faiss_db",
) -> List[Dict[str, Any]]:
    """Return top-K most similar past incidents."""
    index, meta_list = _load_store(persist_dir)
    if index.ntotal == 0:
        logger.info("FAISS store is empty — no historical incidents")
        return []

    faiss = _get_faiss()
    vec = query_embedding.astype(np.float32).reshape(1, -1)
    faiss.normalize_L2(vec)

    k = min(top_k, index.ntotal)
    scores, indices = index.search(vec, k)

    results = []
    for rank in range(k):
        idx = int(indices[0][rank])
        if idx < 0 or idx >= len(meta_list):
            continue
        results.append({
            "incident_id": meta_list[idx].get("id", str(idx)),
            "similarity": round(float(scores[0][rank]), 4),
            "metadata": {k: v for k, v in meta_list[idx].items() if k != "id"},
        })
    logger.info(f"FAISS search returned {len(results)} similar incidents")
    return results


def add_log_embeddings_batch(
    ids: List[str],
    embeddings: np.ndarray,
    metadatas: List[Dict],
    persist_dir: str = "./faiss_db",
    collection_name: str = "log_entries",
):
    """Store a batch of log embeddings (for future per-log search)."""
    # Use a separate index file per collection
    log_persist = os.path.join(persist_dir, collection_name)
    os.makedirs(log_persist, exist_ok=True)

    faiss = _get_faiss()
    idx_path = os.path.join(log_persist, "logs.index")
    meta_path = os.path.join(log_persist, "logs_meta.json")

    if os.path.exists(idx_path) and os.path.exists(meta_path):
        index = faiss.read_index(idx_path)
        with open(meta_path, "r", encoding="utf-8") as f:
            meta_list = json.load(f)
    else:
        dim = embeddings.shape[1] if embeddings.ndim == 2 else 384
        index = faiss.IndexFlatIP(dim)
        meta_list = []

    vecs = embeddings.astype(np.float32)
    faiss.normalize_L2(vecs)
    index.add(vecs)
    meta_list.extend([{"id": ids[i], **{k: str(v) for k, v in metadatas[i].items()}} for i in range(len(ids))])

    faiss.write_index(index, idx_path)
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta_list, f)
    logger.info(f"Added {len(ids)} log embeddings to '{collection_name}' index")
