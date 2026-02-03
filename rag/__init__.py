"""
RAG integrations for DSMIL.

Exports high-level RAG entrypoints. Heavy submodules (rag_system/*) are
imported via RAGSystem/VectorRAGSystem where needed.
"""

from .rag_manager import RAGManager
from .rag_system import RAGSystem
from .rag_system.vector_rag_system import VectorRAGSystem

__all__ = [
    "RAGManager",
    "RAGSystem",
    "VectorRAGSystem",
]

