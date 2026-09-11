import os
import sys
import json
import traceback
import subprocess
from AnyQt.QtCore import pyqtSignal, QThread
from AnyQt.QtWidgets import QWidget, QVBoxLayout

class InsightWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, model_config, top_words_limit=30, widgets_dir=None, addon_root=None):
        super().__init__()
        self.model_config = model_config
        self.top_words_limit = top_words_limit
        self.widgets_dir = widgets_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.addon_root = addon_root or os.path.abspath(os.path.join(self.widgets_dir, '..'))

    def run(self):
        try:
            model_name = self.model_config.get("model_name")
            model_file = self.model_config.get("model_file")

            if not model_file or not os.path.exists(model_file):
                self.error.emit(f"Invalid model file path for {model_name}")
                return

            worker_script = os.path.join(self.widgets_dir, "topic_insights", "topic_insights_worker.py")
            level = self.model_config.get("level", "sub")
            cmd = [sys.executable, worker_script, model_file, model_name, str(self.top_words_limit), level]


            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            stdout, stderr = process.communicate()

            if process.returncode != 0:
                self.error.emit(f"Worker failed:\n{stderr}")
                return

            try:
                output = stdout.strip()
                start = output.find('[')
                end = output.rfind(']')
                if start != -1 and end != -1:
                    json_str = output[start:end+1]
                    data = json.loads(json_str)
                    self.finished.emit(data)
                else:
                    self.error.emit(f"No JSON found in stdout.\nSTDOUT:\n{stdout}")
            except Exception as e:
                self.error.emit(f"Failed to parse worker output: {str(e)}\nRaw output: {stdout}")

        except Exception as e:
            self.error.emit(traceback.format_exc())

class VisContainer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 30, 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'drawer') and self.drawer.isVisible():
            w = self.drawer.expanded_width if self.drawer.expanded else self.drawer.collapsed_width
            self.drawer.setGeometry(self.width() - w, 0, w, self.height())
            self.drawer.raise_()
