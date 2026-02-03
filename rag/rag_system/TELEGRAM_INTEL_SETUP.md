# Telegram Intelligence Gathering - Quick Setup Guide

## Quick Start

### Option 1: Automated Setup (Recommended)

```bash
cd ai/integrations/rag/rag_system
bash scripts/setup_telegram_intel.sh
```

This script will:
- Install `telethon` and `python-dotenv` (required)
- Install `sentence-transformers` and `numpy` (recommended)
- Optionally install OCR dependencies (PaddleOCR, Tesseract)
- Create `.env.telegram` configuration template if missing

### Option 2: Manual Installation

```bash
# Core dependencies (required)
pip install telethon>=1.34.0 python-dotenv>=1.0.0

# Recommended for full functionality
pip install sentence-transformers numpy

# Optional: OCR support
pip install paddleocr pytesseract pillow
sudo apt-get install tesseract-ocr  # Debian/Ubuntu
```

### Option 3: Full Requirements

```bash
pip install -r requirements.txt
```

## Configuration

1. **Get Telegram API Credentials:**
   - Visit: https://my.telegram.org/auth
   - Log in with your phone number
   - Go to "API development tools"
   - Create an application
   - Copy `api_id` and `api_hash`

2. **Configure `.env.telegram`:**
   ```bash
   cd ai/integrations/rag/rag_system
   nano .env.telegram
   ```
   
   Set your credentials:
   ```
   TELEGRAM_API_ID=your_api_id_here
   TELEGRAM_API_HASH=your_api_hash_here
   ```

3. **Monitored Channels:**
   The system is pre-configured to monitor:
   - `cveNotify` - CVE notifications
   - `Pwn3rzs` - Security research
   - `Aquila7012` - Intelligence/news
   - `WarSaWitness` - Warfare intelligence (conflicts, military, geopolitics)

   Channels are configured in `.env.telegram`:
   ```
   SECURITY_CHANNELS=cveNotify,Pwn3rzs,Aquila7012,WarSaWitness
   ```

## Usage

### Start Intelligence Collection

```bash
# Unified collector (recommended)
python3 telegram_intel_collector.py --phone +1234567890

# Document scraper only
python3 telegram_document_scraper.py

# Check status
python3 telegram_intel_collector.py --status
```

### First Run

On first run, Telegram will send a verification code to your phone. Enter it when prompted.

## Dependencies Overview

### Required
- `telethon>=1.34.0` - Telegram API client
- `python-dotenv>=1.0.0` - Environment variable management

### Recommended
- `sentence-transformers>=2.2.0` - Embedding generation for RAG
- `numpy>=1.24.0` - Vector operations

### Optional (OCR)
- `paddleocr` - Advanced OCR (recommended)
- `pytesseract` - Tesseract OCR wrapper
- `pillow` - Image processing
- System: `tesseract-ocr` package

### Vector Database (QIHSE Preferred)
- Uses `ai.vector_db` which prefers QIHSE backend
- Falls back to other local stores if QIHSE unavailable
- No external database server required

## Troubleshooting

### "Telethon not installed"
```bash
pip install telethon python-dotenv
# Or run: bash scripts/setup_telegram_intel.sh
```

### "Telegram credentials not found"
- Check `.env.telegram` exists
- Verify `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` are set
- Get credentials from: https://my.telegram.org/auth

### "VectorRAGSystem not available"
- Install: `pip install sentence-transformers numpy`
- Or install full requirements: `pip install -r requirements.txt`

### Import Errors
- Ensure you're in the correct directory: `ai/integrations/rag/rag_system`
- Check Python path includes the repository root
- Verify all dependencies: `pip list | grep -E "telethon|dotenv|sentence"`

## Architecture

```
telegram_intel_collector.py (Orchestrator)
├── telegram_document_scraper.py (Document/File Scraper)
│   └── VectorRAGSystem (QIHSE-backed storage)
└── telegram_integration.py (Vector RAG Integration)
    └── VectorRAGSystem (QIHSE-backed storage)
```

All scraped content is automatically ingested into the QIHSE vector database for search and analysis.

## Monitoring Channels

Channels are dynamically managed via:
- `.env.telegram` - Initial channel list
- `monitored_chats.json` - Runtime channel registry (auto-created)

To add a new channel:
1. Add to `SECURITY_CHANNELS` in `.env.telegram`
2. Or add to `monitored_chats.json` directly
3. Restart the collector

## Data Storage

- **Documents**: `00-documentation/Security_Feed/`
- **Vector Database**: QIHSE (local, high-performance)
- **Document Index**: `rag_system/security_index.json`
- **Channel Registry**: `rag_system/monitored_chats.json`
