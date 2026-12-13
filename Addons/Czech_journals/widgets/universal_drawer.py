from AnyQt.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QTextBrowser, QFrame
from AnyQt.QtCore import Qt
from Addons.Czech_journals.widgets.common.style import P

class UniversalDrawer(QFrame):
    def __init__(self, parent_vis_area):
        super().__init__(parent_vis_area)
        self.expanded = False
        self.expanded_width = 400
        self.collapsed_width = 30
        self.setStyleSheet("background-color: transparent; border: none;")
        
        self.drawer_layout = QHBoxLayout(self)
        self.drawer_layout.setContentsMargins(0, 0, 0, 0)
        self.drawer_layout.setSpacing(0)
        
        self.btn_drawer_toggle = QPushButton("S\nH\nO\nW\n \nA\nR\nT\nI\nC\nL\nE")
        self.btn_drawer_toggle.setFixedWidth(self.collapsed_width)
        self.btn_drawer_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_drawer_toggle.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                border: none;
                border-left: 1px solid {P.SLATE_300};
                font-weight: bold;
                color: {P.SLATE_500};
                padding-top: 10px;
            }}
            QPushButton:hover {{ background-color: rgba(226, 232, 240, 0.5); }}
        """)
        self.drawer_layout.addWidget(self.btn_drawer_toggle)
        
        self.drawer_content = QWidget()
        self.drawer_content.setStyleSheet(f"background-color: white; border-left: 1px solid {P.SLATE_300};")
        self.drawer_content_layout = QVBoxLayout(self.drawer_content)
        self.drawer_content_layout.setContentsMargins(15, 15, 15, 15)
        
        self.lbl_article_title = QLabel("Title")
        self.lbl_article_title.setStyleSheet(f"font-size: 14pt; font-weight: bold; color: {P.SLATE_800}; border: none;")
        self.lbl_article_title.setWordWrap(True)
        self.drawer_content_layout.addWidget(self.lbl_article_title)
        
        self.lbl_article_meta = QLabel("Source | Author | Date")
        self.lbl_article_meta.setStyleSheet(f"font-size: 10pt; color: {P.SLATE_500}; margin-bottom: 10px; border: none;")
        self.lbl_article_meta.setWordWrap(True)
        self.drawer_content_layout.addWidget(self.lbl_article_meta)
        
        self.txt_article_body = QTextBrowser()
        self.txt_article_body.setStyleSheet(f"""
            QTextBrowser {{
                background-color: {P.SLATE_100};
                border: 1px solid {P.SLATE_200};
                border-radius: 4px;
                padding: 10px;
                font-family: Arial, sans-serif;
                font-size: 11pt;
                color: {P.SLATE_500};
            }}
        """)
        self.drawer_content_layout.addWidget(self.txt_article_body)
        
        self.drawer_layout.addWidget(self.drawer_content)
        self.drawer_content.hide()
        
        self.parent_vis_area = parent_vis_area
        self.btn_drawer_toggle.clicked.connect(self.toggle_drawer)

    def toggle_drawer(self):
        self.expanded = not self.expanded
        if self.expanded:
            self.drawer_content.show()
            self.btn_drawer_toggle.setText("H\nI\nD\nE")
            self.btn_drawer_toggle.setStyleSheet(f"""
        QPushButton {{
            background-color: {P.SLATE_100};
            border: none;
            border-right: 1px solid {P.SLATE_300};
            font-weight: bold;
            color: {P.SLATE_500};
            padding-top: 10px;
        }}
        QPushButton:hover {{ background-color: {P.SLATE_200}; }}
    """)
        else:
            self.drawer_content.hide()
            self.btn_drawer_toggle.setText("S\nH\nO\nW\n \nA\nR\nT\nI\nC\nL\nE")
            self.btn_drawer_toggle.setStyleSheet(f"""
        QPushButton {{
            background-color: transparent;
            border: none;
            border-left: 1px solid {P.SLATE_300};
            font-weight: bold;
            color: {P.SLATE_500};
            padding-top: 10px;
        }}
        QPushButton:hover {{ background-color: rgba(226, 232, 240, 0.5); }}
    """)
        
        self.update_geometry()

    def update_geometry(self):
        w = self.expanded_width if self.expanded else self.collapsed_width
        self.setGeometry(self.parent_vis_area.width() - w, 0, w, self.parent_vis_area.height())
        self.raise_()

    def render_article(self, title, source, author, date, body):
        self.lbl_article_title.setText(title)
        self.lbl_article_meta.setText(f"{source} | {author} | {date}")
        self.txt_article_body.setPlainText(body if body else "No text available.")

    def render_from_corpus(self, inst, title_var, source_var, author_var, date_var, body_var, title):
        def get_val(var, fallback):
            if var:
                val = inst[var]
                if not (isinstance(val, float) and __import__('math').isnan(val)):
                    if var == date_var:
                        try:
                            from Addons.Czech_journals.utils.funcs import from_unix_timestamp
                            dt_str = from_unix_timestamp(float(val), default=fallback)
                            if dt_str != fallback:
                                return dt_str.replace("T", " ")
                        except Exception:
                            pass
                    str_val = var.str_val(val)
                    if str_val != "nan" and str_val != "Unknown":
                        return str_val
            return fallback

        source = get_val(source_var, "Unknown Source")
        author = get_val(author_var, "Unknown Author")
        date = get_val(date_var, "Unknown Date")
        body = get_val(body_var, "No text available.")

        self.render_article(title, source, author, date, body)
