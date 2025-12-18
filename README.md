# Web Content Monitor

A production-ready Python tool that automatically monitors web pages and RSS feeds, extracts content, and saves it in an organized structure.

## 📋 Table of Contents
- [Features](#-features)
- [Project Structure](#-project-structure)
- [Setup](#-setup)
- [Configuration](#-configuration)
- [Usage](#-usage)
- [Understanding the Data](#-understanding-the-data)
- [Troubleshooting](#-troubleshooting)
- [Extending the Project](#-extending-the-project)
- [License](#-license)

## ✨ Features

- **RSS Feed Monitoring**: Fetches and parses RSS/Atom feeds
- **Content Extraction**: Extracts text, images, and video URLs
- **Media Downloading**: Downloads media files with progress tracking
- **Data Storage**: Stores content in SQLite database and organized file structure
- **Scheduled Monitoring**: Runs continuously with configurable intervals
- **Error Handling**: Robust error handling and retry mechanisms
- **Logging**: Comprehensive logging for monitoring and debugging
- **Data Export**: Export data to CSV for analysis

## 📁 Project Structure

```
web_monitor/
├── config/               # Configuration files
│   └── settings.py      # Application settings and configurations
│
├── data/                # All application data (created at runtime)
│   ├── media/           # Downloaded media files
│   ├── backups/         # Automatic backups of exports
│   ├── monitor.db       # SQLite database
│   └── monitor.log      # Application logs
│
├── src/                 # Source code
│   ├── fetcher.py      # RSS feed fetching and parsing
│   ├── storage.py      # Database and file storage operations
│   └── utils.py        # Utility functions and helpers
│
├── main.py             # Main application entry point
└── requirements.txt    # Python dependencies
```

## 🛠️ Setup

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd web_monitor
   ```

2. **Create a virtual environment** (recommended)
   ```bash
   python -m venv venv
   # On Windows:
   .\venv\Scripts\activate
   # On macOS/Linux:
   source venv/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

## ⚙️ Configuration

Edit `config/settings.py` to configure:

```python
# RSS feeds to monitor
RSS_FEEDS = {
    "example_feed": "https://example.com/feed.xml",
    "another_feed": "https://another-site.com/rss"
}

# Request headers (for bypassing basic bot protection)
REQUEST_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ..."
}

# Monitoring interval in minutes
CHECK_INTERVAL_MINUTES = 15

# Data storage locations
DATA_DIR = Path(__file__).parent.parent / "data"
MEDIA_DIR = DATA_DIR / "media"
DB_PATH = DATA_DIR / "monitor.db"
```

## 🚀 Usage

### Running the Monitor

```bash
# Start the monitor
python main.py

# Run once (without continuous monitoring)
python main.py --once

# Run with debug logging
python main.py --log-level DEBUG
```

### Viewing Data

1. **Database Access**
   ```bash
   # Open SQLite console
   sqlite3 data/monitor.db
   
   # Example queries
   .tables                        # List all tables
   SELECT * FROM posts LIMIT 5;   # View recent posts
   SELECT * FROM media LIMIT 5;   # View media entries
   ```

2. **Viewing Logs**
   ```bash
   # View the log file
   cat data/monitor.log
   
   # Follow the log in real-time (Linux/macOS)
   tail -f data/monitor.log
   ```

3. **Exporting Data**
   - CSV exports are automatically created in the `data` directory
   - Format: `export_YYYYMMDD_HHMMSS.csv`

## 📊 Understanding the Data

### Database Schema

#### `posts` Table
- `id`: Unique identifier for each post
- `source`: Source feed identifier
- `title`: Post title
- `content`: Full post content (HTML)
- `url`: Original post URL
- `author`: Post author (if available)
- `published_at`: Publication timestamp
- `created_at`: When the post was added to the database
- `metadata`: JSON metadata (source, fetch time, etc.)

#### `media` Table
- `id`: Unique identifier
- `post_id`: Reference to the parent post
- `url`: Original media URL
- `media_type`: Type of media (image/video/audio)
- `local_path`: Path to downloaded file (if downloaded)
- `downloaded`: Boolean indicating download status

### File Structure

```
data/
  ├── media/
  │   ├── {post_id_1}/
  │   │   ├── image1.jpg
  │   │   └── video1.mp4
  │   └── {post_id_2}/
  │       └── image2.png
  ├── backups/
  │   └── export_20250101_120000.csv
  ├── export_20250101_130000.csv
  └── monitor.db
```

## 🐛 Troubleshooting

### Common Issues

1. **Missing Dependencies**
   ```bash
   # If you get import errors, make sure to install requirements
   pip install -r requirements.txt
   ```

2. **Permission Issues**
   ```bash
   # If you get permission errors, ensure the data directory is writable
   chmod -R 755 data/
   ```

3. **Database Locked**
   - Make sure only one instance of the application is running
   - Delete the database file if it becomes corrupted

### Viewing Logs
Check `data/monitor.log` for detailed error messages and operation logs.

## 🛠 Extending the Project

### Adding New Feed Types
1. Create a new fetcher class in `src/fetchers/`
2. Implement the required methods (similar to `RSSFetcher`)
3. Update the main application to use your new fetcher

### Adding Notifications
1. Create a new module in `src/notifications/`
2. Implement notification methods (email, Slack, etc.)
3. Add them to the monitoring loop in `main.py`

### Web Interface
You could extend this project with a web interface using Flask or FastAPI to:
- View recent posts
- Manage feeds
- Search content
- Configure monitoring settings

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- Built with Python 3.10+
- Uses [aiohttp](https://docs.aiohttp.org/) for async HTTP requests
- [feedparser](https://pythonhosted.org/feedparser/) for RSS/Atom parsing
- [loguru](https://github.com/Delgan/loguru) for logging

---

Created with ❤️ by [Your Name]
