"""
Publishing Records & Multi-Account Campaign Dashboard Tab (Phase 4).
Displays all publishing records with Source Content, Target Brand, Title Option, Final Title,
Generated Content, Account, Site, URL Slug, Final URL, Date, Status, Error Details, and Retry.
"""

import csv
from datetime import datetime
from typing import Any, Dict, List, Optional
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QGroupBox, QComboBox, QCheckBox, QProgressBar, QTableWidget,
    QTableWidgetItem, QHeaderView, QMessageBox, QPlainTextEdit,
    QSplitter, QLineEdit, QFileDialog
)
from PySide6.QtCore import Qt

from core.multi_publish_worker import MultiAccountPublishWorker, make_url_slug
from database.db import (
    get_brand_versions,
    get_google_accounts,
    add_publishing_record,
    get_publishing_records,
    get_publishing_record_by_id,
    update_publishing_record,
    clear_publishing_records,
)


class DashboardTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.worker: Optional[MultiAccountPublishWorker] = None
        self._records_cache: Dict[int, Dict[str, Any]] = {}
        self._init_ui()
        self.refresh_dashboard()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        # Top Campaign Runner Controls
        ctrl_box = QGroupBox("Automatic Multi-Account Publishing Campaign")
        ctrl_layout = QHBoxLayout(ctrl_box)
        ctrl_layout.setSpacing(10)

        self.slug_mode_combo = QComboBox()
        self.slug_mode_combo.addItems(["Title-Based Slug", "Random Slug"])

        self.dist_mode_combo = QComboBox()
        self.dist_mode_combo.addItems([
            "Distribute (Round-Robin across Enabled Accounts)",
            "Publish All Approved Brands to Every Enabled Account",
        ])

        self.theme_combo = QComboBox()
        self.theme_combo.addItems([
            "Simple",
            "Aristotle",
            "Diplomat",
            "Vision",
            "Level",
            "Impression",
        ])
        self.theme_combo.setToolTip("Select Google Sites Theme (Default: Simple)")

        self.title_size_combo = QComboBox()
        self.title_size_combo.addItems([
            "Large (Default)",
            "Small (24)",
        ])
        self.title_size_combo.setToolTip("Select Header Title Size: Large (Default) or Small (24)")

        self.headless_cb = QCheckBox("Background (Headless)")
        self.headless_cb.setChecked(True)

        self.publish_btn = QPushButton("Publish Approved Brands")
        self.publish_btn.setStyleSheet("background-color: #9ece6a; color: #15161e; font-weight: bold; padding: 8px 16px; border-radius: 6px;")
        self.publish_btn.clicked.connect(self._start_campaign)

        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setEnabled(False)
        self.stop_btn.setStyleSheet("background-color: #f7768e; color: #15161e; font-weight: bold; padding: 8px 14px; border-radius: 6px;")
        self.stop_btn.clicked.connect(self._stop_campaign)

        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.refresh_dashboard)

        ctrl_layout.addWidget(QLabel("Slug:"))
        ctrl_layout.addWidget(self.slug_mode_combo)
        ctrl_layout.addWidget(QLabel("Distribution:"))
        ctrl_layout.addWidget(self.dist_mode_combo, 1)
        ctrl_layout.addWidget(QLabel("Theme:"))
        ctrl_layout.addWidget(self.theme_combo)
        ctrl_layout.addWidget(QLabel("Title Size:"))
        ctrl_layout.addWidget(self.title_size_combo)
        ctrl_layout.addWidget(self.headless_cb)
        ctrl_layout.addWidget(self.publish_btn)
        ctrl_layout.addWidget(self.stop_btn)
        ctrl_layout.addWidget(self.refresh_btn)
        layout.addWidget(ctrl_box)

        # Progress Row + Export CSV / Clear Data
        prog_row = QHBoxLayout()
        self.status_lbl = QLabel("Approve brand versions in Multi-Brand Studio and enable Google Accounts to publish.")
        self.status_lbl.setStyleSheet("color: #7aa2f7; font-weight: bold; font-size: 12px;")

        self.export_csv_btn = QPushButton("Export CSV")
        self.export_csv_btn.setStyleSheet("background-color: #2ac3de; color: #15161e; font-weight: bold; padding: 6px 14px; border-radius: 5px;")
        self.export_csv_btn.clicked.connect(lambda: self.export_csv())

        self.clear_data_btn = QPushButton("Clear Data")
        self.clear_data_btn.setStyleSheet("background-color: #414868; color: #c0caf5; font-weight: bold; padding: 6px 14px; border-radius: 5px;")
        self.clear_data_btn.clicked.connect(self._clear_data)

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(200)
        prog_row.addWidget(self.status_lbl, 1)
        prog_row.addWidget(self.export_csv_btn)
        prog_row.addWidget(self.clear_data_btn)
        prog_row.addWidget(self.progress_bar)
        layout.addLayout(prog_row)

        # Records Table + Inspector Splitter
        splitter = QSplitter(Qt.Vertical)

        self.table = QTableWidget(0, 11)
        self.table.setHorizontalHeaderLabels([
            "ID", "Target Brand", "Title Option", "Final Title",
            "Google Account", "Google Site", "URL Slug",
            "Published URL", "Date", "Status", "Action"
        ])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        header.setSectionResizeMode(7, QHeaderView.Stretch)
        header.setSectionResizeMode(10, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.itemSelectionChanged.connect(self._on_row_selected)
        splitter.addWidget(self.table)

        # Bottom Detail Inspector + Live Log
        bottom_split = QSplitter(Qt.Horizontal)

        detail_box = QGroupBox("Record Details (Source, Generated Content & Error)")
        d_layout = QVBoxLayout(detail_box)
        self.detail_url_edit = QLineEdit()
        self.detail_url_edit.setReadOnly(True)
        self.detail_url_edit.setPlaceholderText("Final Published URL...")
        d_layout.addWidget(self.detail_url_edit)

        self.detail_text = QPlainTextEdit()
        self.detail_text.setReadOnly(True)
        self.detail_text.setPlaceholderText("Select any row above to inspect Source Content, Generated Content, and Error Details...")
        d_layout.addWidget(self.detail_text)
        bottom_split.addWidget(detail_box)

        log_box = QGroupBox("Campaign Execution Log")
        l_layout = QVBoxLayout(log_box)
        self.log_edit = QPlainTextEdit()
        self.log_edit.setReadOnly(True)
        l_layout.addWidget(self.log_edit)
        bottom_split.addWidget(log_box)

        splitter.addWidget(bottom_split)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, 1)

    def refresh_dashboard(self):
        records = get_publishing_records(limit=200)
        published_version_ids = {r.get("version_id") for r in records if r.get("version_id")}
        approved_pending = [
            v for v in get_brand_versions(limit=200)
            if v.get("approval_status") == "APPROVED" and v.get("id") not in published_version_ids
        ]

        enabled_accounts = [a for a in get_google_accounts() if a.get("publishing_enabled")]
        default_acc_lbl = enabled_accounts[0]["account_label"] if enabled_accounts else "(Enable an Account)"
        default_site_lbl = (enabled_accounts[0].get("selected_site_title") or "Create New Blank Site") if enabled_accounts else "—"

        display_rows: List[Dict[str, Any]] = []
        for idx, v in enumerate(approved_pending):
            acc = enabled_accounts[idx % len(enabled_accounts)] if enabled_accounts else None
            display_rows.append({
                "id": f"A-{v['id']}",
                "target_brand": v.get("target_brand", ""),
                "title_option": v.get("title_option", ""),
                "final_title": v.get("final_title", ""),
                "account_label": acc["account_label"] if acc else default_acc_lbl,
                "site_name": (acc.get("selected_site_title") or "Create New Blank Site") if acc else default_site_lbl,
                "url_slug": "(auto on publish)",
                "published_url": "",
                "publish_date": v.get("created_at", ""),
                "publish_status": "READY (APPROVED)",
                "error_details": "",
                "generated_content": v.get("final_content", ""),
                "source_content": v.get("source_content", ""),
                "_is_ready": True,
            })

        for r in records:
            display_rows.append(r)

        self._row_records = display_rows
        self._records_cache = {r["id"]: r for r in records}
        self.table.setRowCount(len(display_rows))

        for i, r in enumerate(display_rows):
            rid = r["id"]
            st = r.get("publish_status", "PENDING")

            self.table.setItem(i, 0, QTableWidgetItem(str(rid)))
            self.table.setItem(i, 1, QTableWidgetItem(r.get("target_brand", "")))
            self.table.setItem(i, 2, QTableWidgetItem(r.get("title_option", "")))
            self.table.setItem(i, 3, QTableWidgetItem(r.get("final_title", "")))
            self.table.setItem(i, 4, QTableWidgetItem(r.get("account_label", "")))
            self.table.setItem(i, 5, QTableWidgetItem(r.get("site_name", "")))
            self.table.setItem(i, 6, QTableWidgetItem(r.get("url_slug", "")))
            self.table.setItem(i, 7, QTableWidgetItem(r.get("published_url", "")))
            self.table.setItem(i, 8, QTableWidgetItem(str(r.get("publish_date") or r.get("created_at") or "")))

            st_item = QTableWidgetItem(st)
            if st == "SUCCESS":
                st_item.setForeground(Qt.green)
            elif st == "FAILED":
                st_item.setForeground(Qt.red)
            elif "READY" in st:
                st_item.setForeground(Qt.cyan)
            else:
                st_item.setForeground(Qt.yellow)
            self.table.setItem(i, 9, st_item)

            if st == "FAILED" and not r.get("_is_ready"):
                retry_btn = QPushButton("Retry")
                retry_btn.setStyleSheet("background-color: #e0af68; color: #15161e; font-weight: bold; padding: 3px 10px; font-size: 11px; border-radius: 4px;")
                retry_btn.clicked.connect(lambda _ch, rec_id=rid: self._retry_record(rec_id))
                self.table.setCellWidget(i, 10, retry_btn)
            else:
                self.table.setItem(i, 10, QTableWidgetItem("—"))

        self.status_lbl.setText(
            f"Ready to Publish: {len(approved_pending)} approved brand(s) | Published History: {len(records)} record(s)"
        )

    def _on_row_selected(self):
        sel = self.table.selectedItems()
        if not sel:
            return
        row_idx = sel[0].row()
        rec = self._row_records[row_idx] if 0 <= row_idx < len(getattr(self, "_row_records", [])) else None
        if rec:
            self.detail_url_edit.setText(rec.get("published_url") or "")
            summary = (
                f"=== STATUS: {rec.get('publish_status')} ===\n"
                f"Error Details: {rec.get('error_details') or 'None'}\n\n"
                f"=== FINAL TITLE ===\n{rec.get('final_title', '')}\n\n"
                f"=== GENERATED CONTENT ===\n{rec.get('generated_content', '')}\n\n"
                f"=== ORIGINAL SOURCE CONTENT ===\n{rec.get('source_content', '')}"
            )
            self.detail_text.setPlainText(summary)

    def _start_campaign(self):
        approved = [v for v in get_brand_versions(limit=200) if v.get("approval_status") == "APPROVED"]
        if not approved:
            QMessageBox.warning(self, "No Approved Content", "Please approve at least one brand version in Multi-Brand Studio first.")
            return

        enabled_accounts = [a for a in get_google_accounts() if a.get("publishing_enabled")]
        if not enabled_accounts:
            QMessageBox.warning(self, "No Enabled Accounts", "Please add and enable at least one Google Account in the Google Accounts tab.")
            return

        slug_mode = self.slug_mode_combo.currentText()
        all_to_all = "Every" in self.dist_mode_combo.currentText()

        jobs: List[Dict[str, Any]] = []
        if all_to_all:
            pairs = [(v, a) for v in approved for a in enabled_accounts]
        else:
            pairs = [(v, enabled_accounts[idx % len(enabled_accounts)]) for idx, v in enumerate(approved)]

        for v, acc in pairs:
            slug = make_url_slug(v["final_title"], slug_mode)
            site_name = acc.get("selected_site_title") or "Create New Blank Site"
            site_url = acc.get("selected_site_url") or ""
            rec_id = add_publishing_record(
                version_id=v["id"],
                source_content=v["source_content"],
                target_brand=v["target_brand"],
                title_option=v["title_option"],
                final_title=v["final_title"],
                generated_content=v["final_content"],
                account_id=acc["id"],
                account_label=acc["account_label"],
                site_name=site_name,
                site_url=site_url,
                url_slug=slug,
            )
            jobs.append({
                "record_id": rec_id,
                "account_id": acc["id"],
                "account_label": acc["account_label"],
                "site_name": site_name,
                "site_url": site_url,
                "target_brand": v["target_brand"],
                "final_title": v["final_title"],
                "generated_content": v["final_content"],
                "url_slug": slug,
            })

        self.refresh_dashboard()
        self._launch_worker(jobs)

    def _retry_record(self, record_id: int):
        rec = get_publishing_record_by_id(record_id)
        if not rec:
            return
        update_publishing_record(record_id, publish_status="PENDING", error_details="")
        self.refresh_dashboard()
        jobs = [{
            "record_id": rec["id"],
            "account_id": rec["account_id"],
            "account_label": rec["account_label"],
            "site_name": rec["site_name"],
            "site_url": rec["site_url"],
            "target_brand": rec["target_brand"],
            "final_title": rec["final_title"],
            "generated_content": rec["generated_content"],
            "url_slug": rec["url_slug"],
        }]
        self._launch_worker(jobs)

    def _launch_worker(self, jobs: List[Dict[str, Any]]):
        self.publish_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.progress_bar.setValue(0)
        self.worker = MultiAccountPublishWorker(
            jobs,
            headless=self.headless_cb.isChecked(),
            theme_name=self.theme_combo.currentText().strip(),
            title_size=self.title_size_combo.currentText().strip(),
            parent=self,
        )
        self.worker.log_signal.connect(self.log_edit.appendPlainText)
        self.worker.progress_signal.connect(self._on_progress)
        self.worker.record_updated_signal.connect(lambda _rid: self.refresh_dashboard())
        self.worker.finished_signal.connect(self._on_finished)
        self.worker.start()

    def _stop_campaign(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.stop_btn.setEnabled(False)

    def _on_progress(self, cur: int, total: int, msg: str):
        self.progress_bar.setValue(int((cur / total) * 100) if total else 0)
        self.status_lbl.setText(msg)

    def _on_finished(self, ok_cnt: int, fail_cnt: int, msg: str):
        self.publish_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.status_lbl.setText(msg)
        self.refresh_dashboard()
        QMessageBox.information(self, "Campaign Finished", msg)

    def export_csv(self, output_path: Optional[str] = None) -> Optional[str]:
        records = [r for r in get_publishing_records(limit=2000) if r.get("publish_status") == "SUCCESS"]
        if not records:
            if output_path is None:
                QMessageBox.information(self, "No Published Data", "No SUCCESS publishing records found to export.")
            return None

        if output_path is None:
            default_name = f"published_sites_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            output_path, _ = QFileDialog.getSaveFileName(self, "Export Published Data to CSV", default_name, "CSV Files (*.csv)")
            if not output_path:
                return None

        with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow([
                "ID", "Target Brand", "Title Option", "Final Title",
                "Google Account", "Google Site", "URL Slug",
                "Published URL", "Publish Date", "Status", "Error Details"
            ])
            for r in records:
                writer.writerow([
                    r.get("id", ""),
                    r.get("target_brand", ""),
                    r.get("title_option", ""),
                    r.get("final_title", ""),
                    r.get("account_label", ""),
                    r.get("site_name", ""),
                    r.get("url_slug", ""),
                    r.get("published_url", ""),
                    r.get("publish_date") or r.get("created_at") or "",
                    r.get("publish_status", ""),
                    r.get("error_details", ""),
                ])

        if self.isVisible():
            QMessageBox.information(self, "Export Complete", f"Exported {len(records)} published record(s) to:\n{output_path}")
        return output_path

    def _clear_data(self):
        confirm = QMessageBox.question(
            self,
            "Clear Publishing Records",
            "Are you sure you want to clear all publishing records from the dashboard?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if confirm == QMessageBox.Yes:
            clear_publishing_records()
            self.detail_url_edit.clear()
            self.detail_text.clear()
            self.log_edit.clear()
            self.refresh_dashboard()
            self.status_lbl.setText("Publishing dashboard records cleared.")
