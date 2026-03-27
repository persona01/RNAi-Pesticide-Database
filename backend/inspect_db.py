import sqlite3
import os
from config import INSPECT_DB_PATH

def get_inspect_db():
    """获取审查数据库连接并自动初始化表结构"""
    initialize = not os.path.exists(INSPECT_DB_PATH)
    conn = sqlite3.connect(INSPECT_DB_PATH)
    conn.row_factory = sqlite3.Row
    
    if initialize:
        _init_tables(conn)
        
    return conn

def _init_tables(conn):
    """初始化 inspect.db 表结构"""
    tables = [
        """
        CREATE TABLE IF NOT EXISTS inspect_submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_file TEXT,
            category TEXT,
            status TEXT DEFAULT 'pending',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            submitted_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            reviewed_at DATETIME,
            review_note TEXT
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS inspect_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            submission_id INTEGER,
            record_index INTEGER,
            raw_extracted_json TEXT,
            mapped_db_json TEXT,
            FOREIGN KEY (submission_id) REFERENCES inspect_submissions (id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS inspect_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            submission_id INTEGER,
            file_name TEXT,
            file_path TEXT,
            mime_type TEXT,
            sha256 TEXT,
            FOREIGN KEY (submission_id) REFERENCES inspect_submissions (id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS inspect_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            submission_id INTEGER,
            action TEXT,
            operator TEXT,
            detail TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (submission_id) REFERENCES inspect_submissions (id)
        )
        """
    ]
    
    for table_sql in tables:
        conn.execute(table_sql)
        
    conn.commit()

# Ensure DB is created on import if it doesn't exist
if not os.path.exists(INSPECT_DB_PATH):
    conn = get_inspect_db()
    conn.close()
