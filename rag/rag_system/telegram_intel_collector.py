#!/usr/bin/env python3
"""
Telegram Intel Collector
Collects intelligence from Telegram channels and provides real-time updates
"""

import os
import sys
import json
import asyncio
import logging
from pathlib import Path
from typing import Dict, Any, Optional

# Add repository paths for imports
_REPO_ROOT = Path(__file__).resolve().parents[4]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

# Telegram intelligence system imports
try:
    rag_system_path = _REPO_ROOT / 'ai' / 'integrations' / 'rag' / 'rag_system'
    sys.path.insert(0, str(rag_system_path))
    
    from telegram_document_scraper import EnhancedSecurityScraper, SECURITY_CHANNELS
    from telegram_integration import TelegramIntegration
    SCRAPERS_AVAILABLE = True
except ImportError as e:
    SCRAPERS_AVAILABLE = False
    print(f"Warning: Telegram scrapers not available: {e}")

# Configure logging
log_dir = os.path.expanduser("~/.dsmil/logs")
os.makedirs(log_dir, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(log_dir, 'telegram_intel_collector.log')),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class CollectorConfig:
    """Configuration for TelegramIntelCollector"""
    def __init__(self, phone_number: str, session_name: str = "collector", 
                 data_dir: Optional[Path] = None, enable_realtime: bool = True, 
                 enable_batch: bool = True):
        self.phone_number = phone_number
        self.session_name = session_name
        self.data_dir = data_dir or Path.home() / '.dsmil' / 'telegram_data'
        self.enable_realtime = enable_realtime
        self.enable_batch = enable_batch


class TelegramIntelCollector:
    """Collects intelligence from Telegram channels"""
    
    def __init__(self, config: CollectorConfig):
        self.config = config
        self.scraper: Optional[EnhancedSecurityScraper] = None
        self.running = False
        
    async def start(self):
        """Start the collector"""
        logger.info("Starting Telegram Intel Collector...")
        self.running = True
        
        if SCRAPERS_AVAILABLE:
            try:
                self.scraper = EnhancedSecurityScraper()
                await self.scraper.start(scrape_history=True, monitor_realtime=True)
            except Exception as e:
                logger.error(f"Failed to start scraper: {e}")
                self.running = False
        else:
            logger.warning("Scrapers not available, collector running in limited mode")
            
    async def stop(self):
        """Stop the collector"""
        logger.info("Stopping Telegram Intel Collector...")
        self.running = False
        
        if self.scraper:
            try:
                await self.scraper.client.disconnect()
            except Exception as e:
                logger.error(f"Error stopping scraper: {e}")
                
    def get_health_status(self) -> Dict[str, Any]:
        """Get health status"""
        status = {
            'overall_status': 'healthy' if self.running else 'stopped',
            'running': self.running,
            'scrapers_available': SCRAPERS_AVAILABLE,
            'scraper_initialized': self.scraper is not None
        }
        
        if self.scraper:
            try:
                stats = self.scraper.get_statistics()
                status['statistics'] = stats
            except Exception as e:
                status['scraper_error'] = str(e)
                
        return status


async def main():
    """Main function"""
    # Get phone number from environment
    phone_number = os.getenv('TELEGRAM_PHONE_NUMBER', '')
    if not phone_number:
        logger.error("TELEGRAM_PHONE_NUMBER not set in environment")
        return
        
    config = CollectorConfig(phone_number=phone_number)
    collector = TelegramIntelCollector(config)
    
    try:
        await collector.start()
        # Keep running until interrupted
        while collector.running:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        logger.info("Stopping collector...")
    finally:
        await collector.stop()


if __name__ == "__main__":
    if not SCRAPERS_AVAILABLE:
        print("Required scrapers not available. Please ensure telegram_document_scraper.py is available.")
        sys.exit(1)
        
    asyncio.run(main())
