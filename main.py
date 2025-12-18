#!/usr/bin/env python3
"""
Web Monitoring Tool

A production-ready tool to monitor web pages and RSS feeds, extract content,
and save it in an organized structure.
"""

import asyncio
import signal
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.absolute()
sys.path.append(str(PROJECT_ROOT))

# Local imports
from config.settings import (
    RSS_FEEDS, REQUEST_HEADERS, CHECK_INTERVAL_MINUTES,
    DATA_DIR, MEDIA_DIR, DB_PATH
)
from src.fetcher import RSSFetcher
from src.storage import StorageManager
from src.utils import (
    MediaDownloader, setup_logging, format_timestamp,
    create_backup, DownloadError
)

# Global variables
logger = setup_logging(DATA_DIR / 'monitor.log')
storage = StorageManager(DB_PATH)
downloader = MediaDownloader(MEDIA_DIR)

class WebMonitor:
    """Main web monitoring class that coordinates fetching and processing."""
    
    def __init__(self):
        self.running = False
        self.setup_signal_handlers()
        self.last_run = {}
    
    def setup_signal_handlers(self):
        """Set up signal handlers for graceful shutdown."""
        signal.signal(signal.SIGINT, self.handle_shutdown)
        signal.signal(signal.SIGTERM, self.handle_shutdown)
    
    def handle_shutdown(self, signum, frame):
        """Handle shutdown signals gracefully."""
        logger.info("Shutdown signal received. Stopping monitor...")
        self.running = False
    
    async def process_feed(self, feed_name: str, feed_url: str) -> Tuple[int, int]:
        """Process a single RSS feed and return (processed_count, total_count)."""
        logger.info(f"Processing feed: {feed_name}")
        
        try:
            # Initialize fetcher
            fetcher = RSSFetcher(feed_url, REQUEST_HEADERS)
            
            # Fetch and parse feed
            feed_data = await fetcher.fetch_feed()
            if not feed_data or not hasattr(feed_data, 'entries'):
                logger.error(f"No entries found in feed: {feed_name}")
                return 0, 0
            
            # Extract and process entries
            entries = fetcher.extract_entries(feed_data)
            logger.info(f"Found {len(entries)} entries in {feed_name}")
            
            # Process each entry
            processed = 0
            for entry in entries:
                try:
                    # Add metadata
                    entry['metadata'] = {
                        'feed_name': feed_name,
                        'fetched_at': datetime.utcnow().isoformat(),
                        'source_url': feed_url
                    }
                    
                    # Save to database
                    success, message = storage.save_post(entry)
                    if success:
                        processed += 1
                        logger.debug(f"Saved post: {entry.get('title', 'Untitled')}")
                    else:
                        logger.debug(f"Skipped post (already exists): {entry.get('title', 'Untitled')}")
                        
                except Exception as e:
                    logger.error(f"Error processing entry: {str(e)}\nEntry: {entry}")
            
            return processed, len(entries)
            
        except Exception as e:
            logger.error(f"Error processing feed {feed_name}: {str(e)}", exc_info=True)
            return 0, 0
    
    async def download_pending_media(self, batch_size: int = 10) -> Tuple[int, int]:
        """Download any pending media files."""
        try:
            # Get undownloaded media
            pending_media = storage.get_undownloaded_media(limit=batch_size)
            if not pending_media:
                return 0, 0
            
            logger.info(f"Downloading {len(pending_media)} media files...")
            
            # Download media files
            results = await downloader.download_media(
                pending_media,
                headers=REQUEST_HEADERS
            )
            
            # Update database with download results
            success_count = 0
            for result in results:
                if result.get('success') and 'local_path' in result:
                    storage.update_media_path(
                        result['post_id'],
                        result['url'],
                        result['local_path']
                    )
                    success_count += 1
            
            return success_count, len(results)
            
        except Exception as e:
            logger.error(f"Error downloading media: {str(e)}", exc_info=True)
            return 0, 0
    
    async def export_data(self):
        """Export data to CSV for analysis."""
        try:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            output_file = DATA_DIR / f'export_{timestamp}.csv'
            
            # Create backup of previous export if it exists
            latest_export = max(DATA_DIR.glob('export_*.csv'), default=None, key=lambda p: p.stat().st_mtime)
            if latest_export:
                create_backup(latest_export)
            
            # Export to CSV
            success, message = storage.export_to_csv(output_file)
            if success:
                logger.info(f"Exported data to {output_file}")
            else:
                logger.warning(f"Export failed: {message}")
                
        except Exception as e:
            logger.error(f"Error exporting data: {str(e)}", exc_info=True)
    
    async def run_once(self):
        """Run one complete monitoring cycle."""
        start_time = time.time()
        logger.info("Starting monitoring cycle...")
        
        try:
            # Process all feeds
            total_processed = 0
            total_entries = 0
            
            for feed_name, feed_url in RSS_FEEDS.items():
                processed, total = await self.process_feed(feed_name, feed_url)
                total_processed += processed
                total_entries += total
                
                # Small delay between feeds to be nice to servers
                await asyncio.sleep(1)
            
            # Download any new media
            dl_success, dl_total = await self.download_pending_media()
            
            # Export data
            await self.export_data()
            
            # Log results
            elapsed = time.time() - start_time
            logger.info(
                f"Monitoring cycle completed in {elapsed:.1f}s. "
                f"Processed {total_processed}/{total_entries} new posts. "
                f"Downloaded {dl_success}/{dl_total} media files."
            )
            
        except Exception as e:
            logger.error(f"Error in monitoring cycle: {str(e)}", exc_info=True)
    
    async def run(self):
        """Run the monitor continuously."""
        self.running = True
        logger.info("Web Monitor started")
        
        try:
            # Initial run
            await self.run_once()
            
            # Main loop
            while self.running:
                try:
                    # Calculate sleep time until next interval
                    now = datetime.now()
                    next_run = now + timedelta(minutes=CHECK_INTERVAL_MINUTES)
                    sleep_seconds = (next_run - now).total_seconds()
                    
                    # Sleep in small chunks to allow for graceful shutdown
                    while sleep_seconds > 0 and self.running:
                        await asyncio.sleep(min(5, sleep_seconds))
                        sleep_seconds = (next_run - datetime.now()).total_seconds()
                    
                    # Run monitoring cycle
                    if self.running:
                        await self.run_once()
                
                except asyncio.CancelledError:
                    logger.info("Monitoring task cancelled")
                    break
                except Exception as e:
                    logger.error(f"Unexpected error in main loop: {str(e)}", exc_info=True)
                    # Prevent tight loop on repeated errors
                    await asyncio.sleep(60)
        
        finally:
            logger.info("Web Monitor stopped")

def main():
    """Main entry point."""
    # Create data directories
    for directory in [DATA_DIR, MEDIA_DIR]:
        directory.mkdir(parents=True, exist_ok=True)
    
    # Initialize and run the monitor
    monitor = WebMonitor()
    
    try:
        asyncio.run(monitor.run())
    except KeyboardInterrupt:
        logger.info("Shutdown requested by user")
    except Exception as e:
        logger.critical(f"Fatal error: {str(e)}", exc_info=True)
        return 1
    
    return 0

if __name__ == "__main__":
    sys.exit(main())
