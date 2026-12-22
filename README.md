# Telegrabber

Advanced Telegram intelligence collection and analysis system with real-time monitoring capabilities.

## Features

- **Document Scraping**: Automated collection of documents from Telegram channels
- **Real-time Monitoring**: Live updates and notifications
- **Vector RAG Integration**: Advanced search and retrieval using vector embeddings
- **Multi-channel Support**: Monitor multiple security and intelligence channels
- **WebSocket API**: Real-time status updates and message streaming

## Components

### Core Modules
- **telegram_document_scraper.py**: Enhanced security document scraper
- **telegram_intel_collector.py**: Main collection service
- **vector_rag_system.py**: Vector-based retrieval-augmented generation
- **telegram_integration.py**: Telegram API integration

### Key Features
- Automated document download and categorization
- Real-time message monitoring
- Vector embeddings for semantic search
- WebSocket server for live updates
- Configurable monitoring channels

## Installation

```bash
git clone https://github.com/SWORDIntel/Telegrabber.git
cd Telegrabber
pip install -r requirements.txt
```

## Configuration

Create a `.env.telegram` file with your Telegram API credentials:

```bash
TELEGRAM_API_ID=your_api_id
TELEGRAM_API_HASH=your_api_hash
TELEGRAM_PHONE_NUMBER=your_phone_number
```

## Usage

### Basic Scraping
```python
from telegram_document_scraper import EnhancedSecurityScraper

scraper = EnhancedSecurityScraper()
await scraper.start(scrape_history=True, monitor_realtime=True)
```

### Collection Service
```python
from telegram_intel_collector import TelegramIntelCollector, CollectorConfig

config = CollectorConfig(phone_number="+1234567890")
collector = TelegramIntelCollector(config)
await collector.start()
```

### WebSocket API
Connect to `ws://localhost:8080` for real-time updates:
- Status updates
- New message notifications
- Collection statistics

## Monitored Channels

The system monitors various security and intelligence channels including:
- Security feeds and advisories
- Threat intelligence sources
- Vulnerability disclosures
- Cybersecurity news

## Requirements

- Python 3.8+
- Telethon (Telegram API library)
- OpenAI embeddings or compatible vector store
- Redis (for caching)
- Docker (optional, for containerized deployment)

## Docker Deployment

```bash
docker build -t telegrabber .
docker run -p 8080:8080 --env-file .env.telegram telegrabber
```

## API Endpoints

- `GET /status` - Collection service status
- `GET /statistics` - Collection statistics
- `WebSocket /ws` - Real-time updates

## License

SWORD-owned original source in this distribution is provided under the [SWORD Restricted Source Licence v1.2 (SRSL-1.2)](LICENSE). Valid licence grants for previously distributed copies remain unchanged. Third-party components retain their respective licences.
