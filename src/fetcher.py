import aiohttp
import asyncio
import feedparser
from loguru import logger
from typing import Dict, Any, Optional, List
from urllib.parse import urlparse
import time

class RSSFetcher:
    def __init__(self, feed_url: str, headers: Dict[str, str] = None):
        self.feed_url = feed_url
        self.headers = headers or {}
        self.domain = urlparse(feed_url).netloc
        self.retry_count = 0
        self.max_retries = 3
        self.retry_delay = 5  # seconds

    async def _make_request(self) -> Optional[str]:
        """Make HTTP request with retry logic."""
        last_error = None
        
        while self.retry_count < self.max_retries:
            try:
                async with aiohttp.ClientSession(headers=self.headers) as session:
                    async with session.get(self.feed_url) as response:
                        if response.status == 200:
                            return await response.text()
                        else:
                            last_error = f"HTTP {response.status}"
                            logger.warning(f"Attempt {self.retry_count + 1} failed: {last_error}")
            except Exception as e:
                last_error = str(e)
                logger.warning(f"Attempt {self.retry_count + 1} failed: {last_error}")
            
            self.retry_count += 1
            if self.retry_count < self.max_retries:
                await asyncio.sleep(self.retry_delay)
        
        logger.error(f"Failed to fetch {self.feed_url} after {self.max_retries} attempts. Last error: {last_error}")
        return None

    async def fetch_feed(self) -> Optional[Dict[str, Any]]:
        """Fetch and parse RSS feed asynchronously."""
        try:
            content = await self._make_request()
            if content is None:
                return None
                
            return feedparser.parse(content)
        except Exception as e:
            logger.error(f"Error parsing feed {self.feed_url}: {str(e)}")
            return None

    def extract_entries(self, feed_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract and normalize entries from feed data."""
        if not feed_data or 'entries' not in feed_data:
            logger.warning(f"No entries found in feed: {self.feed_url}")
            return []
            
        entries = []
        for entry in feed_data.entries:
            try:
                # Get content - try different possible fields
                content = ''
                if hasattr(entry, 'content'):
                    if isinstance(entry.content, list) and entry.content:
                        content = entry.content[0].get('value', '')
                elif hasattr(entry, 'summary'):
                    content = entry.summary
                
                # Get media content
                media_content = []
                if hasattr(entry, 'media_content'):
                    media_content = [m.get('url') for m in entry.media_content if m.get('url')]
                elif hasattr(entry, 'enclosures'):
                    media_content = [e.get('href') for e in entry.enclosures if e.get('href')]
                
                # Get published date (try different possible fields)
                published = ''
                for field in ['published_parsed', 'updated_parsed', 'created_parsed']:
                    if hasattr(entry, field) and getattr(entry, field):
                        published = getattr(entry, field)
                        break
                
                entry_data = {
                    'id': entry.get('id', ''),
                    'title': entry.get('title', 'Untitled'),
                    'link': entry.get('link', ''),
                    'published': published,
                    'author': entry.get('author', ''),
                    'summary': entry.get('summary', ''),
                    'content': content,
                    'media_content': media_content,
                    'source': self.domain,
                    'raw_entry': str(entry)  # Keep raw entry for debugging
                }
                entries.append(entry_data)
                
            except Exception as e:
                logger.error(f"Error processing entry: {str(e)}\nEntry: {entry}")
                continue
                
        return entries

    async def get_entries(self) -> List[Dict[str, Any]]:
        """Convenience method to fetch and extract entries in one call."""
        feed_data = await self.fetch_feed()
        if not feed_data:
            return []
        return self.extract_entries(feed_data)
