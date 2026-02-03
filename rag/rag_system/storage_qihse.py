#!/usr/bin/env python3
"""
QIHSE Vector Storage Backend Adapter

Provides a vector backend implementation using `ai.vector_db`, which prefers
QIHSE when available and falls back to other local stores if QIHSE libraries
are not present.

This adapter implements the `AbstractVectorBackend` interface used by the
RAG storage orchestrator.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from storage_abstraction import (
    AbstractVectorBackend,
    ContentType,
    SearchResult,
    StorageHandle,
    StorageStats,
    StorageTier,
    StorageType,
)

# Ensure repository root is importable when running as a script
_REPO_ROOT = Path(__file__).resolve().parents[4]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ai.vector_db.client import VectorDBClient
from ai.vector_db.embeddings import EmbeddingProvider

logger = logging.getLogger(__name__)


def _stable_id(content_type: ContentType, text: str, metadata: Optional[Dict[str, Any]]) -> str:
    payload = {
        "content_type": content_type.value,
        "text": text,
        "metadata": metadata or {},
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


class QIHSEStorageBackend(AbstractVectorBackend):
    """
    Vector backend adapter powered by `ai.vector_db` (QIHSE preferred).

    Stores:
    - vectors (provided by caller) plus text + metadata
    - metadata-driven filtering via post-processing (store backends may not support native filters)
    """

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.storage_type = StorageType.VECTOR

        # Optional embedder configuration for hybrid_search keyword+vector combination
        model_name = config.get("embedding_model") or config.get("model_name") or "all-MiniLM-L6-v2"
        dim = int(config.get("embedding_dim") or config.get("dim") or 384)
        self._embedder = EmbeddingProvider(model_name=model_name, dim=dim)

        # Vector store client (QIHSE preferred by ai.vector_db)
        self.client: Optional[VectorDBClient] = None

        # Performance tracking
        self._search_times: List[float] = []
        self._max_search_history = 1000

    def connect(self) -> bool:
        try:
            self.client = VectorDBClient(embedder=self._embedder)
            logger.info("QIHSE vector backend initialized (backend=%s)", getattr(self.client.backend, "value", self.client.backend))
            return True
        except Exception as e:
            logger.error("Failed to initialize QIHSE vector backend: %s", e)
            self.client = None
            return False

    def disconnect(self) -> bool:
        self.client = None
        return True

    def store_embedding(
        self,
        text: str,
        embedding: List[float],
        content_type: ContentType,
        metadata: Optional[Dict] = None,
    ) -> StorageHandle:
        if not self.client:
            raise RuntimeError("Vector backend not connected")

        _id = _stable_id(content_type, text, metadata)
        meta = dict(metadata or {})
        meta["content_type"] = content_type.value
        meta["timestamp_unix"] = int(meta.get("timestamp_unix") or time.time())

        self.client.upsert_embeddings([(_id, embedding, text, meta)])

        handle = StorageHandle(
            storage_type=self.storage_type,
            storage_id=_id,
            content_type=content_type,
            tier=StorageTier.WARM,
            metadata=meta,
        )
        return handle

    def vector_search(
        self,
        query_embedding: List[float],
        content_type: Optional[ContentType] = None,
        filters: Optional[Dict] = None,
        limit: int = 10,
    ) -> List[SearchResult]:
        if not self.client:
            return []

        start = time.time()
        # Oversample for post-filtering
        raw = self.client.search(query_embedding=query_embedding, top_k=max(limit * 25, limit))
        elapsed_ms = (time.time() - start) * 1000
        self._search_times.append(elapsed_ms)
        if len(self._search_times) > self._max_search_history:
            self._search_times.pop(0)

        results: List[SearchResult] = []
        for r in raw:
            meta = r.metadata or {}

            if content_type and meta.get("content_type") != content_type.value:
                continue

            if filters and not self._match_filters(meta, filters):
                continue

            handle = StorageHandle(
                storage_type=self.storage_type,
                storage_id=r.id,
                content_type=content_type or ContentType.EMBEDDING,
                tier=StorageTier.WARM,
                metadata=meta,
            )
            results.append(SearchResult(handle=handle, score=float(r.score), content=r.text, metadata=meta))
            if len(results) >= limit:
                break

        return results

    def hybrid_search(
        self,
        query_text: str,
        query_embedding: List[float],
        content_type: Optional[ContentType] = None,
        alpha: float = 0.5,
        limit: int = 10,
    ) -> List[SearchResult]:
        """
        Hybrid search combining vector similarity with keyword presence.

        Keyword score:
        - 1.0 if query_text is a substring of stored text (case-insensitive)
        - 0.0 otherwise
        """
        vector_results = self.vector_search(query_embedding, content_type=content_type, limit=max(limit * 10, limit))

        q = query_text.lower().strip()
        reranked: List[Tuple[float, SearchResult]] = []
        for r in vector_results:
            text = (r.content or "")
            keyword_score = 1.0 if q and q in text.lower() else 0.0
            combined = (alpha * float(r.score)) + ((1.0 - alpha) * keyword_score)
            reranked.append((combined, r))

        reranked.sort(key=lambda x: x[0], reverse=True)
        return [r for _, r in reranked[:limit]]

    def get_stats(self) -> StorageStats:
        avg_ms = sum(self._search_times) / len(self._search_times) if self._search_times else 0.0

        total_items = 0
        total_size_bytes = 0
        custom: Dict[str, Any] = {
            "avg_search_time_ms": avg_ms,
        }
        
        if self.client and hasattr(self.client.store, "get_statistics"):
            try:
                backend_stats = self.client.store.get_statistics()  # type: ignore[attr-defined]
                custom["backend_stats"] = backend_stats
                # Extract actual item count from backend stats
                if isinstance(backend_stats, dict):
                    total_items = backend_stats.get("total_vectors", 0)
                    # Estimate size: vectors * dimension * 4 bytes (float32)
                    if total_items > 0 and hasattr(self.client.store, "_vectors"):
                        try:
                            # Try to get actual vector count and dimension
                            vectors = getattr(self.client.store, "_vectors", {})
                            if vectors:
                                sample_vec = next(iter(vectors.values()))
                                dim = len(sample_vec) if hasattr(sample_vec, "__len__") else 0
                                total_size_bytes = total_items * dim * 4  # float32 = 4 bytes
                        except Exception:
                            pass
            except Exception as e:
                custom["backend_stats_error"] = str(e)

        return StorageStats(
            storage_type=self.storage_type,
            total_items=total_items,
            total_size_bytes=total_size_bytes,
            avg_access_time_ms=avg_ms,
            health_status="healthy" if self.client else "error",
            custom_metrics=custom,
        )

    def health_check(self) -> Tuple[bool, str]:
        if not self.client:
            return (False, "Vector backend not connected")
        return (True, f"Vector backend connected ({getattr(self.client.backend, 'value', self.client.backend)})")

    @staticmethod
    def _match_filters(meta: Dict[str, Any], filters: Dict[str, Any]) -> bool:
        for k, v in filters.items():
            if meta.get(k) != v:
                return False
        return True

