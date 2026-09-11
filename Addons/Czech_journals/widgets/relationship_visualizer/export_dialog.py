from AnyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QFrame
)
from AnyQt.QtCore import Qt

class ExportDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent, Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.selected_format = None

        self.setFixedWidth(300)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        frame = QFrame(self)
        frame.setStyleSheet("""
            QFrame {
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
            }
        """)
        frame_layout = QVBoxLayout(frame)
        frame_layout.setContentsMargins(14, 12, 14, 14)
        frame_layout.setSpacing(10)

        header = QHBoxLayout()
        lbl_title = QLabel("Export Graph")
        lbl_title.setStyleSheet("font-size: 14px; font-weight: bold; color: #0f172a;")
        header.addWidget(lbl_title)
        header.addStretch()

        btn_close = QPushButton("✕")
        btn_close.setFixedSize(24, 24)
        btn_close.setStyleSheet("""
            QPushButton {
                border: none;
                background: transparent;
                font-size: 13px;
                font-weight: bold;
                color: #64748b;
                border-radius: 12px;
            }
            QPushButton:hover {
                background-color: #f1f5f9;
                color: #0f172a;
            }
        """)
        btn_close.clicked.connect(self.reject)
        header.addWidget(btn_close)
        frame_layout.addLayout(header)

        btn_svg = QPushButton("Vector SVG (.svg)\nScalable vector graphics for papers")
        btn_svg.setStyleSheet("""
            QPushButton {
                padding: 10px;
                background-color: #3b82f6;
                border: 1px solid #2563eb;
                border-radius: 6px;
                font-weight: 600;
                font-size: 12px;
                color: white;
                text-align: left;
            }
            QPushButton:hover { background-color: #2563eb; }
        """)
        btn_svg.clicked.connect(self._choose_svg)
        frame_layout.addWidget(btn_svg)

        btn_png = QPushButton("Image PNG (.png)\nHigh-resolution raster screenshot")
        btn_png.setStyleSheet("""
            QPushButton {
                padding: 10px;
                background-color: #f8fafc;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                font-weight: 600;
                font-size: 12px;
                color: #1e293b;
                text-align: left;
            }
            QPushButton:hover { background-color: #e2e8f0; }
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
