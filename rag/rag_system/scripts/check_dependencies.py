#!/usr/bin/env python3
"""
Dependency Checker for Telegram Intelligence Gathering
Verifies all required dependencies are installed before running scrapers
"""

import sys
from pathlib import Path

# Add parent directory to path
SCRIPT_DIR = Path(__file__).parent
RAG_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(RAG_DIR))

def check_dependency(module_name, package_name=None, import_name=None):
    """Check if a Python module is available"""
    if import_name is None:
        import_name = module_name
    if package_name is None:
        package_name = module_name
    
    try:
        __import__(import_name)
        return True, None
    except ImportError as e:
        return False, f"Missing: {package_name} (import: {import_name})"

def main():
    """Check all dependencies for Telegram intelligence gathering"""
    print("=" * 60)
    print("Telegram Intelligence Gathering - Dependency Check")
    print("=" * 60)
    print()
    
    all_ok = True
    required = []
    recommended = []
    optional = []
    
    # Required dependencies
    print("Required Dependencies:")
    print("-" * 60)
    
    ok, err = check_dependency("telethon", "telethon")
    if ok:
        import telethon
        print(f"✓ telethon (version: {telethon.__version__})")
    else:
        print(f"❌ {err}")
        required.append("telethon>=1.34.0")
        all_ok = False
    
    ok, err = check_dependency("dotenv", "python-dotenv", "dotenv")
    if ok:
        print("✓ python-dotenv")
    else:
        print(f"❌ {err}")
        required.append("python-dotenv>=1.0.0")
        all_ok = False
    
    print()
    
    # Recommended dependencies
    print("Recommended Dependencies:")
    print("-" * 60)
    
    ok, err = check_dependency("sentence_transformers", "sentence-transformers")
    if ok:
        import sentence_transformers
        print(f"✓ sentence-transformers")
    else:
        print(f"⚠️  {err}")
        recommended.append("sentence-transformers>=2.2.0")
    
    ok, err = check_dependency("numpy", "numpy")
    if ok:
        import numpy
        print(f"✓ numpy (version: {numpy.__version__})")
    else:
        print(f"⚠️  {err}")
        recommended.append("numpy>=1.24.0")
    
    # Check VectorRAGSystem availability
    try:
        from vector_rag_system import VectorRAGSystem
        print("✓ VectorRAGSystem (QIHSE-backed)")
    except ImportError:
        print("⚠️  VectorRAGSystem not available (RAG integration disabled)")
        recommended.append("ai.vector_db (for VectorRAGSystem)")
    
    print()
    
    # Optional dependencies
    print("Optional Dependencies (OCR):")
    print("-" * 60)
    
    ok, err = check_dependency("paddleocr", "paddleocr")
    if ok:
        print("✓ paddleocr")
    else:
        print(f"○ {err}")
        optional.append("paddleocr")
    
    ok, err = check_dependency("pytesseract", "pytesseract")
    if ok:
        print("✓ pytesseract")
    else:
        print(f"○ {err}")
        optional.append("pytesseract")
    
    ok, err = check_dependency("PIL", "pillow", "PIL")
    if ok:
        print("✓ pillow")
    else:
        print(f"○ Missing: pillow")
        optional.append("pillow")
    
    print()
    print("=" * 60)
    
    if all_ok:
        print("✓ All required dependencies are installed!")
        print()
        if recommended:
            print("Recommended (for full functionality):")
            print(f"  pip install {' '.join(recommended)}")
            print()
        if optional:
            print("Optional (for OCR support):")
            print(f"  pip install {' '.join(optional)}")
            print("  sudo apt-get install tesseract-ocr  # System package")
        return 0
    else:
        print("❌ Missing required dependencies!")
        print()
        print("Install with:")
        print(f"  pip install {' '.join(required)}")
        print()
        print("Or run the automated setup:")
        print("  bash scripts/setup_telegram_intel.sh")
        print()
        return 1

if __name__ == "__main__":
    sys.exit(main())
