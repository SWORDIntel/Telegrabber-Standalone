#!/usr/bin/env python3
"""
ChromaDB Vector RAG System
Vector RAG system using ChromaDB for screenshot intelligence.

Uses existing ai/brain/vectors/chromadb_backend.py for seamless integration
with MEMSHADOW brain vector storage.
"""

import logging
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Any
from datetime import datetime
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# Import ChromaDB backend
try:
    from ai.brain.vectors.chromadb_backend import (
        ChromaDBBackend,
        ChromaDBVectorStore,
        VectorMetadata,
        CHROMADB_AVAILABLE
    )
except ImportError:
    CHROMADB_AVAILABLE = False
    logger.warning("ChromaDB backend not available")

# Sentence transformers for embeddings
try:
    from sentence_transformers import SentenceTransformer
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    TRANSFORMERS_AVAILABLE = False
    logger.warning("Sentence-transformers not available")

# Torch (for device selection)
try:
    import torch
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False

# OpenVINO (optional)
try:
    from openvino.runtime import Core as OVCore
    OPENVINO_AVAILABLE = True
except ImportError:
    OPENVINO_AVAILABLE = False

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


class ChromaDBVectorRAGSystem:
    """
    ChromaDB-based Vector RAG System
    
    Vector RAG system using ChromaDB for persistent vector storage.
    Provides document ingestion, OCR, and semantic search capabilities.
    """
    
    def __init__(
        self,
        persist_path: Optional[str] = None,
        collection_name: str = "screenshot_intelligence",
        embedding_model: str = "BAAI/bge-base-en-v1.5",
        use_gpu: bool = True,
        device: Optional[str] = None,
        use_openvino: bool = False
    ):
        """
        Initialize ChromaDB Vector RAG System
        
        Args:
            persist_path: Path for ChromaDB persistence (uses default if None)
            collection_name: Collection name for documents
            embedding_model: Sentence transformer model
            use_gpu: Use GPU for embeddings if available
        """
        if not CHROMADB_AVAILABLE:
            raise ImportError("ChromaDB backend required. Ensure ai.brain.vectors.chromadb_backend is available")
        
        if not TRANSFORMERS_AVAILABLE:
            raise ImportError("Sentence-transformers required. Install: pip install sentence-transformers")
        
        # Use existing ChromaDB backend
        self.backend = ChromaDBBackend(persist_path=persist_path)
        self.collection_name = collection_name
        
        # Select device
        self.device = self._select_device(device_override=device, use_gpu=use_gpu, use_openvino=use_openvino)
        
        # Initialize embedding model
        logger.info(f"Loading embedding model: {embedding_model} on {self.device}")
        self.embedding_model = SentenceTransformer(embedding_model, device=self.device)
        self.embedding_dim = self.embedding_model.get_sentence_embedding_dimension()
        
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
        
        logger.info(f"✓ ChromaDB Vector RAG System initialized")
        logger.info(f"  Collection: {collection_name}")
        logger.info(f"  Embedding model: {embedding_model} ({self.embedding_dim}D)")
        logger.info(f"  OCR: {'PaddleOCR' if self.paddle_ocr else 'Tesseract' if self.tesseract_available else 'None'}")
    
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
                    text_parts = []
                    confidences = []
                    for line in result[0]:
                        if line:
                            text_parts.append(line[1][0])
                            confidences.append(line[1][1])
                    ocr_text = '\n'.join(text_parts)
                    avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0
                    return ocr_text, {
                        "ocr_engine": "paddleocr",
                        "ocr_confidence": avg_confidence
                    }
            except Exception as e:
                logger.warning(f"PaddleOCR failed: {e}")
        
        if self.tesseract_available:
            try:
                image = Image.open(image_path)
                ocr_text = pytesseract.image_to_string(image)
                return ocr_text.strip(), {
                    "ocr_engine": "tesseract",
                    "ocr_confidence": 0.7
                }
            except Exception as e:
                logger.warning(f"Tesseract failed: {e}")
        
        return "", {"ocr_engine": "none", "ocr_confidence": 0.0}

    def _select_device(self, device_override: Optional[str], use_gpu: bool, use_openvino: bool) -> str:
        """
        Choose the best available device, preferring override, then GPU, then CPU.
        If OpenVINO is requested and available, prefer GPU/NPU/CPU from OpenVINO.
        """
        if device_override:
            return device_override

        # OpenVINO selection
        if use_openvino and OPENVINO_AVAILABLE:
            try:
                core = OVCore()
                devices = core.available_devices
                for dev in ["GPU", "NPU", "CPU"]:
                    if any(d.startswith(dev) for d in devices):
                        return f"OPENVINO:{dev}"
            except Exception as e:
                logger.debug(f"OpenVINO device selection failed: {e}")

        # Torch CUDA selection
        if use_gpu and TORCH_AVAILABLE and torch.cuda.is_available():
            return "cuda"

        return "cpu"
    
    def ingest(self, document: Document) -> str:
        """
        Ingest document into ChromaDB
        
        Args:
            document: Document to ingest
            
        Returns:
            Document ID
        """
        # Generate embedding if not provided
        if document.embedding is None:
            embedding = self.embedding_model.encode(document.text).tolist()
        else:
            embedding = document.embedding
        
        # Create metadata
        metadata = VectorMetadata(
            source="screenshot_intelligence",
            entity_ids=[document.id],
            tags=[document.doc_type],
            created=document.timestamp.isoformat(),
            vector_type=document.doc_type,
            confidence=1.0,
            extra={
                "filepath": document.filepath,
                "filename": document.filename,
                "text": document.text,
                **document.metadata
            }
        )
        
        # Store in ChromaDB
        self.backend.add_vector(
            vector_id=document.id,
            vector=embedding,
            metadata=metadata,
            collection=self.collection_name
        )
        
        logger.debug(f"Ingested document {document.id} into ChromaDB")
        return document.id
    
    def ingest_screenshot(
        self,
        screenshot_path: Path,
        device_id: Optional[str] = None,
        metadata: Optional[Dict] = None
    ) -> str:
        """
        Ingest screenshot with OCR
        
        Args:
            screenshot_path: Path to screenshot
            device_id: Optional device identifier
            metadata: Optional additional metadata
            
        Returns:
            Document ID
        """
        screenshot_path = Path(screenshot_path)
        
        # Extract text using OCR
        ocr_text, ocr_metadata = self._extract_text_from_image(screenshot_path)
        
        # Generate document ID
        import hashlib
        doc_id = hashlib.sha256(str(screenshot_path).encode()).hexdigest()[:16]
        
        # Create document
        document = Document(
            id=f"screenshot_{doc_id}",
            text=ocr_text,
            filepath=str(screenshot_path),
            filename=screenshot_path.name,
            doc_type="image",
            timestamp=datetime.fromtimestamp(screenshot_path.stat().st_mtime),
            metadata={
                "device_id": device_id,
                **ocr_metadata,
                **(metadata or {})
            }
        )
        
        return self.ingest(document)
    
    def search(
        self,
        query: str,
        limit: int = 10,
        score_threshold: float = 0.0,
        filters: Optional[Dict] = None
    ) -> List[SearchResult]:
        """
        Search documents using semantic search
        
        Args:
            query: Search query
            limit: Maximum results
            score_threshold: Minimum similarity score
            filters: Optional metadata filters
            
        Returns:
            List of SearchResult objects
        """
        # Generate query embedding
        query_embedding = self.embedding_model.encode(query).tolist()
        
        # Search in ChromaDB
        results = self.backend.search(
            query_vector=query_embedding,
            k=limit,
            collection=self.collection_name
        )
        
        # Convert to SearchResult format
        search_results = []
        for vector_id, similarity, metadata in results:
            # Filter by score threshold
            if similarity < score_threshold:
                continue
            
            # Reconstruct document
            extra = metadata.extra
            doc = Document(
                id=vector_id,
                text=extra.get("text", ""),
                filepath=extra.get("filepath", ""),
                filename=extra.get("filename", ""),
                doc_type=metadata.vector_type,
                timestamp=datetime.fromisoformat(metadata.created),
                metadata=extra
            )
            
            search_results.append(SearchResult(
                document=doc,
                score=similarity
            ))
        
        return search_results
    
    def timeline_query(
        self,
        start_time: datetime,
        end_time: datetime,
        doc_types: Optional[List[str]] = None
    ) -> List[Document]:
        """
        Query documents by time range
        
        Args:
            start_time: Start of time range
            end_time: End of time range
            doc_types: Optional list of document types to filter
            
        Returns:
            List of Document objects
        """
        # ChromaDB doesn't have built-in time range queries
        # We'll need to get all documents and filter by time
        # For now, return empty list - can be enhanced with metadata filtering
        logger.warning("Timeline query not fully implemented - needs metadata filtering")
        return []
    
    def get_document(self, doc_id: str) -> Optional[Document]:
        """
        Get document by ID
        
        Args:
            doc_id: Document ID
            
        Returns:
            Document or None if not found
        """
        result = self.backend.get_vector(doc_id, collection=self.collection_name)
        if not result:
            return None
        
        vector, metadata = result
        extra = metadata.extra
        
        return Document(
            id=doc_id,
            text=extra.get("text", ""),
            filepath=extra.get("filepath", ""),
            filename=extra.get("filename", ""),
            doc_type=metadata.vector_type,
            timestamp=datetime.fromisoformat(metadata.created),
            metadata=extra,
            embedding=vector
        )

