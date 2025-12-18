import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Base directory
BASE_DIR = Path(__file__).parent.parent

# Data directories
DATA_DIR = BASE_DIR / "data"
MEDIA_DIR = DATA_DIR / "media"
DB_PATH = DATA_DIR / "monitor.db"

# Create directories if they don't exist
for directory in [DATA_DIR, MEDIA_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

# RSS feed configuration
RSS_FEEDS = {
    "rss_app": "https://rss.app/feeds/4x8i3zqdsGpE77ut.xml"
}

# Request settings
REQUEST_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
}

# Monitoring settings
CHECK_INTERVAL_MINUTES = 15
MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds
