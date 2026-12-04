import sqlite3
import os
import sys
from datetime import datetime
from typing import Dict, Any, List, Optional
from core.path_helper import get_db_path

DB_PATH = get_db_path()

def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _create_schema():
    conn = get_connection()
    try:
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
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS google_accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                account_label TEXT NOT NULL,
                profile_dir TEXT NOT NULL,
                status TEXT DEFAULT 'NOT CONNECTED',
                available_sites_json TEXT DEFAULT '[]',
                selected_site_title TEXT DEFAULT 'Create New Blank Site',
                selected_site_url TEXT DEFAULT '',
                publishing_enabled INTEGER DEFAULT 1,
                last_sync DATETIME
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS publishing_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                version_id INTEGER,
                source_content TEXT,
                target_brand TEXT,
                title_option TEXT,
                final_title TEXT,
                generated_content TEXT,
                account_id INTEGER,
                account_label TEXT,
                site_name TEXT,
                site_url TEXT,
                url_slug TEXT,
                published_url TEXT DEFAULT '',
                publish_date DATETIME,
                publish_status TEXT DEFAULT 'PENDING',
                error_details TEXT DEFAULT ''
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS saved_prompts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                prompt_name TEXT UNIQUE NOT NULL,
                prompt_text TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
    finally:
        conn.close()


def _backup_corrupt_db(db_path: str):
    """Moves a corrupt/non-database file aside so a clean SQLite DB can be initialized."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    for suffix in ("", "-wal", "-shm"):
        src = f"{db_path}{suffix}"
        if os.path.exists(src):
            dst = f"{db_path}.corrupt_{ts}{suffix}.bak"
            try:
                os.replace(src, dst)
            except Exception:
                try:
                    os.remove(src)
                except Exception:
                    pass


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    try:
        _create_schema()
    except sqlite3.DatabaseError:
        _backup_corrupt_db(DB_PATH)
        _create_schema()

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

def add_google_account(account_label: str, profile_dir: str) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO google_accounts (account_label, profile_dir, status, selected_site_title)
            VALUES (?, ?, 'NOT CONNECTED', 'Create New Blank Site')
        """, (account_label.strip(), profile_dir))
        conn.commit()
        return cursor.lastrowid

def get_google_accounts() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM google_accounts ORDER BY id ASC")
        rows = cursor.fetchall()
        return [dict(row) for row in rows]

def update_google_account(
    account_id: int,
    status: Optional[str] = None,
    available_sites_json: Optional[str] = None,
    selected_site_title: Optional[str] = None,
    selected_site_url: Optional[str] = None,
    publishing_enabled: Optional[int] = None,
    last_sync: Optional[str] = None,
) -> None:
    fields, values = [], []
    if status is not None:
        fields.append("status = ?")
        values.append(status)
    if available_sites_json is not None:
        fields.append("available_sites_json = ?")
        values.append(available_sites_json)
    if selected_site_title is not None:
        fields.append("selected_site_title = ?")
        values.append(selected_site_title)
    if selected_site_url is not None:
        fields.append("selected_site_url = ?")
        values.append(selected_site_url)
    if publishing_enabled is not None:
        fields.append("publishing_enabled = ?")
        values.append(publishing_enabled)
    if last_sync is not None:
        fields.append("last_sync = ?")
        values.append(last_sync)
    if not fields:
        return
    values.append(account_id)
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"UPDATE google_accounts SET {', '.join(fields)} WHERE id = ?", values)
        conn.commit()

def delete_google_account(account_id: int) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM google_accounts WHERE id = ?", (account_id,))
        conn.commit()

def add_publishing_record(
    version_id: int,
    source_content: str,
    target_brand: str,
    title_option: str,
    final_title: str,
    generated_content: str,
    account_id: int,
    account_label: str,
    site_name: str,
    site_url: str,
    url_slug: str,
) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO publishing_records (
                version_id, source_content, target_brand, title_option, final_title,
                generated_content, account_id, account_label, site_name, site_url,
                url_slug, publish_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING')
        """, (
            version_id, source_content, target_brand, title_option, final_title,
            generated_content, account_id, account_label, site_name, site_url, url_slug
        ))
        conn.commit()
        return cursor.lastrowid

def update_publishing_record(
    record_id: int,
    published_url: Optional[str] = None,
    publish_status: Optional[str] = None,
    error_details: Optional[str] = None,
    url_slug: Optional[str] = None,
    publish_date: Optional[str] = None,
) -> None:
    fields, values = [], []
    if published_url is not None:
        fields.append("published_url = ?")
        values.append(published_url)
    if publish_status is not None:
        fields.append("publish_status = ?")
        values.append(publish_status)
    if error_details is not None:
        fields.append("error_details = ?")
        values.append(error_details)
    if url_slug is not None:
        fields.append("url_slug = ?")
        values.append(url_slug)
    if publish_date is not None:
        fields.append("publish_date = ?")
        values.append(publish_date)
    if not fields:
        return
    values.append(record_id)
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"UPDATE publishing_records SET {', '.join(fields)} WHERE id = ?", values)
        conn.commit()

def get_publishing_records(limit: int = 200) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM publishing_records ORDER BY id DESC LIMIT ?", (limit,))
        rows = cursor.fetchall()
        return [dict(row) for row in rows]

def get_publishing_record_by_id(record_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM publishing_records WHERE id = ?", (record_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

def clear_publishing_records() -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM publishing_records")
        conn.commit()

def save_custom_prompt(prompt_name: str, prompt_text: str) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO saved_prompts (prompt_name, prompt_text)
            VALUES (?, ?)
            ON CONFLICT(prompt_name) DO UPDATE SET prompt_text = excluded.prompt_text
        """, (prompt_name.strip(), prompt_text.strip()))
        conn.commit()

def get_saved_prompts() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM saved_prompts ORDER BY prompt_name COLLATE NOCASE ASC")
        rows = cursor.fetchall()
        return [dict(row) for row in rows]

def delete_custom_prompt(prompt_name: str) -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM saved_prompts WHERE prompt_name = ?", (prompt_name.strip(),))
        conn.commit()

# Initialize DB when module loaded
init_db()
