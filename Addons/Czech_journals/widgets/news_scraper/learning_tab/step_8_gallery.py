from AnyQt.QtWidgets import QWidget, QVBoxLayout, QLabel, QScrollArea, QFrame, QTextEdit, QHBoxLayout, QLineEdit, QPushButton, QMenu
from AnyQt.QtCore import Qt

class StepGallery(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        layout = QVBoxLayout(self)
        
        layout.addWidget(QLabel("<h2>STEP 8: Test Results Gallery</h2>"))
        layout.addWidget(QLabel("Verify the extracted data across different sections. If something is wrong, right-click the card to block that path, or go back to refine selectors."))
        
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.container = QWidget()
        self.vbox = QVBoxLayout(self.container)
        self.scroll.setWidget(self.container)
        layout.addWidget(self.scroll, 1)
        
        save_row = QHBoxLayout()
        save_row.addWidget(QLabel("<b>Friendly Name:</b>"))
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("e.g. iDnes.cz")
        save_row.addWidget(self.name_input)
        
        self.btn_save = QPushButton("· Save Rules & Finish ·", clicked=self.parent.on_save_all)
        self.btn_save.setStyleSheet("padding: 15px; background-color: #4CAF50; color: white; font-weight: bold; font-size: 14px;")
        save_row.addWidget(self.btn_save)
        layout.addLayout(save_row)
        
        self.results_by_url = {}

    def populate(self, test_map, scraped_articles):
        for i in reversed(range(self.vbox.count())):
            w = self.vbox.itemAt(i).widget()
            if w: w.setParent(None)
            
        self.results_by_url = {a['url']: a for a in scraped_articles}
        
        for url, category in test_map.items():
            card = QFrame()
            card.setContextMenuPolicy(Qt.CustomContextMenu)
            card.customContextMenuRequested.connect(lambda pos, u=url, c=category: self.show_context(pos, u, c))
            card.setStyleSheet("background-color: white; margin-bottom: 10px; border: 1px solid #ddd; border-radius: 4px;")
            cvbox = QVBoxLayout(card)
            
            res = self.results_by_url.get(url)
            status = "✓ SUCCESS" if res and len(res.get('body', '')) > 100 else "✗ FAILED"
            color = "#4CAF50" if "✓" in status else "#f44336"
            
            header = QLabel(f"<b>{status} | Category: {category}</b>")
            header.setStyleSheet(f"color: white; background-color: {color}; padding: 8px; border-top-left-radius: 4px; border-top-right-radius: 4px;")
            cvbox.addWidget(header)
            
            url_lbl = QLabel(f"<a href='{url}'>{url}</a>")
            url_lbl.setOpenExternalLinks(True)
            cvbox.addWidget(url_lbl)
            
            if res:
                meta = QLabel(f"<b>Title:</b> {res.get('title')}<br><b>Author:</b> {res.get('author')}<br><b>Date:</b> {res.get('date')}")
                meta.setWordWrap(True)
                cvbox.addWidget(meta)
                
                body = QTextEdit()
                body_text = res.get('body', '')
                body.setPlainText(body_text[:500] + ("..." if len(body_text) > 500 else ""))
                body.setReadOnly(True)
                body.setMaximumHeight(100)
                body.setStyleSheet("background-color: #f5f5f5; border: 1px solid #eee;")
                cvbox.addWidget(body)
            else:
                cvbox.addWidget(QLabel("<i>Failed to extract anything or connect.</i>"))
                
            self.vbox.addWidget(card)
            
        # Try auto-fill name
        first_url = next(iter(test_map.keys()), "")
        from urllib.parse import urlparse
        if first_url:
            self.name_input.setText(urlparse(first_url).netloc)

    def show_context(self, pos, url, category):
        menu = QMenu()
        block_act = menu.addAction(f"Block Category: {category}")
        action = menu.exec_(self.sender().mapToGlobal(pos))
        if action == block_act:
            self.parent.on_block_path_from_gallery(category)
