import os
import aiohttp
import aiofiles
import asyncio
import mimetypes
import time
from pathlib import Path
from urllib.parse import urlparse, unquote
from typing import Optional, Dict, Any, List, Tuple
from loguru import logger
from tqdm.asyncio import tqdm_asyncio

# Initialize mimetypes
mimetypes.init()

class DownloadError(Exception):
    """Custom exception for download errors."""
    pass

class MediaDownloader:
    """Handles downloading of media files with retry logic and progress tracking."""
    
    def __init__(self, download_dir: Path, max_retries: int = 3, timeout: int = 30):
        """Initialize the downloader with configuration."""
        self.download_dir = download_dir
        self.max_retries = max_retries
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.semaphore = asyncio.Semaphore(5)  # Limit concurrent downloads
        
        # Create download directory if it doesn't exist
        self.download_dir.mkdir(parents=True, exist_ok=True)
    
    async def _get_filename_from_url(self, url: str, content_type: str = '') -> str:
        """Generate a safe filename from URL and content type."""
        # Extract filename from URL
        parsed = urlparse(url)
        path = unquote(parsed.path)
        filename = Path(path).name.strip()
        
        # If no filename in URL, use a hash of the URL
        if not filename or len(filename) < 3:
            filename = f"file_{hash(url)}"
        
        # Clean filename
        filename = "".join(c if c.isalnum() or c in '._- ' else '_' for c in filename)
        
        # Add extension if missing
        if '.' not in filename and content_type:
            ext = mimetypes.guess_extension(content_type) or ''
            if ext:
                filename += ext
        
        return filename.strip()
    
    async def _download_file(self, session: aiohttp.ClientSession, url: str, 
                           output_path: Path, headers: Optional[Dict] = None) -> bool:
        """Download a single file with retry logic."""
        last_error = None
        
        for attempt in range(self.max_retries):
            try:
                async with session.get(url, headers=headers, timeout=self.timeout) as response:
                    if response.status != 200:
                        raise DownloadError(f"HTTP {response.status}")
                    
                    # Get content length for progress bar
                    total_size = int(response.headers.get('content-length', 0))
                    
                    # Create parent directories if they don't exist
                    output_path.parent.mkdir(parents=True, exist_ok=True)
                    
                    # Download with progress bar
                    with tqdm_asyncio(
                        total=total_size if total_size > 0 else None,
                        unit='B',
                        unit_scale=True,
                        unit_divisor=1024,
                        desc=f"Downloading {output_path.name}",
                        disable=total_size == 0
                    ) as pbar:
                        async with aiofiles.open(output_path, 'wb') as f:
                            async for chunk in response.content.iter_chunked(8192):
                                await f.write(chunk)
                                pbar.update(len(chunk))
                    
                    # Verify file was downloaded
                    if output_path.exists() and output_path.stat().st_size > 0:
                        return True
                    
                    raise DownloadError("Downloaded file is empty")
                    
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
                last_error = str(e)
                logger.warning(f"Attempt {attempt + 1} failed for {url}: {last_error}")
                
                # Clean up partial download
                if output_path.exists():
                    try:
                        output_path.unlink()
                    except OSError:
                        pass
                
                # Exponential backoff
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(2 ** attempt)
        
        logger.error(f"Failed to download {url} after {self.max_retries} attempts: {last_error}")
        return False
    
    async def download_media(self, media_items: List[Dict], 
                           headers: Optional[Dict] = None) -> List[Dict]:
        """
        Download multiple media files with progress tracking.
        
        Args:
            media_items: List of dicts containing 'url' and 'post_id'
            headers: Optional HTTP headers
            
        Returns:
            List of dicts with download results
        """
        if not media_items:
            return []
        
        results = []
        
        async def process_item(item: Dict) -> Dict:
            url = item.get('url')
            if not url:
                return {**item, 'success': False, 'error': 'No URL provided'}
            
            async with self.semaphore:
                try:
                    # Get content type first
                    content_type = ''
                    async with aiohttp.ClientSession() as session:
                        async with session.head(url, headers=headers, allow_redirects=True) as resp:
                            content_type = resp.headers.get('Content-Type', '')
                            # If content type is HTML, it's probably not a direct media URL
                            if 'text/html' in content_type:
                                return {
                                    **item,
                                    'success': False,
                                    'error': f'URL points to HTML content, not a media file',
                                    'content_type': content_type
                                }
                    
                    # Generate safe filename
                    filename = await self._get_filename_from_url(url, content_type)
                    post_dir = self.download_dir / str(item.get('post_id', 'unknown'))
                    output_path = post_dir / filename
                    
                    # Skip if file already exists and has content
                    if output_path.exists() and output_path.stat().st_size > 0:
                        return {
                            **item,
                            'success': True,
                            'local_path': str(output_path),
                            'skipped': True
                        }
                    
                    # Download the file
                    async with aiohttp.ClientSession() as session:
                        success = await self._download_file(
                            session, url, output_path, headers
                        )
                    
                    if success:
                        return {
                            **item,
                            'success': True,
                            'local_path': str(output_path),
                            'content_type': content_type
                        }
                    else:
                        return {
                            **item,
                            'success': False,
                            'error': f'Failed after {self.max_retries} attempts'
                        }
                        
                except Exception as e:
                    logger.error(f"Error downloading {url}: {str(e)}")
                    return {
                        **item,
                        'success': False,
                        'error': str(e)
                    }
        
        # Process downloads concurrently
        tasks = [process_item(item) for item in media_items]
        results = await asyncio.gather(*tasks, return_exceptions=False)
        
        return results


def setup_logging(log_file: Optional[Path] = None, level: str = "INFO"):
    """Configure logging with loguru."""
    from loguru import logger
    import sys
    
    # Remove default handler
    logger.remove()
    
    # Add stderr handler
    logger.add(
        sys.stderr,
        level=level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
              "<level>{level: <8}</level> | "
              "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>"
    )
    
    # Add file handler if path is provided
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        logger.add(
            log_file,
            rotation="10 MB",
            retention="30 days",
            level=level,
            enqueue=True,
            backtrace=True,
            diagnose=True,
            format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} - {message}"
        )
    
    return logger


def format_timestamp(timestamp: Any) -> str:
    """Format various timestamp formats to ISO format."""
    if not timestamp:
        return datetime.utcnow().isoformat()
    
    if isinstance(timestamp, (int, float)):
        # Handle Unix timestamps
        return datetime.utcfromtimestamp(timestamp).isoformat()
    elif isinstance(timestamp, (list, tuple)) and len(timestamp) >= 6:
        # Handle time.struct_time
        return datetime(*timestamp[:6]).isoformat()
    elif isinstance(timestamp, str):
        # Try to parse string timestamp
        try:
            # Try ISO format
            return datetime.fromisoformat(timestamp.replace('Z', '+00:00')).isoformat()
        except ValueError:
            try:
                # Try common formats
                for fmt in [
                    '%Y-%m-%d %H:%M:%S',
                    '%Y-%m-%dT%H:%M:%S',
                    '%Y/%m/%d %H:%M:%S',
                    '%a, %d %b %Y %H:%M:%S %z',
                    '%a, %d %b %Y %H:%M:%S %Z',
                ]:
                    try:
                        dt = datetime.strptime(timestamp, fmt)
                        return dt.isoformat()
                    except ValueError:
                        continue
            except Exception:
                pass
    
    # Fallback to current time
    return datetime.utcnow().isoformat()


def create_backup(file_path: Path, max_backups: int = 5) -> bool:
    """Create a timestamped backup of a file."""
    try:
        if not file_path.exists():
            return False
            
        # Create backup directory if it doesn't exist
        backup_dir = file_path.parent / 'backups'
        backup_dir.mkdir(exist_ok=True)
        
        # Create timestamped backup
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_path = backup_dir / f"{file_path.stem}_{timestamp}{file_path.suffix}"
        
        import shutil
        shutil.copy2(file_path, backup_path)
        
        # Clean up old backups
        backups = sorted(backup_dir.glob(f"{file_path.stem}_*{file_path.suffix}"))
        for old_backup in backups[:-(max_backups - 1) if max_backups > 1 else None]:
            try:
                old_backup.unlink()
            except OSError:
                pass
                
        return True
        
    except Exception as e:
        logger.error(f"Error creating backup of {file_path}: {str(e)}")
        return False
