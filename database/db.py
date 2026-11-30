import sqlite3
import os
import sys
from typing import Dict, Any, List, Optional
from core.path_helper import get_db_path

DB_PATH = get_db_path()

def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS task_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                keyword TEXT,
                structure_used TEXT,
                phone_number TEXT,
                whatsapp_link TEXT,
                published_url TEXT,
                status TEXT,
                error_message TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS brand_versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                source_brand TEXT,
                target_brand TEXT,
                generation_mode TEXT,
                title_option TEXT,
                source_title TEXT,
                source_content TEXT,
                final_title TEXT,
                final_content TEXT,
                approval_status TEXT DEFAULT 'PENDING',
                account_id INTEGER,
                site_name TEXT,
                url_slug TEXT,
                published_url TEXT,
                publish_status TEXT DEFAULT 'PENDING',
                error_details TEXT DEFAULT ''
            )
        """)
        conn.commit()

def get_setting(key: str, default: str = "") -> str:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
        row = cursor.fetchone()
        return row["value"] if row else default

def set_setting(key: str, value: str):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """, (key, value))
        conn.commit()

def get_all_settings() -> Dict[str, str]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT key, value FROM settings")
        rows = cursor.fetchall()
        return {row["key"]: row["value"] for row in rows}

def save_settings(settings_dict: Dict[str, str]):
    with get_connection() as conn:
        cursor = conn.cursor()
        for k, v in settings_dict.items():
            cursor.execute("""
                INSERT INTO settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """, (k, v))
        conn.commit()

def add_task_history(
    keyword: str,
    structure_used: str,
    phone_number: str = "",
    whatsapp_link: str = "",
    published_url: str = "",
    status: str = "COMPLETED",
    error_message: str = ""
) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO task_history (keyword, structure_used, phone_number, whatsapp_link, published_url, status, error_message)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (keyword, structure_used, phone_number, whatsapp_link, published_url, status, error_message))
        conn.commit()
        return cursor.lastrowid

def get_task_history(limit: int = 50) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM task_history ORDER BY id DESC LIMIT ?", (limit,))
        rows = cursor.fetchall()
        return [dict(row) for row in rows]

def save_brand_version(
    source_brand: str,
    target_brand: str,
    generation_mode: str,
    title_option: str,
    source_title: str,
    source_content: str,
    final_title: str,
    final_content: str,
    approval_status: str = "PENDING",
) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO brand_versions (
                source_brand, target_brand, generation_mode, title_option,
                source_title, source_content, final_title, final_content, approval_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            source_brand, target_brand, generation_mode, title_option,
            source_title, source_content, final_title, final_content, approval_status
        ))
        conn.commit()
        return cursor.lastrowid

def update_brand_version(
    version_id: int,
    final_title: Optional[str] = None,
    final_content: Optional[str] = None,
    approval_status: Optional[str] = None,
) -> None:
    fields, values = [], []
    if final_title is not None:
        fields.append("final_title = ?")
        values.append(final_title)
    if final_content is not None:
        fields.append("final_content = ?")
        values.append(final_content)
    if approval_status is not None:
        fields.append("approval_status = ?")
        values.append(approval_status)
    if not fields:
        return
    values.append(version_id)
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"UPDATE brand_versions SET {', '.join(fields)} WHERE id = ?", values)
        conn.commit()

def get_brand_versions(limit: int = 100) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM brand_versions ORDER BY id DESC LIMIT ?", (limit,))
        rows = cursor.fetchall()
        return [dict(row) for row in rows]

def clear_brand_versions() -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM brand_versions")
        conn.commit()

# Initialize DB when module loaded
init_db()
