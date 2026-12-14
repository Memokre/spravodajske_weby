import os
import re
import threading
import urllib.request
from importlib import metadata
from AnyQt.QtCore import QThread, pyqtSignal

_REMOTE_SETUP_URL = "https://raw.githubusercontent.com/Memokre/spravodajske_weby/main/setup.py"
_VERSION_RE = re.compile(r'^\s*VERSION\s*=\s*["\']([^"\']+)["\']', re.M)

_CHECK_LOCK = threading.Lock()
_CHECK_STARTED = False
_CHECK_DONE = False
_UPDATE_MESSAGE = None
_WAITERS = []
_ACTIVE_WORKER = None


def get_local_version():
    setup_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "setup.py")
    )
    if os.path.exists(setup_path):
        try:
            with open(setup_path, "r", encoding="utf-8") as f:
                m = _VERSION_RE.search(f.read())
            if m:
                return m.group(1).strip()
        except Exception:
            pass
    try:
        return metadata.version("Orange3-Czech-Journals")
    except Exception:
        return None


def _parse_version_tuple(ver_str):
    parts = []
    for tok in re.findall(r"\d+", str(ver_str or "")):
        parts.append(int(tok))
    return tuple(parts)


def is_newer_version(remote_ver, local_ver):
    if not remote_ver or not local_ver:
        return False
    try:
        from packaging.version import Version
        return Version(remote_ver) > Version(local_ver)
    except Exception:
        return _parse_version_tuple(remote_ver) > _parse_version_tuple(local_ver)


def fetch_remote_version(timeout=3.0):
    req = urllib.request.Request(
        _REMOTE_SETUP_URL,
        headers={"User-Agent": "Orange3-Czech-Journals-UpdateCheck"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(32768).decode("utf-8", errors="replace")
    m = _VERSION_RE.search(raw)
    return m.group(1).strip() if m else None


class _UpdateCheckWorker(QThread):
    finished_msg = pyqtSignal(object)

    def run(self):
        msg = None
        try:
            local_ver = get_local_version()
            remote_ver = fetch_remote_version(timeout=3.0)
            if is_newer_version(remote_ver, local_ver):
                msg = (
                    f"Newer version v{remote_ver} is available on GitHub "
                    f"(installed: v{local_ver})."
                )
        except Exception:
            msg = None
        self.finished_msg.emit(msg)


def _apply_to_widget(widget, msg):
    if not msg or widget is None:
        return
    try:
        info_cls = getattr(widget, "Information", None)
        if info_cls is not None and hasattr(info_cls, "update_available"):
            info_cls.update_available(msg)
    except RuntimeError:
        pass
    except Exception:
        pass


def _on_worker_done(msg):
    global _CHECK_DONE, _UPDATE_MESSAGE, _ACTIVE_WORKER
    with _CHECK_LOCK:
        _CHECK_DONE = True
        _UPDATE_MESSAGE = msg
        waiters = list(_WAITERS)
        _WAITERS.clear()
        _ACTIVE_WORKER = None
    if msg:
        for w in waiters:
            _apply_to_widget(w, msg)


def check_addon_update_async(widget):
    global _CHECK_STARTED, _ACTIVE_WORKER
    if widget is None:
        return
    with _CHECK_LOCK:
        if _CHECK_DONE:
            msg = _UPDATE_MESSAGE
            if msg:
                _apply_to_widget(widget, msg)
            return
        _WAITERS.append(widget)
        if _CHECK_STARTED:
            return
        _CHECK_STARTED = True
        worker = _UpdateCheckWorker()
        _ACTIVE_WORKER = worker
        worker.finished_msg.connect(_on_worker_done)
        QThread.finished.__get__(worker, QThread).connect(worker.deleteLater)
        worker.start()
