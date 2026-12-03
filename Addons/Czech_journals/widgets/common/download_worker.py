import sys
import subprocess
from AnyQt.QtCore import pyqtSignal, QThread


class SubprocessDownloadWorker(QThread):
    progress = pyqtSignal(int)
    log_msg = pyqtSignal(str)
    finished = pyqtSignal(str, bool)

    def __init__(self, model_key, checker_script):
        super().__init__()
        self.model_key = model_key
        self.checker_script = checker_script
        self.process = None

    def run(self):
        cmd = [sys.executable, self.checker_script, "download", self.model_key]
        try:
            self.log_msg.emit(f"Starting download for {self.model_key} model...")
            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            for line in iter(self.process.stdout.readline, ""):
                line = line.strip()
                if not line:
                    continue
                if line.startswith("PROGRESS:"):
                    try:
                        p_val = int(line.split(":", 1)[1])
                        self.progress.emit(p_val)
                    except ValueError:
                        pass
                elif line == "SUCCESS":
                    self.log_msg.emit(f"{self.model_key} model downloaded successfully.")
                    self.finished.emit(self.model_key, True)
                    return
                elif line.startswith("ERROR_"):
                    self.log_msg.emit(f"Download error: {line}")
                    self.finished.emit(self.model_key, False)
                    return
                else:
                    self.log_msg.emit(line)
            self.process.wait()
            if self.process.returncode == 0:
                self.finished.emit(self.model_key, True)
            else:
                self.finished.emit(self.model_key, False)
        except Exception as e:
            self.log_msg.emit(f"Subprocess download exception: {e}")
            self.finished.emit(self.model_key, False)
