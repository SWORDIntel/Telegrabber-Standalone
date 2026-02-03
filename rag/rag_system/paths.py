"""
Centralized paths for RAG system assets.
"""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR / "models"

PROCESSED_DOCS = MODELS_DIR / "processed_docs.json"
TRANSFORMER_EMBEDDINGS = MODELS_DIR / "transformer_embeddings.npz"
OSINT_SOURCE_CATALOG = MODELS_DIR / "osint_source_catalog.json"
UK_OSINT_CATALOG = MODELS_DIR / "uk_osint_catalog.json"
VX_INDEX_FILE = MODELS_DIR / "vxunderground_index.json"

