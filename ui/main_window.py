"""
Main Window for Google Sites Poster application.
Integrates Post Workstation and Settings Tabs with clean professional styling.
All emojis removed and replaced with standard Qt icons and clean typography.
"""

from PySide6.QtWidgets import (
    QMainWindow, QTabWidget, QWidget, QVBoxLayout, QStatusBar, QLabel,
    QApplication, QStyle
)
from PySide6.QtCore import Qt

from ui.post_tab import PostTab
from ui.brand_studio_tab import BrandStudioTab
from ui.accounts_tab import AccountsTab
from ui.dashboard_tab import DashboardTab
from ui.settings_tab import SettingsTab
from ui.styles import DARK_STYLESHEET
from database.db import get_setting

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Google Sites Automated Poster Suite")
        self.resize(1120, 840)
        self.setStyleSheet(DARK_STYLESHEET)

        self._init_ui()
        self._init_status_bar()

    def _init_ui(self):
        style = QApplication.style()
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)

        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(10, 10, 10, 10)

        # Tab Widget
        self.tabs = QTabWidget(self)
        
        # 1. Post Tab
        self.post_tab = PostTab(self)
        self.tabs.addTab(
            self.post_tab,
            style.standardIcon(QStyle.StandardPixmap.SP_DesktopIcon),
            "Post Workstation"
        )

        # 2. Multi-Brand Studio Tab
        self.brand_studio_tab = BrandStudioTab(self)
        self.tabs.addTab(
            self.brand_studio_tab,
            style.standardIcon(QStyle.StandardPixmap.SP_FileDialogListView),
            "Multi-Brand Studio"
        )

        # 3. Google Accounts Tab
        self.accounts_tab = AccountsTab(self)
        self.tabs.addTab(
            self.accounts_tab,
            style.standardIcon(QStyle.StandardPixmap.SP_ComputerIcon),
            "Google Accounts"
        )

        # 4. Publishing Dashboard Tab
        self.dashboard_tab = DashboardTab(self)
        self.tabs.addTab(
            self.dashboard_tab,
            style.standardIcon(QStyle.StandardPixmap.SP_DialogApplyButton),
            "Publishing Dashboard"
        )

        # 5. Settings Tab
        self.settings_tab = SettingsTab(self)
        self.tabs.addTab(
            self.settings_tab,
            style.standardIcon(QStyle.StandardPixmap.SP_FileDialogDetailedView),
            "Settings and API"
        )

        layout.addWidget(self.tabs)
        self.tabs.currentChanged.connect(self._on_tab_changed)

    def _on_tab_changed(self, idx: int):
        w = self.tabs.widget(idx)
        if w is self.dashboard_tab:
            self.dashboard_tab.refresh_dashboard()
        elif w is self.accounts_tab:
            self.accounts_tab.refresh_accounts_table()
        elif w is self.brand_studio_tab:
            self.brand_studio_tab._refresh_review_table()

    def refresh_ai_status(self):
        provider = get_setting("active_ai_provider", "DeepSeek")
        if "venice" in provider.lower():
            v_model = get_setting("venice_model", "deepseek-v4-1-flash-1017-uncensored")
            provider_display = f"{provider} ({v_model})"
        else:
            provider_display = provider
        self.ai_status_lbl.setText(f"Active AI: {provider_display}")

    def _init_status_bar(self):
        self.status_bar = QStatusBar(self)
        self.setStatusBar(self.status_bar)

        self.db_status_lbl = QLabel("Database: Connected")
        self.db_status_lbl.setStyleSheet("color: #9ece6a; margin-right: 15px; font-weight: 500;")
        
        provider = get_setting("active_ai_provider", "DeepSeek")
        if "venice" in provider.lower():
            v_model = get_setting("venice_model", "deepseek-v4-1-flash-1017-uncensored")
            provider_display = f"{provider} ({v_model})"
        else:
            provider_display = provider
        self.ai_status_lbl = QLabel(f"Active AI: {provider_display}")
        self.ai_status_lbl.setStyleSheet("color: #7aa2f7; margin-right: 15px; font-weight: 500;")

        self.status_bar.addPermanentWidget(self.db_status_lbl)
        self.status_bar.addPermanentWidget(self.ai_status_lbl)
        self.status_bar.showMessage("Ready. Configure settings or launch posting task.", 5000)
