#!/bin/bash
# Setup script for Telegram Intelligence Gathering System
# Installs all required dependencies for telegram_document_scraper.py and telegram_intel_collector.py

set -e

echo "========================================"
echo "Telegram Intelligence Gathering Setup"
echo "========================================"
echo

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RAG_DIR="$(dirname "$SCRIPT_DIR")"
REQUIREMENTS_FILE="$RAG_DIR/requirements.txt"

# Check if we're in the right directory
if [ ! -f "$REQUIREMENTS_FILE" ]; then
    echo "❌ Error: requirements.txt not found at $REQUIREMENTS_FILE"
    echo "Please run this script from ai/integrations/rag/rag_system/scripts/"
    exit 1
fi

echo "Installing Python dependencies from requirements.txt..."
echo "Location: $REQUIREMENTS_FILE"
echo

# Check for Python 3
if ! command -v python3 &> /dev/null; then
    echo "❌ Error: python3 not found. Please install Python 3.8+"
    exit 1
fi

PYTHON_VERSION=$(python3 --version | cut -d' ' -f2 | cut -d'.' -f1,2)
echo "✓ Python version: $(python3 --version)"

# Check for pip
if ! command -v pip3 &> /dev/null && ! command -v pip &> /dev/null; then
    echo "❌ Error: pip not found. Please install pip"
    exit 1
fi

PIP_CMD="pip3"
if ! command -v pip3 &> /dev/null; then
    PIP_CMD="pip"
fi

echo "✓ Using pip: $PIP_CMD"
echo

# Core Telegram dependencies (required)
echo "Installing core Telegram intelligence dependencies..."
echo "  - telethon (Telegram API client)"
echo "  - python-dotenv (Environment variable management)"
echo

$PIP_CMD install --upgrade telethon>=1.34.0 python-dotenv>=1.0.0

if [ $? -eq 0 ]; then
    echo "✓ Core Telegram dependencies installed"
else
    echo "❌ Failed to install core dependencies"
    exit 1
fi

# Optional but recommended dependencies
echo
echo "Installing recommended dependencies for full functionality..."
echo "  - sentence-transformers (for embeddings)"
echo "  - numpy (for vector operations)"
echo

$PIP_CMD install --upgrade sentence-transformers numpy

# OCR dependencies (optional but useful)
echo
read -p "Install OCR dependencies for image/document processing? [y/N]: " install_ocr
if [[ "$install_ocr" =~ ^[Yy]$ ]]; then
    echo "Installing OCR dependencies..."
    echo "  - paddleocr (PaddleOCR - recommended)"
    echo "  - pytesseract (Tesseract wrapper)"
    echo "  - pillow (Image processing)"
    echo
    
    $PIP_CMD install --upgrade paddleocr pytesseract pillow
    
    echo "Note: Tesseract system package also required:"
    echo "  Debian/Ubuntu: sudo apt-get install tesseract-ocr"
    echo "  Fedora: sudo dnf install tesseract"
    echo "  macOS: brew install tesseract"
fi

# Check if .env.telegram exists
ENV_FILE="$RAG_DIR/.env.telegram"
if [ ! -f "$ENV_FILE" ]; then
    echo
    echo "⚠️  Warning: .env.telegram not found"
    echo "Creating template configuration file..."
    cat > "$ENV_FILE" << 'EOF'
# Telegram Intelligence Gathering Configuration
# For use with telegram_document_scraper.py and telegram_intel_collector.py

# Telegram API Credentials (required)
# Get these from https://my.telegram.org/auth
TELEGRAM_API_ID=your_api_id_here
TELEGRAM_API_HASH=your_api_hash_here

# Channels to monitor for intelligence gathering (comma-separated)
# Default channels: cveNotify (CVEs), Pwn3rzs (security research)
# Added: Aquila7012 (intelligence/news channel)
# Added: WarSaWitness (warfare intelligence - conflicts, military, geopolitics)
SECURITY_CHANNELS=cveNotify,Pwn3rzs,Aquila7012,WarSaWitness

# Vector RAG Integration
# Enable automatic ingestion of scraped content into Vector RAG system
AUTO_UPDATE_EMBEDDINGS=true

# Batch processing settings
UPDATE_BATCH_SIZE=10
UPDATE_INTERVAL_SECONDS=300
EOF
    echo "✓ Created $ENV_FILE"
    echo
    echo "⚠️  IMPORTANT: Edit .env.telegram and add your Telegram API credentials"
    echo "   Get them from: https://my.telegram.org/auth"
else
    echo "✓ Configuration file exists: $ENV_FILE"
fi

echo
echo "========================================"
echo "✓ Setup Complete!"
echo "========================================"
echo
echo "Next steps:"
echo "1. Edit .env.telegram and add your Telegram API credentials:"
echo "   - TELEGRAM_API_ID (from https://my.telegram.org/auth)"
echo "   - TELEGRAM_API_HASH (from https://my.telegram.org/auth)"
echo
echo "2. Run the Telegram intelligence collector:"
echo "   cd $RAG_DIR"
echo "   python3 telegram_intel_collector.py --phone +1234567890"
echo
echo "3. Or run the document scraper directly:"
echo "   python3 telegram_document_scraper.py"
echo
echo "Monitored channels:"
echo "  - cveNotify (CVE notifications)"
echo "  - Pwn3rzs (Security research)"
echo "  - Aquila7012 (Intelligence/news)"
echo "  - WarSaWitness (Warfare intelligence)"
echo
