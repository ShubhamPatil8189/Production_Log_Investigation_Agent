import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer
from typing import List, Tuple
import logging
import os

logger = logging.getLogger(__name__)

# Global model cache
_model: SentenceTransformer = None


def get_model(model_name: str = "all-MiniLM-L6-v2") -> SentenceTransformer:
    """Load embedding model once and cache it."""
    global _model
    if _model is None:
        logger.info(f"Loading embedding model: {model_name}")
        # Cache to local dir for offline use
        cache_dir = os.path.join(os.path.dirname(__file__), ".model_cache")
        os.makedirs(cache_dir, exist_ok=True)
        _model = SentenceTransformer(model_name, cache_folder=cache_dir)
        logger.info("Embedding model loaded")
    return _model


def embed_messages(
    messages: List[str],
    model_name: str = "all-MiniLM-L6-v2",
    batch_size: int = 64,
    show_progress: bool = False
) -> np.ndarray:
    """
    Encode a list of log messages into dense embedding vectors.
    Returns array of shape (N, embedding_dim).
    """
    model = get_model(model_name)
    if not messages:
        return np.array([])

    # Truncate very long messages
    truncated = [m[:512] for m in messages]

    embeddings = model.encode(
        truncated,
        batch_size=batch_size,
        show_progress_bar=show_progress,
        normalize_embeddings=True,
        convert_to_numpy=True
    )
    logger.info(f"Encoded {len(messages)} messages → shape {embeddings.shape}")
    return embeddings


def embed_dataframe(
    df: pd.DataFrame,
    text_col: str = "message",
    model_name: str = "all-MiniLM-L6-v2"
) -> Tuple[pd.DataFrame, np.ndarray]:
    """
    Embed log messages in a DataFrame. Returns (df, embeddings).
    """
    messages = df[text_col].fillna("").tolist()
    embeddings = embed_messages(messages, model_name=model_name)
    return df, embeddings


def cosine_similarity_matrix(embeddings: np.ndarray) -> np.ndarray:
    """Compute pairwise cosine similarity (embeddings must be L2-normalized)."""
    return np.dot(embeddings, embeddings.T)


def find_similar(
    query_embedding: np.ndarray,
    corpus_embeddings: np.ndarray,
    top_k: int = 5
) -> List[Tuple[int, float]]:
    """
    Find top-K similar embeddings by cosine similarity.
    Returns list of (index, score) sorted descending.
    """
    if corpus_embeddings.ndim == 1:
        corpus_embeddings = corpus_embeddings.reshape(1, -1)
    query = query_embedding.reshape(1, -1)
    sims = np.dot(query, corpus_embeddings.T).flatten()
    top_indices = np.argsort(sims)[::-1][:top_k]
    return [(int(i), float(sims[i])) for i in top_indices]
