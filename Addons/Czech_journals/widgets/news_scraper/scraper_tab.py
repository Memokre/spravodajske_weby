from AnyQt.QtWidgets import (
    QWidget, QListWidget, QCheckBox, QListWidgetItem, QSpinBox, 
    QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QMessageBox
)
from AnyQt.QtGui import QIcon, QColor, QPixmap, QPainter
from AnyQt.QtCore import Qt, QSize
from Orange.widgets import gui
from Addons.Czech_journals.widgets.news_scraper import orchestrator

class ScraperTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__(parent_tab) 
        self.main = main_widget
        self.is_scraping = False
        self._updating = False
        
        self.main_layout = QVBoxLayout()
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(self.main_layout)

        # Row 1: Source Selection
        box_source = gui.widgetBox(self)
        title_layout = QHBoxLayout()
        title_label = QLabel("<b>Select Sources</b>")
        title_layout.addWidget(title_label)
        
        # Legend Button (Question Mark)
        self.btn_legend = QPushButton("?")
        self.btn_legend.setFixedSize(20, 20)
        self.btn_legend.setToolTip("Show Status Legend")
        self.btn_legend.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                border-radius: 10px;
                font-weight: bold;
                border: none;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
        """)
        self.btn_legend.clicked.connect(self.show_legend)
        title_layout.addStretch()
        title_layout.addWidget(self.btn_legend)
        box_source.layout().addLayout(title_layout)

        self.chk_all = QCheckBox("SELECT ALL")
        self.chk_all.setStyleSheet("font-weight: bold; margin-bottom: 5px;")
        self.chk_all.stateChanged.connect(self.on_all_changed)
        box_source.layout().addWidget(self.chk_all)

        self.source_list = QListWidget()
        self.source_list.itemChanged.connect(self.on_item_changed)
        
        sources = orchestrator.get_available_sources()
        for src in sources:
            item = QListWidgetItem(src)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
            # Initial state: Gray dot
            item.setIcon(self.create_dot_icon("gray"))
            self.source_list.addItem(item)
        box_source.layout().addWidget(self.source_list)
        self.main_layout.addWidget(box_source)

        # Row 2: Configuration
        box_settings = gui.widgetBox(self, "Settings")
        gui.checkBox(box_settings, self.main, "match_urls_from_db", 
                     label="Match Article URLs from DB",
                     tooltip="if activated, already scraped articles found again on the webpage will be returned from the database")
        
        gui.separator(box_settings, height=10)
        
        limit_box = gui.hBox(box_settings)
        gui.label(limit_box, self, "Article Limit (per source):")
        self.spin_limit = QSpinBox()
        self.spin_limit.setRange(1, 1000)
        self.spin_limit.setValue(20)
        limit_box.layout().addWidget(self.spin_limit)
        self.main_layout.addWidget(box_settings)

        # Row 3: Control
        box_control = gui.widgetBox(self, "Control")
        self.btn_toggle = gui.button(box_control, self, "START SCRAPING", callback=self.toggle_scraping)
        self.update_button_style(scraping=False)
        self.main_layout.addWidget(box_control)

    def create_dot_icon(self, color_name):
        """Creates a circular dot icon of a given color."""
        size = 12
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.transparent)
        
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        
        color_map = {
            "green": QColor("#4CAF50"),
            "yellow": QColor("#FFEB3B"),
            "red": QColor("#F44336"),
            "gray": QColor("#9E9E9E"),
            "blue": QColor("#2196F3")
        }
        
        color = color_map.get(color_name, QColor("gray"))
        painter.setBrush(color)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(1, 1, size-2, size-2)
        painter.end()
        
        return QIcon(pixmap)

    def show_legend(self):
        msg = QMessageBox(self)
        msg.setWindowTitle("Scraper Status Legend")
        msg.setIcon(QMessageBox.NoIcon) # Removed Information icon to avoid system sound
        msg.setText("<b>Status Signaling Guide:</b>")
        msg.setInformativeText(
            "<ul style='margin-left: -20px;'>"
            "<li><span style='color: #2196F3;'>●</span> <b>Blue:</b> Running... (Actively scraping)</li>"
            "<li><span style='color: #4CAF50;'>●</span> <b>Green:</b> Success! (Limit met or all new articles found)</li>"
            "<li><span style='color: #F44336;'>●</span> <b>Red:</b> Critical Failure! (Front page unreachable or 0 articles found)</li>"
            "<li><span style='color: #FFEB3B;'>●</span> <b>Yellow:</b> Partial Success. (Scraper finished but returned fewer articles than requested)</li>"
            "<li><span style='color: #9E9E9E;'>●</span> <b>Gray:</b> Idle / Pending.</li>"
            "</ul>"
        )
        msg.exec_()

    def update_button_style(self, scraping=False):
        color = "#f44336" if scraping else "#4CAF50"
        text = "STOP SCRAPING" if scraping else "START SCRAPING"
        self.btn_toggle.setText(text)
        self.btn_toggle.setStyleSheet(f"background-color: {color}; color: white; font-weight: bold; padding: 10px; border-radius: 4px;")

    def toggle_scraping(self):
        # Disable the button immediately to prevent double-taps
        self.btn_toggle.setEnabled(False)
        
        if self.is_scraping:
            self.stop_scraping()
        else:
            self.start_scraping()

    def start_scraping(self):
        selected_sources = self.get_selected_sources()
        if not selected_sources:
            self.main.log("Error: No sources selected.")
            self.btn_toggle.setEnabled(True) # Re-enable if validation fails
            return

        # Reset all selected sources to gray before starting (orchestrator will set them to blue)
        for i in range(self.source_list.count()):
            item = self.source_list.item(i)
            if item.checkState() == Qt.Checked:
                item.setIcon(self.create_dot_icon("gray"))

        self.is_scraping = True
        self.update_button_style(scraping=True)
        self.btn_toggle.setEnabled(True) # Re-enable so user can click "STOP"
        self.main.should_stop = False
        self.main.start_scraping(selected_sources, self.spin_limit.value())

    def stop_scraping(self):
        self.main.should_stop = True
        self.main.log("Stopping requested...")
        self.btn_toggle.setText("Stopping...")
        self.btn_toggle.setEnabled(False)

    def update_status(self, source_name, color):
        """Live update of a source status dot."""
        for i in range(self.source_list.count()):
            item = self.source_list.item(i)
            if item.text() == source_name:
                item.setIcon(self.create_dot_icon(color))
                break

    def on_finished(self, statuses=None):
        self.is_scraping = False
        self.update_button_style(scraping=False)
        self.btn_toggle.setEnabled(True)
        
        if statuses:
            for i in range(self.source_list.count()):
                item = self.source_list.item(i)
                name = item.text()
                if name in statuses:
                    item.setIcon(self.create_dot_icon(statuses[name]))

    def on_all_changed(self, state):
        if self._updating: return
        self._updating = True
        for i in range(self.source_list.count()):
            self.source_list.item(i).setCheckState(state)
        self._updating = False

    def on_item_changed(self, item):
        if self._updating: return
        self._updating = True
        all_checked = all(self.source_list.item(i).checkState() == Qt.Checked for i in range(self.source_list.count()))
        self.chk_all.setChecked(all_checked)
        self._updating = False

    def get_selected_sources(self):
        return [self.source_list.item(i).text() for i in range(self.source_list.count()) if self.source_list.item(i).checkState() == Qt.Checked]
