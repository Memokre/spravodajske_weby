from AnyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QFrame
)
from AnyQt.QtCore import Qt
from Addons.Czech_journals.widgets.common.style import P, hover_color

class ExportDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent, Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.selected_format = None

        self.setFixedWidth(300)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        frame = QFrame(self)
        frame.setStyleSheet(f"""
            QFrame {{
                background-color: {P.WHITE};
                border: 1px solid {P.SLATE_300};
                border-radius: 8px;
            }}
        """)
        frame_layout = QVBoxLayout(frame)
        frame_layout.setContentsMargins(14, 12, 14, 14)
        frame_layout.setSpacing(10)

        header = QHBoxLayout()
        lbl_title = QLabel("Export Graph")
        lbl_title.setStyleSheet(f"font-size: 14px; font-weight: bold; color: {P.SLATE_800};")
        header.addWidget(lbl_title)
        header.addStretch()

        btn_close = QPushButton("✕")
        btn_close.setFixedSize(24, 24)
        btn_close.setToolTip("Close dialog")
        btn_close.setAccessibleName("Close dialog")
        btn_close.setStyleSheet(f"""
            QPushButton {{
                border: none;
                background: transparent;
                font-size: 13px;
                font-weight: bold;
                color: {P.SLATE_500};
                border-radius: 12px;
            }}
            QPushButton:hover {{
                background-color: {P.SLATE_100};
                color: {P.SLATE_800};
            }}
        """)
        btn_close.clicked.connect(self.reject)
        header.addWidget(btn_close)
        frame_layout.addLayout(header)

        btn_svg = QPushButton("Vector SVG (.svg)\nScalable vector graphics for papers")
        btn_svg.setStyleSheet(f"""
            QPushButton {{
                padding: 10px;
                background-color: {P.INFO};
                border: 1px solid {P.INFO};
                border-radius: 6px;
                font-weight: 600;
                font-size: 12px;
                color: white;
                text-align: left;
            }}
            QPushButton:hover {{ background-color: {hover_color(P.INFO)}; }}
        """)
        btn_svg.clicked.connect(self._choose_svg)
        frame_layout.addWidget(btn_svg)

        btn_png = QPushButton("Image PNG (.png)\nHigh-resolution raster screenshot")
        btn_png.setStyleSheet(f"""
            QPushButton {{
                padding: 10px;
                background-color: {P.SLATE_100};
                border: 1px solid {P.SLATE_300};
                border-radius: 6px;
                font-weight: 600;
                font-size: 12px;
                color: {P.SLATE_800};
                text-align: left;
            }}
            QPushButton:hover {{ background-color: {P.SLATE_200}; }}
        """)
        btn_png.clicked.connect(self._choose_png)
        frame_layout.addWidget(btn_png)

        layout.addWidget(frame)

    def _choose_svg(self):
        self.selected_format = "SVG"
        self.accept()

    def _choose_png(self):
        self.selected_format = "PNG"
        self.accept()
