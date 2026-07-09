from AnyQt.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QTextEdit, QScrollArea, QFrame
from AnyQt.QtCore import Qt, QTimer
from Orange.widgets import gui
import json
from Addons.Czech_journals.widgets.news_scraper.smart_orchestrator import validate_and_format_date, process_metadata_text, find_selector_in_html

class RefineFieldDialog(QDialog):
    def __init__(self, category, initial_text, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Refine {category.upper()}")
        self.setMinimumWidth(400)
        self.category = category
        self.raw_text = initial_text
        self.split_char = None
        self.split_index = 0
        self.final_processed_text = initial_text
        self.main_layout = QVBoxLayout(self)
        self.setLayout(self.main_layout)
        self.main_layout.addWidget(QLabel(f"<b>Refining:</b> '{self.raw_text}'"))
        
        box = gui.widgetBox(self, "Splitting")
        self.edit_char = QLineEdit()
        self.edit_char.textChanged.connect(self.update_preview)
        box.layout().addWidget(self.edit_char)
        
        self.spin_idx = QSpinBox()
        self.spin_idx.valueChanged.connect(self.update_preview)
        box.layout().addWidget(self.spin_idx)
        self.main_layout.addWidget(box)
        
        if category == "date":
            btn = QPushButton("Auto-Extract Date", clicked=self.on_auto_date)
            self.main_layout.addWidget(btn)
        
        self.preview_label = QLabel(f"Preview: {self.raw_text}")
        self.preview_label.setStyleSheet("color: green; font-weight: bold;")
        self.main_layout.addWidget(self.preview_label)
        
        btns = QHBoxLayout()
        btns.addWidget(QPushButton("Apply", clicked=self.accept))
        btns.addWidget(QPushButton("Cancel", clicked=self.reject))
        self.main_layout.addLayout(btns)

    def update_preview(self):
        self.split_char = self.edit_char.text() or None
        self.split_index = self.spin_idx.value()
        self.final_processed_text = process_metadata_text(self.raw_text, self.split_char, self.split_index)
        self.preview_label.setText(f"Preview: {self.final_processed_text}")

    def on_auto_date(self):
        res = validate_and_format_date(self.raw_text)
        if res:
            self.final_processed_text = res
            self.preview_label.setText(f"Found: {res}")

    def get_data(self):
        return {"text": self.final_processed_text, "split_char": self.split_char, "split_index": self.split_index}

class VerificationGallery(QDialog):
    def __init__(self, test_map, scraped_articles, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Verification Gallery")
        self.resize(900, 700)
        layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        vbox = QVBoxLayout(container)
        scroll.setWidget(container)
        layout.addWidget(scroll)
        
        results_by_url = {a['url']: a for a in scraped_articles}
        for url, category in test_map.items():
            card = QFrame()
            card.setStyleSheet("background-color: white; margin-bottom: 10px; border: 1px solid #ddd;")
            cvbox = QVBoxLayout(card)
            
            res = results_by_url.get(url)
            status = "✓ SUCCESS" if res and len(res.get('body', '')) > 100 else "✗ FAILED"
            color = "#4CAF50" if "✓" in status else "#f44336"
            
            header = QLabel(f"<b>{status} | Category: {category}</b>")
            header.setStyleSheet(f"color: white; background-color: {color}; padding: 5px;")
            cvbox.addWidget(header)
            cvbox.addWidget(QLabel(f"URL: {url}"))
            
            if res:
                cvbox.addWidget(QLabel(f"<b>Title:</b> {res.get('title')}<br><b>Author:</b> {res.get('author')}"))
                body = QTextEdit()
                body.setPlainText(res.get('body', '')[:300])
                body.setReadOnly(True)
                body.setMaximumHeight(80)
                cvbox.addWidget(body)
            vbox.addWidget(card)
        layout.addWidget(QPushButton("Close", clicked=self.accept))
