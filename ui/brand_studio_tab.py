"""
Multi-Brand Content Studio Tab (Phase 2).
Provides:
1. Content Input: Option A (AI API Generation with Phone/Emoji/Format Design) & Option B (Existing Ranking Content Paste/Upload)
2. Multi-Brand Generation: Option A (Same Structure Brand Replacement) & Option B (~30% AI Rewriting + 3 Title Options)
3. Review, Edit & Approval Queue persisted to SQLite.
"""

import os
from typing import Any, Dict, List, Optional, Tuple
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QGroupBox, QComboBox, QPlainTextEdit,
    QRadioButton, QButtonGroup, QSpinBox, QTableWidget,
    QTableWidgetItem, QHeaderView, QMessageBox, QFileDialog,
    QScrollArea, QProgressBar, QCheckBox, QSplitter, QInputDialog
)
from PySide6.QtCore import Qt, QThread, Signal

from core.brand_content_engine import (
    COUNTRY_PHONE_CODES,
    TARGET_COUNTRIES,
    LANGUAGES,
    PHONE_FORMAT_OPTIONS,
    EMOJI_POOL,
    SAMPLE_TXT_FORMAT,
    format_phone_number,
    replace_competitor_phone_numbers,
    parse_custom_titles_txt,
    assign_custom_titles_to_brands,
    generate_source_article_via_ai,
    parse_brand_txt_file,
    generate_brand_option_a,
    generate_brand_option_b,
)
from database.db import (
    save_brand_version,
    update_brand_version,
    get_brand_versions,
    clear_brand_versions,
    save_custom_prompt,
    get_saved_prompts,
    delete_custom_prompt,
)


class SourceGenWorker(QThread):
    finished_ok = Signal(str, str)
    failed = Signal(str)

    def __init__(self, params: Dict[str, Any], parent=None):
        super().__init__(parent)
        self.params = params

    def run(self):
        try:
            title, content = generate_source_article_via_ai(**self.params)
            self.finished_ok.emit(title, content)
        except Exception as e:
            self.failed.emit(str(e))


class MultiBrandBatchWorker(QThread):
    progress = Signal(int, int, str)
    item_done = Signal(dict)
    finished_all = Signal(int, str)

    def __init__(self, jobs: List[Dict[str, Any]], parent=None):
        super().__init__(parent)
        self.jobs = jobs
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        total = len(self.jobs)
        done_count = 0
        errors = []
        for idx, job in enumerate(self.jobs):
            if self._stop:
                break
            brand = job["target_brand"]
            self.progress.emit(idx + 1, total, f"Generating ({idx+1}/{total}): {brand}...")
            try:
                if job["mode"] == "Option A":
                    f_title, f_content = generate_brand_option_a(
                        source_title=job["source_title"],
                        source_content=job["source_content"],
                        source_brand=job["source_brand"],
                        target_brand=brand,
                        use_contextual_ai=job.get("use_contextual_ai", False),
                        custom_title=job.get("txt_title", "") if job.get("title_option") == "Only Custom Title (TXT)" else None,
                    )
                else:
                    f_title, f_content = generate_brand_option_b(
                        source_title=job["source_title"],
                        source_content=job["source_content"],
                        source_brand=job["source_brand"],
                        target_brand=brand,
                        title_mode=job["title_option"],
                        txt_title=job.get("txt_title", ""),
                        txt_content=job.get("txt_content", ""),
                        topic=job.get("topic", ""),
                        keywords=job.get("keywords", ""),
                        country=job.get("country", "United States"),
                        language=job.get("language", "English"),
                    )

                rec_id = save_brand_version(
                    source_brand=job["source_brand"],
                    target_brand=brand,
                    generation_mode=job["mode"],
                    title_option=job["title_option"],
                    source_title=job["source_title"],
                    source_content=job["source_content"],
                    final_title=f_title,
                    final_content=f_content,
                    approval_status="PENDING",
                )
                self.item_done.emit({"id": rec_id, "brand": brand, "title": f_title})
                done_count += 1
            except Exception as e:
                errors.append(f"{brand}: {e}")

        msg = f"Generated {done_count}/{total} brand versions."
        if errors:
            msg += f" ({len(errors)} failed: {errors[0]})"
        self.finished_all.emit(done_count, msg)


class BrandStudioTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.uploaded_txt_map: Dict[str, Tuple[str, str]] = {}
        self.custom_titles_list: List[str] = []
        self.current_version_id: Optional[int] = None
        self._saved_prompts_map: Dict[str, str] = {}
        self.source_worker: Optional[SourceGenWorker] = None
        self.batch_worker: Optional[MultiBrandBatchWorker] = None
        self._init_ui()
        self._refresh_saved_prompts()
        self._refresh_review_table()

    def _init_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(20, 16, 20, 20)
        layout.setSpacing(14)

        # ==========================================================
        # SECTION 1: SOURCE CONTENT INPUT (OPTION A / OPTION B)
        # ==========================================================
        src_group = QGroupBox("Step 1: Original Source Content Input")
        src_layout = QVBoxLayout(src_group)
        src_layout.setSpacing(10)

        mode_row = QHBoxLayout()
        self.src_opt_a_rad = QRadioButton("Option A: Generate New Content via AI API")
        self.src_opt_b_rad = QRadioButton("Option B: Upload / Paste Existing Ranking Content (Preserve Structure)")
        self.src_opt_a_rad.setChecked(True)
        self.src_mode_group = QButtonGroup(self)
        self.src_mode_group.addButton(self.src_opt_a_rad, 0)
        self.src_mode_group.addButton(self.src_opt_b_rad, 1)
        self.src_mode_group.idToggled.connect(self._on_source_mode_changed)
        mode_row.addWidget(self.src_opt_a_rad)
        mode_row.addWidget(self.src_opt_b_rad)
        mode_row.addStretch()
        src_layout.addLayout(mode_row)

        # Option A Panel
        self.opt_a_panel = QWidget()
        a_layout = QVBoxLayout(self.opt_a_panel)
        a_layout.setContentsMargins(0, 4, 0, 4)
        a_layout.setSpacing(8)

        row1 = QHBoxLayout()
        self.topic_input = QLineEdit()
        self.topic_input.setPlaceholderText("Topic (e.g. Airline Customer Support & Reservations Guide)")
        self.keywords_input = QLineEdit()
        self.keywords_input.setPlaceholderText("Target Keyword(s), comma-separated")
        row1.addWidget(QLabel("Topic:"))
        row1.addWidget(self.topic_input, 2)
        row1.addWidget(QLabel("Keywords:"))
        row1.addWidget(self.keywords_input, 2)
        a_layout.addLayout(row1)

        row2 = QHBoxLayout()
        self.country_combo = QComboBox()
        self.country_combo.addItems(TARGET_COUNTRIES)
        self.language_combo = QComboBox()
        self.language_combo.addItems(LANGUAGES)
        self.word_count_spin = QSpinBox()
        self.word_count_spin.setRange(200, 5000)
        self.word_count_spin.setSingleStep(100)
        self.word_count_spin.setValue(1000)
        row2.addWidget(QLabel("Target Country:"))
        row2.addWidget(self.country_combo)
        row2.addWidget(QLabel("Language:"))
        row2.addWidget(self.language_combo)
        row2.addWidget(QLabel("Word Count:"))
        row2.addWidget(self.word_count_spin)
        row2.addStretch()
        a_layout.addLayout(row2)

        # Phone Number & Design Row
        phone_group = QGroupBox("Phone Number & Display Design")
        p_layout = QVBoxLayout(phone_group)
        p_layout.setSpacing(6)

        p_row1 = QHBoxLayout()
        self.phone_code_combo = QComboBox()
        for label, code in COUNTRY_PHONE_CODES:
            self.phone_code_combo.addItem(label, code)
        self.phone_primary_input = QLineEdit()
        self.phone_primary_input.setPlaceholderText("Mandatory Primary Phone (e.g. 800-555-0199)")
        self.phone_extra_input = QLineEdit()
        self.phone_extra_input.setPlaceholderText("Optional Extra Phone(s), comma-separated")
        p_row1.addWidget(QLabel("Country Code:"))
        p_row1.addWidget(self.phone_code_combo)
        p_row1.addWidget(QLabel("Primary Phone*:"))
        p_row1.addWidget(self.phone_primary_input, 1)
        p_row1.addWidget(QLabel("Optional Phone(s):"))
        p_row1.addWidget(self.phone_extra_input, 1)
        p_layout.addLayout(p_row1)

        p_row2 = QHBoxLayout()
        self.emoji_mode_combo = QComboBox()
        self.emoji_mode_combo.addItems(["None", "Select Three Emojis", "Random Three Emojis"])
        self.emoji_mode_combo.currentTextChanged.connect(self._update_phone_preview)

        self.emoji1_combo = QComboBox()
        self.emoji2_combo = QComboBox()
        self.emoji3_combo = QComboBox()
        for idx, cb in enumerate([self.emoji1_combo, self.emoji2_combo, self.emoji3_combo]):
            cb.addItems(EMOJI_POOL)
            cb.setCurrentIndex(idx)
            cb.setFixedWidth(56)
            cb.currentTextChanged.connect(self._update_phone_preview)

        self.phone_format_combo = QComboBox()
        self.phone_format_combo.addItems(PHONE_FORMAT_OPTIONS)
        self.phone_format_combo.currentTextChanged.connect(self._update_phone_preview)
        self.phone_primary_input.textChanged.connect(self._update_phone_preview)
        self.phone_code_combo.currentIndexChanged.connect(self._update_phone_preview)

        self.phone_preview_lbl = QLabel("Preview: —")
        self.phone_preview_lbl.setStyleSheet("color: #9ece6a; font-weight: bold;")

        p_row2.addWidget(QLabel("Emojis:"))
        p_row2.addWidget(self.emoji_mode_combo)
        p_row2.addWidget(self.emoji1_combo)
        p_row2.addWidget(self.emoji2_combo)
        p_row2.addWidget(self.emoji3_combo)
        p_row2.addWidget(QLabel("Number Format:"))
        p_row2.addWidget(self.phone_format_combo)
        p_row2.addWidget(self.phone_preview_lbl, 1)
        p_layout.addLayout(p_row2)

        prompt_bar = QHBoxLayout()
        prompt_bar.addWidget(QLabel("Saved Prompts:"))
        self.saved_prompts_combo = QComboBox()
        self.saved_prompts_combo.currentTextChanged.connect(self._on_saved_prompt_selected)
        prompt_bar.addWidget(self.saved_prompts_combo, 1)

        self.save_prompt_btn = QPushButton("Save Prompt")
        self.save_prompt_btn.setStyleSheet("background-color: #9ece6a; color: #15161e; font-weight: bold; padding: 5px 12px; border-radius: 4px;")
        self.save_prompt_btn.clicked.connect(self._save_current_prompt)
        prompt_bar.addWidget(self.save_prompt_btn)

        self.delete_prompt_btn = QPushButton("Delete")
        self.delete_prompt_btn.setStyleSheet("background-color: #414868; color: #c0caf5; font-weight: bold; padding: 5px 10px; border-radius: 4px;")
        self.delete_prompt_btn.clicked.connect(self._delete_selected_prompt)
        prompt_bar.addWidget(self.delete_prompt_btn)
        a_layout.addLayout(prompt_bar)

        inst_row = QHBoxLayout()
        self.instructions_input = QPlainTextEdit()
        self.instructions_input.setPlaceholderText("Additional Writing Instructions / Custom AI Prompt (tone, FAQs, structure notes...)")
        self.instructions_input.setFixedHeight(68)
        self.gen_source_btn = QPushButton("Generate Source Content (Active AI)")
        self.gen_source_btn.setStyleSheet("background-color: #7aa2f7; color: #15161e; font-weight: bold; padding: 10px 16px; border-radius: 6px;")
        self.gen_source_btn.clicked.connect(self._generate_source_content)
        inst_row.addWidget(QLabel("Instructions:"))
        inst_row.addWidget(self.instructions_input, 1)
        inst_row.addWidget(self.gen_source_btn)
        a_layout.addLayout(inst_row)

        src_layout.addWidget(self.opt_a_panel)
        src_layout.addWidget(phone_group)

        # Shared / Option B Source Brand + Source Title & Content Box
        src_bar = QHBoxLayout()
        self.source_brand_input = QLineEdit()
        self.source_brand_input.setPlaceholderText("Source Brand (optional — auto-detects airlines in content)")
        self.source_brand_input.setFixedWidth(280)
        self.upload_existing_btn = QPushButton("Upload Existing Ranking Content (.txt)")
        self.upload_existing_btn.clicked.connect(self._upload_existing_content)
        src_bar.addWidget(QLabel("Source Brand:"))
        src_bar.addWidget(self.source_brand_input)
        src_bar.addWidget(QLabel("Source Title & Content:"))
        src_bar.addStretch()
        src_bar.addWidget(self.upload_existing_btn)
        src_layout.addLayout(src_bar)

        self.source_title_input = QLineEdit()
        self.source_title_input.setPlaceholderText("Source Article Title (e.g. How do I contact Delta Airlines?)")
        src_layout.addWidget(self.source_title_input)

        self.source_content_edit = QPlainTextEdit()
        self.source_content_edit.setPlaceholderText("Generated or pasted/uploaded existing ranking content will appear here...")
        self.source_content_edit.setMinimumHeight(110)
        src_layout.addWidget(self.source_content_edit)

        layout.addWidget(src_group)

        # ==========================================================
        # SECTION 2: MULTI-BRAND GENERATION (OPTION A / OPTION B)
        # ==========================================================
        mb_group = QGroupBox("Step 2: Multi-Brand Content Generation")
        mb_layout = QHBoxLayout(mb_group)
        mb_layout.setSpacing(14)

        left_mb = QVBoxLayout()
        left_mb.addWidget(QLabel("Target Brands (one per line):"))
        self.target_brands_edit = QPlainTextEdit()
        self.target_brands_edit.setPlaceholderText("United Airlines\nAmerican Airlines\nSouthwest Airlines")
        self.target_brands_edit.setMinimumHeight(105)
        left_mb.addWidget(self.target_brands_edit)
        mb_layout.addLayout(left_mb, 1)

        right_mb = QVBoxLayout()
        self.gen_opt_a_rad = QRadioButton("Option A: Brand Replacement (Same Structure)")
        self.gen_opt_b_rad = QRadioButton("Option B: Brand Replacement + ~30% Mandatory AI Rewriting")
        self.gen_opt_a_rad.setChecked(True)
        self.gen_mode_group = QButtonGroup(self)
        self.gen_mode_group.addButton(self.gen_opt_a_rad, 0)
        self.gen_mode_group.addButton(self.gen_opt_b_rad, 1)
        self.gen_mode_group.idToggled.connect(self._on_gen_mode_changed)

        self.contextual_ai_cb = QCheckBox("Option A: Apply light AI contextual reference adjustment (preserves structure)")
        self.contextual_ai_cb.setChecked(False)

        self.replace_phones_cb = QCheckBox("Replace Competitor Phone Numbers (using Primary & Optional Phone(s))")
        self.replace_phones_cb.setChecked(False)

        right_mb.addWidget(self.gen_opt_a_rad)
        right_mb.addWidget(self.contextual_ai_cb)
        right_mb.addWidget(self.gen_opt_b_rad)
        right_mb.addWidget(self.replace_phones_cb)

        # Title Options (Available for BOTH Option A & Option B)
        self.opt_b_title_row = QWidget()
        t_layout = QHBoxLayout(self.opt_b_title_row)
        t_layout.setContentsMargins(0, 4, 0, 4)
        t_layout.addWidget(QLabel("Title Mode:"))
        self.title_option_combo = QComboBox()
        self.title_option_combo.addItems([
            "Use Default Title",
            "Only Custom Title (TXT)",
            "Upload Title + Content (TXT)",
            "Generate Title Through AI",
        ])
        self.upload_custom_titles_btn = QPushButton("Upload Custom Titles (.txt)")
        self.upload_custom_titles_btn.clicked.connect(self._upload_custom_titles_txt)
        self.upload_txt_btn = QPushButton("Upload Brand TXT")
        self.upload_txt_btn.clicked.connect(self._upload_brand_txt)
        self.sample_txt_btn = QPushButton("TXT Format")
        self.sample_txt_btn.clicked.connect(self._show_txt_format)
        t_layout.addWidget(self.title_option_combo, 1)
        t_layout.addWidget(self.upload_custom_titles_btn)
        t_layout.addWidget(self.upload_txt_btn)
        t_layout.addWidget(self.sample_txt_btn)
        right_mb.addWidget(self.opt_b_title_row)

        batch_btn_row = QHBoxLayout()
        self.gen_batch_btn = QPushButton("Generate All Brand Versions")
        self.gen_batch_btn.setStyleSheet("background-color: #9ece6a; color: #15161e; font-weight: bold; padding: 9px 18px; border-radius: 6px;")
        self.gen_batch_btn.clicked.connect(self._start_batch_generation)
        self.batch_progress = QProgressBar()
        self.batch_progress.setRange(0, 100)
        self.batch_progress.setValue(0)
        batch_btn_row.addWidget(self.gen_batch_btn)
        batch_btn_row.addWidget(self.batch_progress, 1)
        right_mb.addLayout(batch_btn_row)

        self.batch_status_lbl = QLabel("Ready for multi-brand generation.")
        self.batch_status_lbl.setStyleSheet("color: #7aa2f7; font-size: 12px;")
        right_mb.addWidget(self.batch_status_lbl)

        mb_layout.addLayout(right_mb, 2)
        layout.addWidget(mb_group)

        # ==========================================================
        # SECTION 3: REVIEW, EDIT & APPROVE QUEUE
        # ==========================================================
        rev_group = QGroupBox("Step 3: Review, Edit & Approve Generated Versions (Before Publishing)")
        rev_layout = QVBoxLayout(rev_group)

        splitter = QSplitter(Qt.Horizontal)

        self.review_table = QTableWidget(0, 5)
        self.review_table.setHorizontalHeaderLabels(["ID", "Target Brand", "Mode", "Title Option", "Approval"])
        self.review_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.review_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.review_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.review_table.itemSelectionChanged.connect(self._on_row_selected)
        splitter.addWidget(self.review_table)

        editor_panel = QWidget()
        ep_layout = QVBoxLayout(editor_panel)
        ep_layout.setContentsMargins(8, 0, 0, 0)
        ep_layout.addWidget(QLabel("Final Page Title (Editable):"))
        self.review_title_edit = QLineEdit()
        ep_layout.addWidget(self.review_title_edit)

        ep_layout.addWidget(QLabel("Final Article Content (Editable):"))
        self.review_content_edit = QPlainTextEdit()
        self.review_content_edit.setMinimumHeight(150)
        ep_layout.addWidget(self.review_content_edit)

        rev_btns = QHBoxLayout()
        self.approve_one_btn = QPushButton("Save & Approve Selected")
        self.approve_one_btn.setStyleSheet("background-color: #9ece6a; color: #15161e; font-weight: bold; padding: 6px 14px; border-radius: 4px;")
        self.approve_one_btn.clicked.connect(self._approve_selected)

        self.approve_all_btn = QPushButton("Approve All")
        self.approve_all_btn.setStyleSheet("background-color: #7aa2f7; color: #15161e; font-weight: bold; padding: 6px 14px; border-radius: 4px;")
        self.approve_all_btn.clicked.connect(self._approve_all)

        self.clear_queue_btn = QPushButton("Clear Queue")
        self.clear_queue_btn.clicked.connect(self._clear_queue)

        rev_btns.addWidget(self.approve_one_btn)
        rev_btns.addWidget(self.approve_all_btn)
        rev_btns.addStretch()
        rev_btns.addWidget(self.clear_queue_btn)
        ep_layout.addLayout(rev_btns)

        splitter.addWidget(editor_panel)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)
        rev_layout.addWidget(splitter)

        layout.addWidget(rev_group)

        scroll.setWidget(container)
        outer.addWidget(scroll)

    def _on_source_mode_changed(self, btn_id: int, checked: bool):
        if checked:
            self.opt_a_panel.setVisible(btn_id == 0)

    def _on_gen_mode_changed(self, btn_id: int, checked: bool):
        if checked:
            self.contextual_ai_cb.setEnabled(btn_id == 0)

    def _get_raw_phone_pool(self) -> List[str]:
        pool = []
        primary = self.phone_primary_input.text().strip()
        if primary:
            pool.append(primary)
        extra = self.phone_extra_input.text().strip()
        if extra:
            for item in extra.split(","):
                if item.strip():
                    pool.append(item.strip())
        return pool

    def _format_single_phone(self, raw_num: str) -> str:
        cc = self.phone_code_combo.currentData() or "+1"
        sep = self.phone_format_combo.currentText()
        emoji_mode = self.emoji_mode_combo.currentText()
        chosen = [self.emoji1_combo.currentText(), self.emoji2_combo.currentText(), self.emoji3_combo.currentText()]
        return format_phone_number(raw_num, cc, sep, emoji_mode, chosen)

    def _get_formatted_phones(self) -> List[str]:
        cc = self.phone_code_combo.currentData() or "+1"
        sep = self.phone_format_combo.currentText()
        emoji_mode = self.emoji_mode_combo.currentText()
        chosen = [self.emoji1_combo.currentText(), self.emoji2_combo.currentText(), self.emoji3_combo.currentText()]
        phones = []
        primary = self.phone_primary_input.text().strip()
        if primary:
            phones.append(format_phone_number(primary, cc, sep, emoji_mode, chosen))
        extra = self.phone_extra_input.text().strip()
        if extra:
            for item in extra.split(","):
                if item.strip():
                    phones.append(format_phone_number(item.strip(), cc, sep, emoji_mode, chosen))
        return phones

    def _update_phone_preview(self):
        phones = self._get_formatted_phones()
        self.phone_preview_lbl.setText(f"Preview: {phones[0]}" if phones else "Preview: —")

    def _refresh_saved_prompts(self, select_name: Optional[str] = None):
        prompts = get_saved_prompts()
        self._saved_prompts_map = {p["prompt_name"]: p["prompt_text"] for p in prompts}
        self.saved_prompts_combo.blockSignals(True)
        self.saved_prompts_combo.clear()
        self.saved_prompts_combo.addItem("-- Select Saved Prompt --", "")
        for p in prompts:
            self.saved_prompts_combo.addItem(p["prompt_name"], p["prompt_text"])
        if select_name:
            idx = self.saved_prompts_combo.findText(select_name)
            if idx >= 0:
                self.saved_prompts_combo.setCurrentIndex(idx)
        self.saved_prompts_combo.blockSignals(False)

    def _on_saved_prompt_selected(self, name: str):
        if name in self._saved_prompts_map:
            self.instructions_input.setPlainText(self._saved_prompts_map[name])

    def _save_current_prompt(self):
        text = self.instructions_input.toPlainText().strip()
        if not text:
            QMessageBox.warning(self, "Empty Instructions", "Please enter AI instructions in the Instructions box before saving.")
            return
        cur_sel = self.saved_prompts_combo.currentText()
        default_name = cur_sel if cur_sel in self._saved_prompts_map else ""
        name, ok = QInputDialog.getText(
            self,
            "Save Custom Prompt",
            "Enter a name for this prompt (e.g. A, B, C Format, Conversational SEO):",
            text=default_name,
        )
        if ok and name.strip():
            save_custom_prompt(name.strip(), text)
            self._refresh_saved_prompts(select_name=name.strip())
            QMessageBox.information(self, "Prompt Saved", f"Custom prompt '{name.strip()}' saved successfully!")

    def _delete_selected_prompt(self):
        name = self.saved_prompts_combo.currentText()
        if name not in self._saved_prompts_map:
            QMessageBox.warning(self, "No Prompt Selected", "Please select a saved prompt to delete.")
            return
        confirm = QMessageBox.question(
            self, "Delete Prompt", f"Delete saved prompt '{name}'?", QMessageBox.Yes | QMessageBox.No
        )
        if confirm == QMessageBox.Yes:
            delete_custom_prompt(name)
            self._refresh_saved_prompts()
            self.instructions_input.clear()

    def _generate_source_content(self):
        topic = self.topic_input.text().strip()
        brand = self.source_brand_input.text().strip()
        primary_phone = self.phone_primary_input.text().strip()
        if not topic or not brand or not primary_phone:
            QMessageBox.warning(self, "Missing Fields", "Topic, Source Brand, and Primary Phone Number are mandatory for Option A.")
            return

        self.gen_source_btn.setEnabled(False)
        self.gen_source_btn.setText("Generating via AI...")
        params = {
            "topic": topic,
            "keywords": self.keywords_input.text().strip() or topic,
            "source_brand": brand,
            "country": self.country_combo.currentText(),
            "language": self.language_combo.currentText(),
            "word_count": self.word_count_spin.value(),
            "instructions": self.instructions_input.toPlainText().strip(),
            "formatted_phones": self._get_formatted_phones(),
        }
        self.source_worker = SourceGenWorker(params, self)
        self.source_worker.finished_ok.connect(self._on_source_generated)
        self.source_worker.failed.connect(self._on_source_failed)
        self.source_worker.start()

    def _on_source_generated(self, title: str, content: str):
        self.gen_source_btn.setEnabled(True)
        self.gen_source_btn.setText("Generate Source Content (Active AI)")
        self.source_title_input.setText(title)
        self.source_content_edit.setPlainText(content)
        QMessageBox.information(self, "Source Ready", "Original source content generated successfully!")

    def _on_source_failed(self, err: str):
        self.gen_source_btn.setEnabled(True)
        self.gen_source_btn.setText("Generate Source Content (Active AI)")
        QMessageBox.critical(self, "AI Error", f"Failed to generate source content:\n{err}")

    def _upload_existing_content(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select Existing Content File", "", "Text Files (*.txt *.md)")
        if path and os.path.exists(path):
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                raw = f.read().strip()
            lines = raw.splitlines()
            if lines:
                self.source_title_input.setText(lines[0].strip("# ").strip())
                self.source_content_edit.setPlainText("\n".join(lines[1:]).strip() if len(lines) > 1 else raw)

    def _upload_custom_titles_txt(self):
        path, _ = QFileDialog.getOpenFileName(self, "Upload Custom Titles TXT (Line by Line)", "", "Text Files (*.txt)")
        if path and os.path.exists(path):
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                self.custom_titles_list = parse_custom_titles_txt(f.read())
            QMessageBox.information(self, "Custom Titles Loaded", f"Loaded {len(self.custom_titles_list)} line-by-line custom title(s).")

    def _upload_brand_txt(self):
        path, _ = QFileDialog.getOpenFileName(self, "Upload Brand Title + Content TXT", "", "Text Files (*.txt)")
        if path and os.path.exists(path):
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                self.uploaded_txt_map = parse_brand_txt_file(f.read())
            QMessageBox.information(self, "TXT Loaded", f"Parsed {len(self.uploaded_txt_map)} brand entry/entries from TXT file.")

    def _show_txt_format(self):
        QMessageBox.information(self, "TXT Upload Format", f"Use this format in your .txt file:\n\n{SAMPLE_TXT_FORMAT}")

    def _start_batch_generation(self):
        source_title = self.source_title_input.text().strip()
        source_content = self.source_content_edit.toPlainText().strip()
        source_brand = self.source_brand_input.text().strip()
        brands = [b.strip() for b in self.target_brands_edit.toPlainText().splitlines() if b.strip()]

        if not source_content or not brands:
            QMessageBox.warning(self, "Missing Input", "Please provide Source Content and at least one Target Brand.")
            return
        if not source_brand:
            source_brand = "Auto-Detected"

        is_opt_b = self.gen_opt_b_rad.isChecked()
        mode_name = "Option B" if is_opt_b else "Option A"
        title_opt = self.title_option_combo.currentText()

        # Replace competitor phone numbers ONLY if checkbox in Step 2 is checked
        if self.replace_phones_cb.isChecked():
            raw_pool = self._get_raw_phone_pool()
            if not raw_pool:
                QMessageBox.warning(self, "Missing Phone", "Please enter at least a Primary Phone Number in Step 1 to replace competitor numbers.")
                return
            source_title = replace_competitor_phone_numbers(source_title, phone_pool=raw_pool, format_fn=self._format_single_phone)
            source_content = replace_competitor_phone_numbers(source_content, phone_pool=raw_pool, format_fn=self._format_single_phone)

        custom_assigned_titles: Optional[List[str]] = None
        if title_opt == "Only Custom Title (TXT)":
            if not self.custom_titles_list:
                QMessageBox.warning(self, "Missing Custom Titles TXT", "Please click 'Upload Custom Titles (.txt)' first.")
                return
            custom_assigned_titles = assign_custom_titles_to_brands(
                brands, self.custom_titles_list, source_title or "Guide", source_brand
            )

        jobs = []
        for idx, b in enumerate(brands):
            txt_pair = self.uploaded_txt_map.get(b.lower()) or self.uploaded_txt_map.get("__default__") or ("", "")
            c_title = custom_assigned_titles[idx] if custom_assigned_titles is not None else txt_pair[0]
            jobs.append({
                "mode": mode_name,
                "source_brand": source_brand,
                "target_brand": b,
                "source_title": source_title or f"{b} Guide",
                "source_content": source_content,
                "use_contextual_ai": self.contextual_ai_cb.isChecked(),
                "title_option": title_opt,
                "txt_title": c_title,
                "txt_content": txt_pair[1],
                "topic": self.topic_input.text().strip(),
                "keywords": self.keywords_input.text().strip(),
                "country": self.country_combo.currentText(),
                "language": self.language_combo.currentText(),
            })

        self.gen_batch_btn.setEnabled(False)
        self.batch_progress.setValue(0)
        self.batch_worker = MultiBrandBatchWorker(jobs, self)
        self.batch_worker.progress.connect(self._on_batch_progress)
        self.batch_worker.finished_all.connect(self._on_batch_finished)
        self.batch_worker.start()

    def _on_batch_progress(self, cur: int, total: int, msg: str):
        self.batch_progress.setValue(int((cur / total) * 100) if total else 0)
        self.batch_status_lbl.setText(msg)

    def _on_batch_finished(self, count: int, msg: str):
        self.gen_batch_btn.setEnabled(True)
        self.batch_status_lbl.setText(msg)
        self._refresh_review_table()
        QMessageBox.information(self, "Batch Complete", msg)

    def _refresh_review_table(self):
        rows = get_brand_versions(limit=100)
        self._cached_rows = {r["id"]: r for r in rows}
        self.review_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self.review_table.setItem(i, 0, QTableWidgetItem(str(r["id"])))
            self.review_table.setItem(i, 1, QTableWidgetItem(r["target_brand"]))
            self.review_table.setItem(i, 2, QTableWidgetItem(r["generation_mode"]))
            self.review_table.setItem(i, 3, QTableWidgetItem(r["title_option"]))
            st_item = QTableWidgetItem(r["approval_status"])
            st_item.setForeground(Qt.green if r["approval_status"] == "APPROVED" else Qt.yellow)
            self.review_table.setItem(i, 4, st_item)

    def _on_row_selected(self):
        selected = self.review_table.selectedItems()
        if not selected:
            return
        rec_id = int(self.review_table.item(selected[0].row(), 0).text())
        rec = self._cached_rows.get(rec_id)
        if rec:
            self.current_version_id = rec_id
            self.review_title_edit.setText(rec["final_title"])
            self.review_content_edit.setPlainText(rec["final_content"])

    def _approve_selected(self):
        if self.current_version_id is None:
            QMessageBox.warning(self, "No Selection", "Please select a brand row from the table first.")
            return
        update_brand_version(
            self.current_version_id,
            final_title=self.review_title_edit.text().strip(),
            final_content=self.review_content_edit.toPlainText().strip(),
            approval_status="APPROVED",
        )
        self._refresh_review_table()

    def _approve_all(self):
        for vid in getattr(self, "_cached_rows", {}):
            update_brand_version(vid, approval_status="APPROVED")
        self._refresh_review_table()

    def _clear_queue(self):
        clear_brand_versions()
        self.current_version_id = None
        self.review_title_edit.clear()
        self.review_content_edit.clear()
        self._refresh_review_table()
