import sys
import subprocess
from AnyQt.QtCore import pyqtSignal, QThread


def update_download_progress(bar, val):
    if bar is None:
        return
    if val < 0:
        bar.setRange(0, 0)
    else:
        if bar.minimum() == 0 and bar.maximum() == 0:
            bar.setRange(0, 100)
        bar.setValue(val)


def terminate_process(proc, timeout=1.5):
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=timeout)
            except Exception:
                proc.kill()
                try:
                    proc.wait(timeout=timeout)
                except Exception:
                    pass
    except Exception:
        pass


class SubprocessDownloadWorker(QThread):
    progress = pyqtSignal(int)
    log_msg = pyqtSignal(str)
    finished = pyqtSignal(str, bool)

    def __init__(self, model_key, checker_script):
        super().__init__()
        self.model_key = model_key
        self.checker_script = checker_script
        self.process = None
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True
        terminate_process(self.process)

    def run(self):
        cmd = [sys.executable, self.checker_script, "download", self.model_key]
        result = False
        try:
            self.log_msg.emit(f"Starting download for {self.model_key} model...")
            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            for line in iter(self.process.stdout.readline, ""):
                if self.is_stopped:
                    terminate_process(self.process)
                    return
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
                    result = True
                    return
                elif line.startswith("ERROR_"):
                    self.log_msg.emit(f"Download error: {line}")
                    result = False
                    return
                else:
                    self.log_msg.emit(line)
            self.process.wait()
            result = (self.process.returncode == 0)
        except Exception as e:
            if not self.is_stopped:
                self.log_msg.emit(f"Subprocess download exception: {e}")
            result = False
        finally:
            if self.process is not None:
                try:
                    if self.process.stdout is not None:
                        self.process.stdout.close()
                except Exception:
                    pass
                try:
                    if self.process.poll() is None:
                        if self.is_stopped:
                            terminate_process(self.process)
                        else:
                            self.process.wait(timeout=2.0)
                except Exception:
                    pass
                self.process = None
            if not self.is_stopped:
                self.finished.emit(self.model_key, result)
