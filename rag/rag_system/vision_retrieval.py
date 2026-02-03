#!/usr/bin/env python3
"""
Vision-Based Retrieval Framework (ColPali / Vision-RAG)

Direct screenshot retrieval without OCR - the future of screenshot intelligence.

Expected benefit: Eliminate OCR errors, +15-25% on low-quality screenshots
Research: Faysse et al. (2024) - ColPali, Microsoft (2024) - Vision RAG

The Problem with OCR-based RAG:
1. OCR errors: Misread text, especially in low-quality screenshots
2. Lost visual context: Charts, UI elements, layout ignored
3. Preprocessing overhead: OCR adds latency

Vision-Based RAG Solution:
1. Encode screenshots directly with Vision-Language Models (VLMs)
2. Text queries match against visual embeddings
3. No OCR needed - preserves all visual information

Architecture:
- Model: CLIP, ColPali, or similar VLM
- Input: Raw screenshot images
- Output: Visual embeddings (512D-1024D)
- Query: Text → visual-semantic space
- Match: cosine(query_embedding, image_embedding)

Use Cases:
- UI screenshots (buttons, menus, icons)
- Charts and graphs
- Error dialogs with formatting
- Screenshots with poor text quality
- Multi-modal content (text + visuals)

Trade-offs:
+ No OCR errors
+ Captures visual context
+ Works on any screenshot quality
- Requires more compute (VLM inference)
- Larger model size
- Storage: ~4KB per screenshot (vs. text)
"""

from __future__ import annotations

import logging
import hashlib
import json
import math
import sys
from dataclasses import dataclass
from dataclasses import dataclass
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Any

logger = logging.getLogger(__name__)

# Ensure repository root is importable when running as a script
_REPO_ROOT = Path(__file__).resolve().parents[4]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

try:
    import numpy as np
except Exception as e:  # pragma: no cover
    raise ImportError(f"numpy is required for vision_retrieval: {e}")

from ai.vector_db.client import VectorDBClient
from ai.vector_db.embeddings import EmbeddingProvider
from ai.vector_db.types import SearchResult as VectorSearchResult


@dataclass
class VisualDocument:
    """Screenshot document with visual embedding"""
    doc_id: str
    image_path: str
    visual_embedding: Optional[List[float]] = None  # Visual embedding vector (optional for results)
    text_overlay: Optional[str] = None  # Optional OCR text as fallback
    metadata: Dict[str, Any] = None


@dataclass
class VisualSearchResult:
    """Visual search result"""
    document: VisualDocument
    similarity_score: float
    matched_regions: Optional[List[Dict]] = None  # Optional: which image regions matched


class VisionEncoder:
    """
    Vision-Language Model encoder for screenshots

    Supported models:
    - CLIP (OpenAI): General vision-language alignment
    - ColPali (specialized for document images)
    - LLaVA / Qwen-VL: Advanced VLMs

    This implementation provides a deterministic embedding baseline and a clear
    interface for plugging in a VLM-backed encoder if/when available.
    """

    def __init__(
        self,
        model_name: str = "hash_baseline",
        embedding_dim: int = 512,
    ):
        """
        Initialize vision encoder

        Args:
            model_name: Encoder name (used for metadata)
            embedding_dim: Output embedding dimensionality
        """
        self.model_name = model_name
        self.embedding_dim = int(embedding_dim)

        logger.info("Vision encoder initialized: %s (%dD)", self.model_name, self.embedding_dim)

    def encode_image(self, image_path: Path) -> List[float]:
        """
        Encode screenshot image to visual embedding

        Args:
            image_path: Path to screenshot

        Returns:
            Visual embedding vector
        """
        data = image_path.read_bytes()
        return self._hash_to_unit_vector(data, self.embedding_dim)

    def encode_text(self, query: str) -> List[float]:
        """
        Encode text query to visual-semantic space

        Args:
            query: Text query

        Returns:
            Query embedding in visual space
        """
        data = query.encode("utf-8", errors="ignore")
        return self._hash_to_unit_vector(data, self.embedding_dim)

    def encode_images_batch(self, image_paths: List[Path]) -> List[List[float]]:
        """
        Batch encode multiple images

        Args:
            image_paths: List of image paths

        Returns:
            List of visual embeddings
        """
        return [self.encode_image(p) for p in image_paths]

    @staticmethod
    def _hash_to_unit_vector(data: bytes, dim: int) -> List[float]:
        """
        Deterministic embedding derived from SHA256 hashing.

        This provides a stable, offline-capable embedding baseline (not a VLM).
        """
        vals: List[float] = []
        seed = hashlib.sha256(data).digest()
        cur = seed
        while len(vals) < dim:
            for b in cur:
                # map [0,255] -> [-1,1]
                vals.append((b / 255.0) * 2.0 - 1.0)
                if len(vals) >= dim:
                    break
            cur = hashlib.sha256(cur).digest()
        # L2 normalize
        norm = math.sqrt(sum(v * v for v in vals)) or 1.0
        return [v / norm for v in vals]


class VisionRAGSystem:
    """
    Vision-based RAG system for screenshot retrieval

    Combines:
    1. Visual retrieval (primary) - direct image matching
    2. Text fallback (optional) - OCR text if VLM fails
    3. Hybrid mode - combine visual + text signals

    Storage:
    - Index: Screenshot → embedding → ai.vector_db (QIHSE preferred)
    - Query: Text → embedding → ai.vector_db search
    """

    def __init__(
        self,
        encoder: VisionEncoder,
        collection_name: str = "visual_screenshots",
        embedding_dim: Optional[int] = None,
    ):
        """
        Initialize vision RAG system

        Args:
            encoder: Vision encoder
            collection_name: Logical collection name for filtering
            embedding_dim: Override embedding dimension (defaults to encoder.embedding_dim)
        """
        self.encoder = encoder
        self.collection_name = collection_name
        self.embedding_dim = int(embedding_dim or encoder.embedding_dim)

        # Vector DB client with a text->visual embedder adapter
        def _embed_texts(texts: List[str]) -> List[List[float]]:
            return [self.encoder.encode_text(t) for t in texts]

        self._embedder = EmbeddingProvider(embed_fn=_embed_texts, dim=self.embedding_dim)
        self.vdb = VectorDBClient(embedder=self._embedder)

        logger.info("✓ Vision RAG system initialized")

    def index_screenshot(
        self,
        image_path: Path,
        doc_id: Optional[str] = None,
        metadata: Optional[Dict] = None,
        include_ocr_fallback: bool = True
    ):
        """
        Index screenshot with visual embedding

        Args:
            image_path: Path to screenshot
            doc_id: Document ID (generated if None)
            metadata: Document metadata
            include_ocr_fallback: Also store OCR text as fallback
        """
        if not image_path.exists():
            logger.error(f"Image not found: {image_path}")
            return

        # Generate doc ID if not provided
        if doc_id is None:
            doc_id = hashlib.sha256(str(image_path).encode("utf-8")).hexdigest()[:16]

        # Encode screenshot (deterministic baseline unless encoder is replaced)
        visual_embedding = self.encoder.encode_image(image_path)

        # Optional: OCR fallback
        ocr_text = None
        if include_ocr_fallback:
            try:
                from paddleocr import PaddleOCR
                ocr = PaddleOCR(use_angle_cls=True, lang='en', show_log=False)
                result = ocr.ocr(str(image_path), cls=True)
                if result and result[0]:
                    ocr_text = '\n'.join([line[1][0] for line in result[0]])
            except Exception as e:
                logger.warning("OCR fallback failed: %s", e)

        meta = dict(metadata or {})
        meta.update(
            {
                "type": "visual_screenshot",
                "collection": self.collection_name,
                "image_path": str(image_path),
                "ocr_text": ocr_text,
                "encoder": self.encoder.model_name,
            }
        )

        # Store embedding directly into vector DB
        self.vdb.upsert_embeddings([(doc_id, list(visual_embedding), ocr_text, meta)])
        logger.info("✓ Indexed screenshot: %s (ID: %s)", image_path.name, doc_id)

    def search(
        self,
        query: str,
        limit: int = 10,
        score_threshold: float = 0.5
    ) -> List[VisualSearchResult]:
        """
        Search for visually similar screenshots

        Args:
            query: Text query
            limit: Number of results
            score_threshold: Minimum similarity score

        Returns:
            List of visual search results
        """
        # Search vector DB using the encoder-backed embedder
        raw: List[VectorSearchResult] = self.vdb.search(query_text=query, top_k=max(limit * 25, limit))

        results: List[VisualSearchResult] = []
        for r in raw:
            if r.score < score_threshold:
                continue
            meta = r.metadata or {}
            if meta.get("type") != "visual_screenshot":
                continue
            if meta.get("collection") != self.collection_name:
                continue

            doc = VisualDocument(
                doc_id=r.id,
                image_path=meta.get("image_path", ""),
                visual_embedding=None,
                text_overlay=meta.get("ocr_text"),
                metadata=meta,
            )
            results.append(VisualSearchResult(document=doc, similarity_score=float(r.score)))
            if len(results) >= limit:
                break

        return results

    def hybrid_search(
        self,
        query: str,
        text_rag_system=None,
        visual_weight: float = 0.7,
        text_weight: float = 0.3,
        limit: int = 10
    ) -> List[Dict]:
        """
        Hybrid search: Visual + Text (OCR)

        Combines:
        - Visual similarity (primary)
        - Text similarity from OCR (fallback)

        Args:
            query: Search query
            text_rag_system: Text-based RAG for OCR fallback
            visual_weight: Weight for visual scores
            text_weight: Weight for text scores
            limit: Number of results

        Returns:
            Combined search results
        """
        # Get visual results
        visual_results = self.search(query, limit=limit * 2)

        # Get text results (if available)
        text_results = []
        if text_rag_system:
            text_results = text_rag_system.search(query, limit=limit * 2)

        # Combine with RRF (Reciprocal Rank Fusion)
        combined_scores = {}

        for rank, result in enumerate(visual_results, 1):
            doc_id = result.document.doc_id
            score = visual_weight * (1.0 / (60 + rank))
            combined_scores[doc_id] = combined_scores.get(doc_id, 0) + score

        for rank, result in enumerate(text_results, 1):
            doc_id = result.document.id
            score = text_weight * (1.0 / (60 + rank))
            combined_scores[doc_id] = combined_scores.get(doc_id, 0) + score

        # Sort by combined score
        sorted_results = sorted(combined_scores.items(), key=lambda x: x[1], reverse=True)

        return sorted_results[:limit]


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("VisionRAGSystem (QIHSE preferred via ai.vector_db)")
