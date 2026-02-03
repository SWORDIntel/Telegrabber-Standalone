#!/usr/bin/env python3
"""
Enhanced RAG System with QIHSE-backed Local Vector Store

This implementation routes all vector operations through `ai/vector_db`, which
prefers the QIHSE backend when available and falls back to other local backends
when QIHSE libraries are not present.

Features:
- QIHSE vector database via `ai.vector_db` (preferred)
- Local embedding generation (sentence-transformers when available, deterministic hashing otherwise)
- Screenshot/image ingestion with OCR
- Chat log timeline integration
- Hybrid search (semantic + keyword + temporal)
- Cross-referencing and event correlation

Integration:
- Extends existing RAG system
- Compatible with Telegram/Signal scrapers
- Integrates with DSMIL AI Engine
- SWORD Intelligence compatible
"""

import os
import json
import hashlib
import logging
import sqlite3
import sys
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Any, Iterable
from datetime import datetime
from dataclasses import dataclass, field
import re

# Ensure repository root is importable when running as a script
_REPO_ROOT = Path(__file__).resolve().parents[4]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

# Vector DB (prefers QIHSE when available)
try:
    from ai.vector_db.client import VectorDBClient
    from ai.vector_db.embeddings import EmbeddingProvider
    from ai.vector_db.types import SearchResult as VectorSearchResult
except Exception as e:  # pragma: no cover
    raise ImportError(f"ai.vector_db is required for VectorRAGSystem: {e}")

# OCR engines
try:
    from paddleocr import PaddleOCR
    PADDLE_OCR_AVAILABLE = True
except ImportError:
    PADDLE_OCR_AVAILABLE = False

try:
    import pytesseract
    from PIL import Image
    TESSERACT_AVAILABLE = True
except ImportError:
    TESSERACT_AVAILABLE = False

# Existing RAG system (for migration)
try:
    from rag_system import RAGSystem
except ImportError:
    RAGSystem = None

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class Document:
    """Document representation"""
    id: str
    text: str
    filepath: str
    filename: str
    doc_type: str  # pdf, text, image, chat_message
    timestamp: datetime
    metadata: Dict[str, Any] = field(default_factory=dict)
    embedding: Optional[List[float]] = None


@dataclass
class SearchResult:
    """Search result with metadata"""
    document: Document
    score: float
    matched_terms: List[str] = field(default_factory=list)


class VectorRAGSystem:
    """
    Enhanced RAG System with local vector store backend (QIHSE preferred)

    Supports:
    - Documents (PDFs, text files, markdown)
    - Screenshots (with OCR)
    - Chat messages (Telegram, Signal)
    - Timeline queries
    - Event correlation
    """

    def __init__(
        self,
        qdrant_host: str = "localhost",
        qdrant_port: int = 6333,
        collection_name: str = "lat5150_knowledge_base",
        embedding_model: str = "BAAI/bge-base-en-v1.5",
        use_gpu: bool = True
    ):
        """
        Initialize Vector RAG System

        Args:
            qdrant_host: Retained for backward compatibility (not used with local vector backends)
            qdrant_port: Retained for backward compatibility (not used with local vector backends)
            collection_name: Logical collection name stored in metadata for filtering
            embedding_model: Sentence-transformers model name (used when available)
            use_gpu: Use GPU for embeddings if sentence-transformers supports it
        """
        self.collection_name = collection_name
        self.embedding_model_name = embedding_model

        # Initialize embedder (sentence-transformers if available; otherwise deterministic hashing)
        self.embedder = self._init_embedder(embedding_model=embedding_model, use_gpu=use_gpu)

        # Initialize vector DB client (QIHSE preferred via ai.vector_db.store.get_store)
        self.vdb = VectorDBClient(embedder=self.embedder)

        # Local document store for retrieval, timeline queries, and deduplication
        self._doc_db_path = Path(
            os.getenv(
                "VECTOR_RAG_DOC_DB",
                str(Path(__file__).resolve().parent / "vector_rag_docs.sqlite"),
            )
        )
        self._doc_db = self._open_doc_db(self._doc_db_path)
        self._init_doc_db_schema()

        # OCR engines
        self.paddle_ocr = None
        self.tesseract_available = TESSERACT_AVAILABLE

        if PADDLE_OCR_AVAILABLE:
            try:
                self.paddle_ocr = PaddleOCR(
                    use_angle_cls=True,
                    lang='en',
                    use_gpu=use_gpu,
                    show_log=False
                )
                logger.info("✓ PaddleOCR initialized")
            except Exception as e:
                logger.warning(f"PaddleOCR init failed: {e}")

        logger.info(f"✓ Vector RAG System initialized")
        logger.info(f"  Collection: {collection_name}")
        logger.info(f"  Embedding model: {self.embedding_model_name} ({self.embedder.dim}D)")
        logger.info(f"  Vector backend: {getattr(self.vdb.backend, 'value', str(self.vdb.backend))}")
        logger.info(f"  OCR: {'PaddleOCR' if self.paddle_ocr else 'Tesseract' if self.tesseract_available else 'None'}")

    def _init_embedder(self, embedding_model: str, use_gpu: bool) -> EmbeddingProvider:
        """
        Initialize embedding provider.

        Uses sentence-transformers when installed; otherwise uses deterministic
        hashing embeddings from `ai.vector_db.embeddings.EmbeddingProvider`.
        """
        try:
            import importlib

            st = importlib.import_module("sentence_transformers")
            device = "cuda" if use_gpu else "cpu"
            model = st.SentenceTransformer(embedding_model, device=device)
            dim = int(model.get_sentence_embedding_dimension())

            def _embed(texts: List[str]) -> List[List[float]]:
                vecs = model.encode(texts, normalize_embeddings=True)
                return [list(v) for v in vecs]

            logger.info("Embedding provider: sentence-transformers (%s) on %s", embedding_model, device)
            return EmbeddingProvider(embed_fn=_embed, dim=dim)
        except Exception as e:
            logger.warning("Embedding provider: deterministic hashing (sentence-transformers unavailable: %s)", e)
            return EmbeddingProvider(dim=384)

    def _open_doc_db(self, db_path: Path) -> sqlite3.Connection:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA temp_store=MEMORY")
        return conn

    def _init_doc_db_schema(self) -> None:
        self._doc_db.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                hash TEXT NOT NULL,
                text TEXT NOT NULL,
                filepath TEXT,
                filename TEXT,
                doc_type TEXT,
                collection TEXT,
                timestamp TEXT,
                timestamp_unix INTEGER,
                metadata_json TEXT
            )
            """
        )
        self._doc_db.execute("CREATE INDEX IF NOT EXISTS idx_documents_timestamp_unix ON documents(timestamp_unix)")
        self._doc_db.execute("CREATE INDEX IF NOT EXISTS idx_documents_doc_type ON documents(doc_type)")
        self._doc_db.execute("CREATE INDEX IF NOT EXISTS idx_documents_collection ON documents(collection)")

    def _doc_exists(self, doc_id: str) -> bool:
        row = self._doc_db.execute("SELECT 1 FROM documents WHERE id = ? LIMIT 1", (doc_id,)).fetchone()
        return row is not None

    def _upsert_doc_record(self, doc: Document, doc_hash: str) -> None:
        meta_json = json.dumps(doc.metadata or {}, ensure_ascii=False)
        self._doc_db.execute(
            """
            INSERT INTO documents (id, hash, text, filepath, filename, doc_type, collection, timestamp, timestamp_unix, metadata_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                hash=excluded.hash,
                text=excluded.text,
                filepath=excluded.filepath,
                filename=excluded.filename,
                doc_type=excluded.doc_type,
                collection=excluded.collection,
                timestamp=excluded.timestamp,
                timestamp_unix=excluded.timestamp_unix,
                metadata_json=excluded.metadata_json
            """,
            (
                doc.id,
                doc_hash,
                doc.text,
                doc.filepath,
                doc.filename,
                doc.doc_type,
                self.collection_name,
                doc.timestamp.isoformat(),
                int(doc.timestamp.timestamp()),
                meta_json,
            ),
        )
        self._doc_db.commit()

    def _row_to_document(self, row: sqlite3.Row) -> Document:
        metadata = {}
        try:
            metadata = json.loads(row["metadata_json"] or "{}")
        except Exception:
            metadata = {}

        ts = datetime.fromtimestamp(int(row["timestamp_unix"])) if row["timestamp_unix"] else datetime.now()
        return Document(
            id=row["id"],
            text=row["text"] or "",
            filepath=row["filepath"] or "",
            filename=row["filename"] or "",
            doc_type=row["doc_type"] or "",
            timestamp=ts,
            metadata=metadata,
            embedding=None,
        )

    def _compute_hash(self, content: str) -> str:
        """Compute SHA256 hash for deduplication"""
        return hashlib.sha256(content.encode()).hexdigest()

    def _extract_text_from_image(self, image_path: Path) -> Tuple[str, Dict]:
        """
        Extract text from image using OCR

        Returns:
            (extracted_text, metadata)
        """
        if self.paddle_ocr:
            try:
                result = self.paddle_ocr.ocr(str(image_path), cls=True)

                if result and result[0]:
                    lines = []
                    confidences = []
                    for line in result[0]:
                        if len(line) >= 2:
                            text = line[1][0] if isinstance(line[1], tuple) else str(line[1])
                            confidence = line[1][1] if isinstance(line[1], tuple) and len(line[1]) > 1 else 0.0
                            lines.append(text)
                            confidences.append(confidence)

                    text = '\n'.join(lines)
                    avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0

                    return text, {
                        'ocr_engine': 'paddleocr',
                        'ocr_confidence': avg_confidence,
                        'ocr_lines': len(lines)
                    }
            except Exception as e:
                logger.warning(f"PaddleOCR failed: {e}")

        # Fallback to Tesseract
        if self.tesseract_available:
            try:
                image = Image.open(image_path)
                text = pytesseract.image_to_string(image)
                return text, {'ocr_engine': 'tesseract'}
            except Exception as e:
                logger.warning(f"Tesseract failed: {e}")

        return "", {'ocr_engine': 'none', 'error': 'No OCR engine available'}

    def ingest_document(
        self,
        filepath: Path,
        doc_type: Optional[str] = None,
        metadata: Optional[Dict] = None
    ) -> Dict:
        """
        Ingest a document into the vector database

        Args:
            filepath: Path to document
            doc_type: Document type (auto-detected if None)
            metadata: Additional metadata

        Returns:
            Ingestion result dictionary
        """
        filepath = Path(filepath)

        if not filepath.exists():
            return {'error': f'File not found: {filepath}'}

        # Auto-detect document type
        if doc_type is None:
            suffix = filepath.suffix.lower()
            if suffix in ['.png', '.jpg', '.jpeg', '.webp', '.bmp']:
                doc_type = 'image'
            elif suffix == '.pdf':
                doc_type = 'pdf'
            elif suffix in ['.txt', '.md', '.log']:
                doc_type = 'text'
            else:
                doc_type = 'unknown'

        # Extract text based on type
        text = ""
        extract_metadata = {}

        if doc_type == 'image':
            text, extract_metadata = self._extract_text_from_image(filepath)
        elif doc_type == 'pdf':
            # Use existing document processor
            from donut_pdf_processor import DonutPDFProcessor
            try:
                processor = DonutPDFProcessor()
                result = processor.process_pdf(str(filepath))
                text = result.get('text', '')
                extract_metadata = {'pdf_processor': 'donut'}
            except Exception as e:
                logger.warning(f"Donut PDF failed: {e}, trying fallback")
                # Fallback to pdftotext
                import subprocess
                try:
                    result = subprocess.run(
                        ['pdftotext', str(filepath), '-'],
                        capture_output=True,
                        text=True,
                        timeout=60
                    )
                    if result.returncode == 0:
                        text = result.stdout
                        extract_metadata = {'pdf_processor': 'pdftotext'}
                except:
                    pass
        elif doc_type in ['text', 'unknown']:
            try:
                text = filepath.read_text(encoding='utf-8', errors='ignore')
                extract_metadata = {'encoding': 'utf-8'}
            except:
                return {'error': 'Failed to read text file'}

        if not text or len(text.strip()) < 10:
            return {'error': 'No text extracted or text too short'}

        # Compute hash for deduplication
        doc_hash = self._compute_hash(text)
        doc_id = doc_hash[:16]

        if self._doc_exists(doc_id):
            return {'status': 'already_indexed', 'hash': doc_hash, 'id': doc_id}

        # Prepare metadata
        full_metadata = {
            'filepath': str(filepath),
            'filename': filepath.name,
            'type': doc_type,
            'size': filepath.stat().st_size,
            'timestamp': datetime.now().isoformat(),
            'timestamp_unix': int(datetime.now().timestamp()),
            'hash': doc_hash,
            'text_length': len(text),
            'collection': self.collection_name,
            **extract_metadata,
            **(metadata or {})
        }

        try:
            # Store in vector index
            stored_text = text[:10000]
            self.vdb.upsert_texts([(doc_id, stored_text, full_metadata)])

            # Store full document record for retrieval/timeline
            doc = Document(
                id=doc_id,
                text=stored_text,
                filepath=str(filepath),
                filename=filepath.name,
                doc_type=doc_type,
                timestamp=datetime.fromisoformat(full_metadata["timestamp"]),
                metadata=full_metadata,
                embedding=None,
            )
            self._upsert_doc_record(doc, doc_hash)
        except Exception as e:
            return {'error': f'Failed to index document: {e}'}

        return {
            'status': 'success',
            'id': doc_id,
            'hash': doc_hash,
            'filename': filepath.name,
            'type': doc_type,
            'text_length': len(text),
            'metadata': full_metadata
        }

    def ingest_chat_message(
        self,
        message: str,
        source: str,  # 'telegram', 'signal', etc.
        chat_id: str,
        chat_name: str,
        sender: str,
        timestamp: datetime,
        metadata: Optional[Dict] = None
    ) -> Dict:
        """
        Ingest a chat message into the vector database

        Args:
            message: Message text
            source: Source platform (telegram, signal)
            chat_id: Chat identifier
            chat_name: Chat name
            sender: Sender identifier
            timestamp: Message timestamp
            metadata: Additional metadata

        Returns:
            Ingestion result
        """
        if not message or len(message.strip()) < 3:
            return {'error': 'Message too short'}

        # Compute hash
        content = f"{source}:{chat_id}:{sender}:{timestamp.isoformat()}:{message}"
        doc_hash = self._compute_hash(content)
        doc_id = doc_hash[:16]

        if self._doc_exists(doc_id):
            return {'status': 'already_indexed', 'hash': doc_hash, 'id': doc_id}

        # Prepare metadata
        full_metadata = {
            'type': 'chat_message',
            'source': source,
            'chat_id': chat_id,
            'chat_name': chat_name,
            'sender': sender,
            'timestamp': timestamp.isoformat(),
            'timestamp_unix': int(timestamp.timestamp()),
            'hash': doc_hash,
            'message_length': len(message),
            'collection': self.collection_name,
            **(metadata or {})
        }

        try:
            self.vdb.upsert_texts([(doc_id, message, full_metadata)])

            doc = Document(
                id=doc_id,
                text=message,
                filepath=full_metadata.get("filepath", ""),
                filename=full_metadata.get("filename", ""),
                doc_type=full_metadata.get("type", "chat_message"),
                timestamp=timestamp,
                metadata=full_metadata,
                embedding=None,
            )
            self._upsert_doc_record(doc, doc_hash)
        except Exception as e:
            return {'error': f'Failed to index message: {e}'}

        return {
            'status': 'success',
            'id': doc_id,
            'hash': doc_hash,
            'source': source,
            'chat_name': chat_name
        }

    def search(
        self,
        query: str,
        limit: int = 10,
        score_threshold: float = 0.5,
        filters: Optional[Dict] = None
    ) -> List[SearchResult]:
        """
        Semantic search in vector database

        Args:
            query: Search query
            limit: Maximum number of results
            score_threshold: Minimum similarity score
            filters: Additional filters (type, source, date range, etc.)

        Returns:
            List of search results
        """
        # Retrieve candidates from vector store (oversample to allow post-filtering)
        candidate_k = max(limit * 25, limit)
        raw_results: List[VectorSearchResult] = self.vdb.search(query_text=query, top_k=candidate_k)

        filtered: List[VectorSearchResult] = []
        for r in raw_results:
            if r.score < score_threshold:
                continue
            if not self._match_filters(r, filters):
                continue
            filtered.append(r)
            if len(filtered) >= limit:
                break

        results: List[SearchResult] = []
        for r in filtered:
            meta = r.metadata or {}
            ts = meta.get("timestamp")
            if ts:
                try:
                    dt = datetime.fromisoformat(ts)
                except Exception:
                    dt = datetime.now()
            else:
                dt = datetime.now()

            doc = Document(
                id=r.id,
                text=r.text or "",
                filepath=meta.get("filepath", ""),
                filename=meta.get("filename", ""),
                doc_type=meta.get("type", ""),
                timestamp=dt,
                metadata=meta,
                embedding=None,
            )
            results.append(SearchResult(document=doc, score=r.score))

        return results

    def _match_filters(self, r: VectorSearchResult, filters: Optional[Dict]) -> bool:
        if not filters:
            return True
        meta = r.metadata or {}

        if "collection" in filters and meta.get("collection") != filters["collection"]:
            return False

        if "type" in filters and meta.get("type") != filters["type"]:
            return False

        if "source" in filters and meta.get("source") != filters["source"]:
            return False

        if "chat_id" in filters and meta.get("chat_id") != filters["chat_id"]:
            return False

        if "date_from" in filters or "date_to" in filters:
            ts_unix = meta.get("timestamp_unix")
            if ts_unix is None:
                return False
            try:
                ts_unix_i = int(ts_unix)
            except Exception:
                return False
            if "date_from" in filters and ts_unix_i < int(filters["date_from"].timestamp()):
                return False
            if "date_to" in filters and ts_unix_i > int(filters["date_to"].timestamp()):
                return False

        return True

    def timeline_query(
        self,
        start_time: datetime,
        end_time: datetime,
        doc_types: Optional[List[str]] = None,
        limit: int = 100
    ) -> List[Document]:
        """
        Query documents by timeline

        Args:
            start_time: Start of time range
            end_time: End of time range
            doc_types: Filter by document types
            limit: Maximum results

        Returns:
            List of documents in chronological order
        """
        start_unix = int(start_time.timestamp())
        end_unix = int(end_time.timestamp())

        params: List[Any] = [start_unix, end_unix, self.collection_name, limit]
        type_clause = ""
        if doc_types:
            placeholders = ",".join(["?"] * len(doc_types))
            type_clause = f"AND doc_type IN ({placeholders})"
            params = [start_unix, end_unix, self.collection_name, *doc_types, limit]

        rows = self._doc_db.execute(
            f"""
            SELECT * FROM documents
            WHERE timestamp_unix >= ? AND timestamp_unix <= ?
              AND collection = ?
              {type_clause}
            ORDER BY timestamp_unix ASC
            LIMIT ?
            """,
            tuple(params),
        ).fetchall()

        return [self._row_to_document(row) for row in rows]

    def get_document_by_id(self, doc_id: str) -> Optional[Document]:
        """
        Retrieve a document by ID from local document store

        Args:
            doc_id: Document ID

        Returns:
            Document object or None if not found
        """
        try:
            row = self._doc_db.execute(
                "SELECT * FROM documents WHERE id = ? AND collection = ? LIMIT 1",
                (doc_id, self.collection_name),
            ).fetchone()
            if not row:
                return None
            return self._row_to_document(row)
        except Exception as e:
            logger.error(f"Failed to retrieve document {doc_id}: {e}")
            return None

    def get_documents_by_ids(self, doc_ids: List[str]) -> List[Document]:
        """
        Retrieve multiple documents by IDs from local document store

        Args:
            doc_ids: List of document IDs

        Returns:
            List of Document objects
        """
        if not doc_ids:
            return []

        try:
            placeholders = ",".join(["?"] * len(doc_ids))
            rows = self._doc_db.execute(
                f"SELECT * FROM documents WHERE id IN ({placeholders}) AND collection = ?",
                tuple([*doc_ids, self.collection_name]),
            ).fetchall()
            docs = [self._row_to_document(row) for row in rows]
            # Preserve requested order
            by_id = {d.id: d for d in docs}
            return [by_id[_id] for _id in doc_ids if _id in by_id]
        except Exception as e:
            logger.error(f"Failed to retrieve documents: {e}")
            return []

    def get_stats(self) -> Dict:
        """Get collection statistics for the local backend and document store."""
        doc_count_row = self._doc_db.execute(
            "SELECT COUNT(*) AS c FROM documents WHERE collection = ?",
            (self.collection_name,),
        ).fetchone()
        total_documents = int(doc_count_row["c"]) if doc_count_row else 0

        backend_stats: Dict[str, Any] = {}
        store = getattr(self.vdb, "store", None)
        if store is not None and hasattr(store, "get_statistics"):
            try:
                backend_stats = store.get_statistics()  # type: ignore[attr-defined]
            except Exception as e:
                backend_stats = {"error": str(e)}

        return {
            "collection": self.collection_name,
            "total_documents": total_documents,
            "vector_dimension": self.embedder.dim,
            "embedding_model": self.embedding_model_name,
            "vector_backend": getattr(self.vdb.backend, "value", str(self.vdb.backend)),
            "backend_stats": backend_stats,
            "ocr_engine": "paddleocr" if self.paddle_ocr else "tesseract" if self.tesseract_available else "none",
            "doc_store": str(self._doc_db_path),
        }


if __name__ == "__main__":
    # Test the system
    print("=== Vector RAG System Test ===\n")

    # Initialize
    rag = VectorRAGSystem()

    # Get stats
    stats = rag.get_stats()
    print("Stats:", json.dumps(stats, indent=2))

    # Test document ingestion
    print("\nTest document ingestion...")
    test_file = Path("04-integrations/rag_system/README.md")
    if test_file.exists():
        result = rag.ingest_document(test_file)
        print(f"Result: {result}")

    # Test search
    print("\nTest search...")
    results = rag.search("RAG system accuracy", limit=3)
    for i, result in enumerate(results, 1):
        print(f"\n{i}. Score: {result.score:.3f}")
        print(f"   File: {result.document.filename}")
        print(f"   Text: {result.document.text[:150]}...")
