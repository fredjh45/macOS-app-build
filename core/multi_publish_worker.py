"""
Multi-Account Google Sites Publishing Worker (Phase 4).
Distributes approved brand versions across enabled Google Accounts and selected Sites,
isolating failures per account so remaining accounts continue publishing.
"""

import random
import re
import string
from datetime import datetime
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QThread, Signal

from core.sites_engine import GoogleSitesAutomator
from database.db import (
    add_publishing_record,
    update_publishing_record,
    get_google_accounts,
)


def make_url_slug(title: str, mode: str = "Title-Based Slug") -> str:
    if mode == "Random Slug":
        rand = "".join(random.choices(string.ascii_lowercase + string.digits, k=8))
        return f"site-{rand}"
    base = re.sub(r"[^a-z0-9]+", "-", (title or "page").lower()).strip("-")[:20]
    suffix = datetime.now().strftime("%d%H%M")
    return f"{base or 'page'}-{suffix}"[:28].strip("-")


class MultiAccountPublishWorker(QThread):
    log_signal = Signal(str)
    progress_signal = Signal(int, int, str)
    record_updated_signal = Signal(int)
    finished_signal = Signal(int, int, str)

    def __init__(
        self,
        jobs: List[Dict[str, Any]],
        headless: bool = True,
        theme_name: str = "Simple",
        title_size: str = "Large (Default)",
        parent=None,
    ):
        super().__init__(parent)
        self.jobs = jobs
        self.headless = headless
        self.theme_name = theme_name or "Simple"
        self.title_size = title_size or "Large (Default)"
        self._running = True

    def stop(self):
        self._running = False
        self.log_signal.emit("[HALT] Stop requested...")

    def run(self):
        total = len(self.jobs)
        success_count = 0
        fail_count = 0

        # Group jobs by account_id to minimize browser relaunches per account
        accounts_by_id = {a["id"]: a for a in get_google_accounts()}

        for idx, job in enumerate(self.jobs):
            if not self._running:
                break

            rec_id = job["record_id"]
            acc_id = job["account_id"]
            acc = accounts_by_id.get(acc_id)
            brand = job["target_brand"]
            title = job["final_title"]

            self.progress_signal.emit(idx + 1, total, f"Publishing ({idx+1}/{total}): {brand} -> {job['site_name']}")
            self.log_signal.emit(f"[PUBLISH] Starting '{brand}' on account '{job['account_label']}' ({job['site_name']})...")

            if not acc:
                err = "Google Account record no longer exists."
                update_publishing_record(
                    rec_id,
                    publish_status="FAILED",
                    error_details=err,
                    publish_date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                )
                fail_count += 1
                self.record_updated_signal.emit(rec_id)
                continue

            automator = None
            try:
                automator = GoogleSitesAutomator(
                    log_callback=self.log_signal.emit,
                    profile_dir=acc["profile_dir"],
                )
                automator.launch_browser(headless=self.headless)
                pub_url = automator.publish_brand_page(
                    final_title=title,
                    final_content=job["generated_content"],
                    url_slug=job["url_slug"],
                    site_title=job["site_name"],
                    site_url=job["site_url"],
                    theme_name=self.theme_name,
                    title_size=self.title_size,
                )
                if pub_url:
                    update_publishing_record(
                        rec_id,
                        published_url=pub_url,
                        publish_status="SUCCESS",
                        error_details="",
                        publish_date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    )
                    success_count += 1
                    self.log_signal.emit(f"[SUCCESS] Published '{brand}' -> {pub_url}")
                else:
                    raise RuntimeError("Publish completed but live URL could not be captured.")
            except Exception as e:
                err_msg = str(e)
                update_publishing_record(
                    rec_id,
                    publish_status="FAILED",
                    error_details=err_msg,
                    publish_date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                )
                fail_count += 1
                self.log_signal.emit(f"[FAILED] '{brand}' on '{job['account_label']}': {err_msg} (Continuing remaining accounts...)")
            finally:
                if automator:
                    try:
                        automator.close()
                    except Exception:
                        pass
                self.record_updated_signal.emit(rec_id)

        summary = f"Campaign finished: {success_count} Success, {fail_count} Failed out of {total}."
        self.finished_signal.emit(success_count, fail_count, summary)
