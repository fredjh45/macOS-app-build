"""
Multiple Google Accounts Manager Tab (Phase 3).
Allows users to manually add multiple Google Accounts, connect each account via isolated
Chrome login, fetch each account's available Google Sites, select destination site,
and Enable/Disable publishing per account.
"""

import json
import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QGroupBox, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox, QComboBox, QCheckBox
)
from PySide6.QtCore import Qt, QThread, Signal

from core.path_helper import get_app_data_dir
from database.db import (
    add_google_account,
    get_google_accounts,
    update_google_account,
    delete_google_account,
)


class AccountLoginWorker(QThread):
    status = Signal(str)
    finished_login = Signal(int, bool, str)

    def __init__(self, account_id: int, profile_dir: str, parent=None):
        super().__init__(parent)
        self.account_id = account_id
        self.profile_dir = profile_dir

    def run(self):
        from core.sites_engine import GoogleSitesAutomator
        try:
            automator = GoogleSitesAutomator(
                log_callback=lambda m: self.status.emit(m),
                profile_dir=self.profile_dir,
            )
            ok = automator.run_interactive_login(status_callback=lambda m: self.status.emit(m))
            if ok:
                logged, sites, err = automator.fetch_account_google_sites()
                if logged:
                    update_google_account(
                        self.account_id,
                        status="CONNECTED",
                        available_sites_json=json.dumps(sites),
                        last_sync=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    )
                    self.finished_login.emit(self.account_id, True, f"Connected! Found {len(sites)} Google Site(s).")
                else:
                    update_google_account(self.account_id, status="CONNECTED")
                    self.finished_login.emit(self.account_id, True, "Connected! Click Fetch Sites if needed.")
            else:
                update_google_account(self.account_id, status="NOT CONNECTED")
                self.finished_login.emit(self.account_id, False, "Google account was not signed in.")
        except Exception as e:
            self.finished_login.emit(self.account_id, False, str(e))


class FetchSitesWorker(QThread):
    finished_fetch = Signal(int, bool, int, str)

    def __init__(self, account_id: int, profile_dir: str, parent=None):
        super().__init__(parent)
        self.account_id = account_id
        self.profile_dir = profile_dir

    def run(self):
        from core.sites_engine import GoogleSitesAutomator
        try:
            automator = GoogleSitesAutomator(profile_dir=self.profile_dir)
            ok, sites, err = automator.fetch_account_google_sites()
            if ok:
                update_google_account(
                    self.account_id,
                    status="CONNECTED",
                    available_sites_json=json.dumps(sites),
                    last_sync=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                )
                self.finished_fetch.emit(self.account_id, True, len(sites), "")
            else:
                update_google_account(self.account_id, status="NOT CONNECTED")
                self.finished_fetch.emit(self.account_id, False, 0, err)
        except Exception as e:
            self.finished_fetch.emit(self.account_id, False, 0, str(e))


class AccountsTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.active_workers: List[QThread] = []
        self._init_ui()
        self.refresh_accounts_table()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        # Add Account Box
        add_box = QGroupBox("Add Google Account (Manual Authorization — No Auto-Creation)")
        add_row = QHBoxLayout(add_box)
        add_row.setSpacing(10)

        self.account_input = QLineEdit()
        self.account_input.setPlaceholderText("Enter Gmail or Account Label (e.g. account1@gmail.com)")
        self.add_btn = QPushButton("Add Google Account")
        self.add_btn.setStyleSheet(
            "background-color: #7aa2f7; color: #15161e; font-weight: bold; padding: 8px 18px; border-radius: 6px;"
        )
        self.add_btn.clicked.connect(self._on_add_account)

        self.refresh_btn = QPushButton("Refresh List")
        self.refresh_btn.clicked.connect(self.refresh_accounts_table)

        add_row.addWidget(QLabel("Account / Email:"))
        add_row.addWidget(self.account_input, 1)
        add_row.addWidget(self.add_btn)
        add_row.addWidget(self.refresh_btn)
        layout.addWidget(add_box)

        # Status Label
        self.status_lbl = QLabel("Add your Google Accounts, click 'Connect / Login' once per account, and choose the target Google Site.")
        self.status_lbl.setStyleSheet("color: #7aa2f7; font-weight: bold; font-size: 12px;")
        layout.addWidget(self.status_lbl)

        # Accounts Table
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels([
            "ID", "Google Account", "Status", "Sites Found",
            "Selected Google Site", "Publishing", "Actions"
        ])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.Stretch)
        header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeToContents)
        self.table.verticalHeader().setDefaultSectionSize(40)
        layout.addWidget(self.table, 1)

    def _on_add_account(self):
        label = self.account_input.text().strip()
        if not label:
            QMessageBox.warning(self, "Missing Name", "Please enter an account email or label.")
            return

        slug = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_") or "account"
        profiles_root = os.path.join(get_app_data_dir(), "profiles")
        os.makedirs(profiles_root, exist_ok=True)
        profile_dir = os.path.join(profiles_root, f"{slug}_{datetime.now().strftime('%H%M%S')}")
        os.makedirs(profile_dir, exist_ok=True)

        add_google_account(label, profile_dir)
        self.account_input.clear()
        self.refresh_accounts_table()
        self.status_lbl.setText(f"Added '{label}'. Click 'Connect / Login' to sign into Chrome for this account.")

    def refresh_accounts_table(self):
        accounts = get_google_accounts()
        self.table.setRowCount(len(accounts))

        for i, acc in enumerate(accounts):
            acc_id = acc["id"]
            label = acc["account_label"]
            status = acc["status"]
            profile_dir = acc["profile_dir"]
            pub_enabled = bool(acc["publishing_enabled"])
            sel_title = acc.get("selected_site_title") or "Create New Blank Site"

            try:
                sites = json.loads(acc.get("available_sites_json") or "[]")
            except Exception:
                sites = []

            self.table.setItem(i, 0, QTableWidgetItem(str(acc_id)))
            self.table.setItem(i, 1, QTableWidgetItem(label))

            st_item = QTableWidgetItem(status)
            st_item.setForeground(Qt.green if status == "CONNECTED" else Qt.red)
            self.table.setItem(i, 2, st_item)

            self.table.setItem(i, 3, QTableWidgetItem(str(len(sites))))

            # Site Combo
            site_combo = QComboBox()
            site_combo.addItem("Create New Blank Site", "")
            for s in sites:
                site_combo.addItem(s.get("title", "Untitled Site"), s.get("url", ""))
            idx = site_combo.findText(sel_title)
            if idx >= 0:
                site_combo.setCurrentIndex(idx)
            site_combo.currentIndexChanged.connect(
                lambda _idx, aid=acc_id, cb=site_combo: update_google_account(
                    aid,
                    selected_site_title=cb.currentText(),
                    selected_site_url=cb.currentData() or "",
                )
            )
            self.table.setCellWidget(i, 4, site_combo)

            # Enable / Disable Toggle
            enable_cb = QCheckBox("Enable" if pub_enabled else "Disable")
            enable_cb.setChecked(pub_enabled)
            enable_cb.toggled.connect(
                lambda checked, aid=acc_id, cb=enable_cb: self._on_toggle_publishing(aid, checked, cb)
            )
            self.table.setCellWidget(i, 5, enable_cb)

            # Actions
            act_w = QWidget()
            act_l = QHBoxLayout(act_w)
            act_l.setContentsMargins(4, 2, 4, 2)
            act_l.setSpacing(6)

            login_btn = QPushButton("Connect / Login")
            login_btn.setStyleSheet("background-color: #2ac3de; color: #15161e; font-weight: bold; padding: 4px 8px; font-size: 11px; border-radius: 4px;")
            login_btn.clicked.connect(lambda _ch, aid=acc_id, pdir=profile_dir: self._connect_account(aid, pdir))
            act_l.addWidget(login_btn)

            fetch_btn = QPushButton("Fetch Sites")
            fetch_btn.setStyleSheet("background-color: #9ece6a; color: #15161e; font-weight: bold; padding: 4px 8px; font-size: 11px; border-radius: 4px;")
            fetch_btn.clicked.connect(lambda _ch, aid=acc_id, pdir=profile_dir: self._fetch_sites(aid, pdir))
            act_l.addWidget(fetch_btn)

            rem_btn = QPushButton("Remove")
            rem_btn.setStyleSheet("background-color: #f7768e; color: #15161e; font-weight: bold; padding: 4px 8px; font-size: 11px; border-radius: 4px;")
            rem_btn.clicked.connect(lambda _ch, aid=acc_id, lbl=label: self._remove_account(aid, lbl))
            act_l.addWidget(rem_btn)

            self.table.setCellWidget(i, 6, act_w)

    def _on_toggle_publishing(self, account_id: int, checked: bool, cb: QCheckBox):
        cb.setText("Enable" if checked else "Disable")
        update_google_account(account_id, publishing_enabled=1 if checked else 0)

    def _connect_account(self, account_id: int, profile_dir: str):
        self.status_lbl.setText(f"Opening Chrome for Account #{account_id}. Sign in and close Chrome when finished...")
        w = AccountLoginWorker(account_id, profile_dir, self)
        w.status.connect(self.status_lbl.setText)
        w.finished_login.connect(self._on_login_done)
        self.active_workers.append(w)
        w.start()

    def _on_login_done(self, account_id: int, ok: bool, msg: str):
        self.status_lbl.setText(f"Account #{account_id}: {msg}")
        self.refresh_accounts_table()
        if ok:
            QMessageBox.information(self, "Connected", msg)
        else:
            QMessageBox.warning(self, "Not Connected", msg)

    def _fetch_sites(self, account_id: int, profile_dir: str):
        self.status_lbl.setText(f"Fetching Google Sites for Account #{account_id} in background...")
        w = FetchSitesWorker(account_id, profile_dir, self)
        w.finished_fetch.connect(self._on_fetch_done)
        self.active_workers.append(w)
        w.start()

    def _on_fetch_done(self, account_id: int, ok: bool, count: int, err: str):
        self.refresh_accounts_table()
        if ok:
            self.status_lbl.setText(f"Account #{account_id}: Fetched {count} Google Site(s).")
        else:
            self.status_lbl.setText(f"Account #{account_id} fetch failed: {err}")
            QMessageBox.warning(self, "Fetch Sites", err or "Failed to fetch sites.")

    def _remove_account(self, account_id: int, label: str):
        confirm = QMessageBox.question(
            self, "Remove Account",
            f"Remove Google Account '{label}' from dashboard?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if confirm == QMessageBox.Yes:
            delete_google_account(account_id)
            self.refresh_accounts_table()
