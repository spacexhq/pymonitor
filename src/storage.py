import sqlite3
import json
import os
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple
from loguru import logger

class StorageManager:
    def __init__(self, db_path: str):
        """Initialize storage manager with SQLite database path."""
        self.db_path = Path(db_path)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        """Create a new database connection."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        """Initialize database with required tables if they don't exist."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Enable foreign key constraints
            cursor.execute('PRAGMA foreign_keys = ON')
            
            # Create posts table
            cursor.execute('''
            CREATE TABLE IF NOT EXISTS posts (
                id TEXT PRIMARY KEY,
                source TEXT NOT NULL,
                title TEXT,
                content TEXT,
                url TEXT NOT NULL,
                author TEXT,
                published_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                metadata TEXT,
                UNIQUE(id, source)
            )
            ''')
            
            # Create media table
            cursor.execute('''
            CREATE TABLE IF NOT EXISTS media (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id TEXT NOT NULL,
                url TEXT NOT NULL,
                media_type TEXT,
                local_path TEXT,
                downloaded BOOLEAN DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (post_id) REFERENCES posts (id) ON DELETE CASCADE,
                UNIQUE(post_id, url)
            )
            ''')
            
            # Create indexes for better query performance
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_posts_source ON posts(source)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_posts_published ON posts(published_at)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_media_post_id ON media(post_id)')
            
            conn.commit()

    def post_exists(self, post_id: str, source: str) -> bool:
        """Check if a post already exists in the database."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                'SELECT 1 FROM posts WHERE id = ? AND source = ?', 
                (post_id, source)
            )
            return cursor.fetchone() is not None

    def save_post(self, post_data: Dict[str, Any]) -> Tuple[bool, str]:
        """
        Save post data to the database.
        Returns (success: bool, message: str)
        """
        if not all(k in post_data for k in ['id', 'source']):
            return False, "Missing required fields: id and source are required"
            
        if self.post_exists(post_data['id'], post_data['source']):
            return False, f"Post {post_data['id']} already exists"
            
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                
                # Prepare post data
                published_at = post_data.get('published')
                if isinstance(published_at, (list, tuple)) and len(published_at) >= 6:
                    # Convert time.struct_time to ISO format string
                    published_at = datetime(*published_at[:6]).isoformat()
                elif not isinstance(published_at, str):
                    published_at = datetime.utcnow().isoformat()
                
                # Insert or update post
                cursor.execute('''
                INSERT OR REPLACE INTO posts 
                (id, source, title, content, url, author, published_at, metadata, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ''', (
                    post_data['id'],
                    post_data.get('source', ''),
                    post_data.get('title', ''),
                    post_data.get('content', ''),
                    post_data.get('link', ''),
                    post_data.get('author', ''),
                    published_at,
                    json.dumps(post_data.get('metadata', {}))
                ))
                
                # Save media references
                media_urls = post_data.get('media_content', [])
                if media_urls:
                    media_data = [
                        (post_data['id'], url, self._get_media_type(url), '', 0)
                        for url in media_urls if url
                    ]
                    
                    cursor.executemany('''
                    INSERT OR IGNORE INTO media 
                    (post_id, url, media_type, local_path, downloaded)
                    VALUES (?, ?, ?, ?, ?)
                    ''', media_data)
                
                conn.commit()
                return True, f"Saved post {post_data['id']}"
                
        except sqlite3.Error as e:
            logger.error(f"Database error saving post {post_data.get('id')}: {str(e)}")
            return False, f"Database error: {str(e)}"
        except Exception as e:
            logger.error(f"Error saving post {post_data.get('id')}: {str(e)}")
            return False, f"Error: {str(e)}"

    def update_media_path(self, post_id: str, media_url: str, local_path: str) -> bool:
        """Update the local path for a downloaded media file."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                UPDATE media 
                SET local_path = ?, 
                    downloaded = 1,
                    updated_at = CURRENT_TIMESTAMP
                WHERE post_id = ? AND url = ?
                ''', (str(local_path), post_id, media_url))
                
                conn.commit()
                return cursor.rowcount > 0
                
        except sqlite3.Error as e:
            logger.error(f"Error updating media path: {str(e)}")
            return False

    def get_undownloaded_media(self, limit: int = 10) -> List[Dict]:
        """Get a list of media files that haven't been downloaded yet."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                SELECT m.id, m.post_id, m.url, m.media_type, p.source
                FROM media m
                JOIN posts p ON m.post_id = p.id
                WHERE m.downloaded = 0
                ORDER BY p.published_at DESC
                LIMIT ?
                ''', (limit,))
                
                return [dict(row) for row in cursor.fetchall()]
                
        except sqlite3.Error as e:
            logger.error(f"Error getting undownloaded media: {str(e)}")
            return []

    def export_to_csv(self, output_path: str) -> Tuple[bool, str]:
        """
        Export posts to a CSV file.
        Returns (success: bool, message: str)
        """
        try:
            import pandas as pd
            
            with self._get_connection() as conn:
                # Get posts with media count
                query = '''
                SELECT p.*, 
                       (SELECT COUNT(*) FROM media m WHERE m.post_id = p.id) as media_count,
                       GROUP_CONCAT(m.url, '|') as media_urls
                FROM posts p
                LEFT JOIN media m ON p.id = m.post_id
                GROUP BY p.id
                ORDER BY p.published_at DESC
                '''
                
                df = pd.read_sql_query(query, conn)
                
                # Convert timestamp columns
                for col in ['published_at', 'created_at', 'updated_at']:
                    if col in df.columns:
                        df[col] = pd.to_datetime(df[col])
                
                # Export to CSV
                df.to_csv(output_path, index=False, encoding='utf-8')
                
                return True, f"Exported {len(df)} posts to {output_path}"
                
        except ImportError:
            return False, "Pandas is required for CSV export. Install with: pip install pandas"
        except Exception as e:
            logger.error(f"Error exporting to CSV: {str(e)}")
            return False, f"Error: {str(e)}"

    @staticmethod
    def _get_media_type(url: str) -> str:
        """Determine media type from URL."""
        if not url:
            return 'unknown'
            
        url = url.lower()
        if any(ext in url for ext in ['.jpg', '.jpeg', '.png', '.gif', '.webp']):
            return 'image'
        elif any(ext in url for ext in ['.mp4', '.webm', '.mov', '.avi', '.mkv']):
            return 'video'
        elif any(ext in url for ext in ['.mp3', '.wav', '.ogg', '.m4a']):
            return 'audio'
        return 'unknown'
