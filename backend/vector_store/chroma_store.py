import chromadb
from chromadb.config import Settings
import numpy as np
from typing import List, Dict, Any, Optional
import logging
import os

logger = logging.getLogger(__name__)

_client: chromadb.Client = None
_collection = None
COLLECTION_NAME = "log_incidents"


def get_client(persist_dir: str = "./chroma_db") -> chromadb.Client:
    global _client
    if _client is None:
        os.makedirs(persist_dir, exist_ok=True)
        _client = chromadb.PersistentClient(
            path=persist_dir,
            settings=Settings(anonymized_telemetry=False)
        )
        logger.info(f"ChromaDB initialized at: {persist_dir}")
    return _client


def get_collection(persist_dir: str = "./chroma_db"):
    global _collection
    if _collection is None:
        client = get_client(persist_dir)
        _collection = client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"}
        )
        logger.info(f"ChromaDB collection '{COLLECTION_NAME}' ready ({_collection.count()} items)")
    return _collection


def add_incident_to_store(
    incident_id: str,
    embedding: np.ndarray,
    metadata: Dict[str, Any],
    persist_dir: str = "./chroma_db"
):
    """Store an incident embedding in ChromaDB for future similarity search."""
    collection = get_collection(persist_dir)
    collection.add(
        ids=[incident_id],
        embeddings=[embedding.tolist()],
        metadatas=[{k: str(v) if not isinstance(v, (str, int, float, bool)) else v
                    for k, v in metadata.items()}],
    )
    logger.info(f"Added incident {incident_id} to vector store")


def search_similar_incidents(
    query_embedding: np.ndarray,
    top_k: int = 5,
    persist_dir: str = "./chroma_db"
) -> List[Dict[str, Any]]:
    """
    Find top-K historically similar incidents by embedding similarity.
    Returns list of {id, score, metadata} dicts.
    """
    collection = get_collection(persist_dir)
    count = collection.count()
    if count == 0:
        logger.info("Vector store is empty — no historical incidents to compare")
        return []

    actual_k = min(top_k, count)
    results = collection.query(
        query_embeddings=[query_embedding.tolist()],
        n_results=actual_k,
        include=["distances", "metadatas"]
    )

    similar = []
    ids = results.get("ids", [[]])[0]
    distances = results.get("distances", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]

    for i, inc_id in enumerate(ids):
        similarity = 1.0 - distances[i]  # ChromaDB cosine distance → similarity
        similar.append({
            "incident_id": inc_id,
            "similarity": round(float(similarity), 4),
            "metadata": metadatas[i] if metadatas else {},
        })

    logger.info(f"Found {len(similar)} similar past incidents")
    return similar


def add_log_embeddings_batch(
    ids: List[str],
    embeddings: np.ndarray,
    metadatas: List[Dict],
    persist_dir: str = "./chroma_db",
    collection_name: str = "log_entries"
):
    """Store individual log embeddings for detailed search."""
    client = get_client(persist_dir)
    coll = client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"}
    )
    # Batch in chunks of 500
    chunk_size = 500
    for i in range(0, len(ids), chunk_size):
        chunk_ids = ids[i:i+chunk_size]
        chunk_embs = embeddings[i:i+chunk_size].tolist()
        chunk_meta = [{k: str(v) if not isinstance(v, (str, int, float, bool)) else v
                       for k, v in m.items()} for m in metadatas[i:i+chunk_size]]
        coll.add(ids=chunk_ids, embeddings=chunk_embs, metadatas=chunk_meta)
    logger.info(f"Added {len(ids)} log embeddings to '{collection_name}'")
