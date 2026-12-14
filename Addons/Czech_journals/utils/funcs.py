import re
import math
import numpy as np
from datetime import datetime
from typing import Dict, Any, Optional, List

try:
    from Orange.data import Table, Domain, StringVariable, TimeVariable
    HAS_ORANGE = True
except ImportError:
    HAS_ORANGE = False
from Addons.Czech_journals.utils.signals import Corpus, HAS_CORPUS
import dateutil.parser

def to_unix_timestamp(val: Any) -> float:
    if val is None:
        return float('nan')
    if hasattr(val, "is_special") and val.is_special():
        return float('nan')
    if hasattr(val, "value"):
        val = val.value
    if isinstance(val, (int, float, np.number)):
        if math.isnan(val):
            return float('nan')
        f_val = float(val)
        if f_val > 1000000000000:
            f_val /= 1000.0
        return f_val
    if isinstance(val, datetime):
        return val.timestamp()
    if hasattr(val, "timestamp") and callable(getattr(val, "timestamp")):
        try:
            return val.timestamp()
        except Exception:
            pass
    s = str(val).strip()
    if not s or s.lower() in ('none', 'nan', 'unknown', 'null', '?'):
        return float('nan')
    try:
        f_val = float(s)
        if not math.isnan(f_val):
            if f_val > 1000000000000:
                f_val /= 1000.0
            return f_val
    except ValueError:
        pass
    from Addons.Czech_journals.utils.corpus import parse_date_value
    dt = parse_date_value(val)
    if dt is not None:
        try:
            return dt.timestamp()
        except Exception:
            pass
    return float('nan')

def from_unix_timestamp(ts: float, default: str = "Unknown") -> str:
    try:
        if np.isnan(ts):
            return default
        return datetime.fromtimestamp(ts).isoformat()
    except Exception:
        return default

def transform_to_corpus(rows: List[Dict[str, Any]]) -> Optional['Corpus']:
    if not HAS_ORANGE or not rows:
        return None

    valid_rows = [r for r in rows if isinstance(r, dict)]
    if not valid_rows:
        return None

    all_keys = set()
    for r in valid_rows:
        all_keys.update(r.keys())

    title_var = StringVariable("title")
    source_var = StringVariable("source")
    author_var = StringVariable("author")
    url_var = StringVariable("url")
    date_var = TimeVariable("date_published", have_date=1, have_time=1)

    all_metas = [title_var, source_var, author_var, url_var, date_var]

    text_var = None
    if "full_content" in all_keys:
        text_var = StringVariable("full_content")
        all_metas.append(text_var)

    tagged_var = None
    if "tagged_content" in all_keys:
        tagged_var = StringVariable("tagged_content")
        all_metas.append(tagged_var)

    filtered_var = None
    if "filtered_content" in all_keys:
        filtered_var = StringVariable("filtered_content")
        all_metas.append(filtered_var)

    base_keys = {'title', 'source', 'author', 'full_content', 'url', 'date_published', 'date', 'tagged_content', 'filtered_content', 'configdata'}
    extra_keys = []
    for r in valid_rows:
        for k in r.keys():
            if k not in base_keys and k not in extra_keys:
                extra_keys.append(k)

    extra_vars = [StringVariable(k) for k in extra_keys]
    all_metas.extend(extra_vars)
    from Addons.Czech_journals.utils.corpus import CONFIGDATA_META, merge_configdata
    cd_var = StringVariable(CONFIGDATA_META)
    all_metas.append(cd_var)

    domain = Domain(attributes=[], metas=all_metas)

    meta_values = []
    for row in valid_rows:
        val = (
            row.get('date_published')
            or row.get('date')
            or row.get('datetime')
            or row.get('published')
            or row.get('scraped_at')
            or row.get('created')
        )
        time_val = to_unix_timestamp(val)

        def _s(v, default=""):
            return default if v is None else str(v)

        row_vals = [
            _s(row.get('title'), 'Unknown'),
            _s(row.get('source'), 'Unknown'),
            _s(row.get('author'), 'Unknown'),
            _s(row.get('url'), ''),
            time_val
        ]
        if text_var is not None:
            row_vals.append(_s(row.get('full_content'), ''))
        if tagged_var is not None:
            row_vals.append(_s(row.get('tagged_content'), ''))
        if filtered_var is not None:
            row_vals.append(_s(row.get('filtered_content'), ''))

        for k in extra_keys:
            extra_val = row.get(k, '')
            row_vals.append("" if extra_val is None else str(extra_val))

        row_vals.append(
            merge_configdata(
                row.get(CONFIGDATA_META),
                state={"text_role": "raw", "producer": "source"},
                step="source",
            )
        )

        meta_values.append(row_vals)

    X = np.empty((len(valid_rows), 0))
    M = np.array(meta_values, dtype=object)

    try:
        corpus = Corpus.from_numpy(domain, X, None, metas=M)
        text_features = []
        if filtered_var is not None:
            text_features.append(filtered_var)
        if text_var is not None:
            text_features.append(text_var)
        if text_features and hasattr(corpus, "set_text_features"):
            corpus.set_text_features(text_features)
        return corpus
    except Exception:
        return None

def mark_workflow_unsaved(widget: Any) -> None:
    try:
        signal_mgr = getattr(widget, "signalManager", None)
        if signal_mgr is None:
            return
        scheme = signal_mgr.parent()
        if scheme is None:
            return
        parent = getattr(scheme, "parent", lambda: None)()
        scheme_widget = getattr(parent, "scheme_widget", None) if parent is not None else None
        if scheme_widget is not None and hasattr(scheme_widget, "isModified") and hasattr(scheme_widget, "setModified"):
            if not scheme_widget.isModified():
                scheme_widget.setModified(True)
    except Exception:
        pass


def _get_frozen_dir() -> str:
    import os
    from Addons.Czech_journals.utils.database.core import DB_DIR
    frozen_dir = os.path.realpath(os.path.join(os.path.dirname(DB_DIR), "frozen"))
    os.makedirs(frozen_dir, exist_ok=True)
    return frozen_dir


def _validate_snapshot_id(snapshot_id: str) -> str:
    import uuid
    if not snapshot_id or not isinstance(snapshot_id, str):
        return ""
    try:
        parsed = uuid.UUID(snapshot_id.strip())
    except (ValueError, AttributeError):
        return ""
    return str(parsed)


def get_frozen_snapshot_path(snapshot_id: str) -> str:
    import os
    clean_id = _validate_snapshot_id(snapshot_id)
    if not clean_id:
        raise ValueError("Invalid snapshot id")
    frozen_dir = _get_frozen_dir()
    target = os.path.realpath(os.path.join(frozen_dir, f"{clean_id}.pkl.gz"))
    if os.path.commonpath([frozen_dir, target]) != frozen_dir:
        raise ValueError("Snapshot path escapes frozen directory")
    return target


def save_frozen_snapshot(snapshot_id: str, data: Any) -> bool:
    if not snapshot_id or data is None:
        return False
    import gzip
    import os
    import pickle
    import tempfile
    tmp_path = ""
    try:
        path = get_frozen_snapshot_path(snapshot_id)
        frozen_dir = os.path.dirname(path)
        fd, tmp_path = tempfile.mkstemp(prefix=".snap_", suffix=".pkl.gz.tmp", dir=frozen_dir)
        os.close(fd)
        with gzip.open(tmp_path, "wb") as f:
            pickle.dump(data, f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp_path, path)
        return True
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass
        return False


def load_frozen_snapshot(snapshot_id: str) -> Any:
    if not snapshot_id:
        return None
    import gzip
    import os
    import pickle
    try:
        path = get_frozen_snapshot_path(snapshot_id)
        if not os.path.exists(path):
            return None
        with gzip.open(path, "rb") as f:
            return pickle.load(f)
    except Exception:
        return None


def delete_frozen_snapshot(snapshot_id: str) -> None:
    if not snapshot_id:
        return
    import os
    try:
        path = get_frozen_snapshot_path(snapshot_id)
        if os.path.exists(path):
            os.remove(path)
    except Exception:
        pass


def sweep_orphaned_snapshots(exclude_id: str = "", max_age_days: int = 30) -> None:
    import os
    import time
    try:
        frozen_dir = _get_frozen_dir()
        now = time.time()
        cutoff = now - max_age_days * 86400
        clean_exclude = _validate_snapshot_id(exclude_id)
        for name in os.listdir(frozen_dir):
            full = os.path.realpath(os.path.join(frozen_dir, name))
            if os.path.commonpath([frozen_dir, full]) != frozen_dir:
                continue
            if name.endswith(".tmp"):
                try:
                    if os.path.getmtime(full) < now - 3600:
                        os.remove(full)
                except Exception:
                    pass
                continue
            if name.endswith(".pkl.gz"):
                if clean_exclude and name == f"{clean_exclude}.pkl.gz":
                    continue
                try:
                    if os.path.getmtime(full) < cutoff:
                        os.remove(full)
                except Exception:
                    pass
    except Exception:
        pass


def style_freeze_button(btn: Any, frozen: bool, export_btn: Any = None) -> None:
    if btn is None:
        return
    btn.blockSignals(True)
    btn.setChecked(bool(frozen))
    btn.blockSignals(False)
    if frozen:
        btn.setStyleSheet(
            "QPushButton { background-color: #0284c7; color: white; border: 2px solid #0369a1; "
            "border-radius: 4px; font-size: 18px; }"
        )
    else:
        btn.setStyleSheet(
            "QPushButton { background-color: #607D8B; color: white; border-radius: 4px; font-size: 18px; }"
        )
    if export_btn is not None:
        export_btn.setEnabled(not bool(frozen))


def handle_freeze_toggle(widget: Any, checked: bool, btn_freeze: Any, btn_export: Any) -> None:
    import uuid
    from AnyQt.QtCore import QThread, pyqtSignal
    widget.freeze_outputs = bool(checked)
    if widget.freeze_outputs:
        last_out = getattr(widget, "_last_emitted_corpus", None)
        if last_out is not None:
            cur_id = _validate_snapshot_id(getattr(widget, "frozen_snapshot_id", ""))
            if not cur_id:
                cur_id = str(uuid.uuid4())
            widget.frozen_snapshot_id = cur_id
            if hasattr(widget, "log_activity"):
                widget.log_activity("Freezing outputs (saving snapshot)...")
            style_freeze_button(btn_freeze, True, export_btn=btn_export)

            class _SnapshotSaveThread(QThread):
                done = pyqtSignal(bool, str)

                def run(self):
                    ok = save_frozen_snapshot(cur_id, last_out)
                    self.done.emit(ok, cur_id)

            prev = getattr(widget, "_snapshot_save_thread", None)
            if prev is not None and prev.isRunning():
                prev.wait(2000)

            t = _SnapshotSaveThread(widget)

            def _on_done(ok: bool, saved_id: str) -> None:
                if ok and getattr(widget, "freeze_outputs", False) and getattr(widget, "frozen_snapshot_id", "") == saved_id:
                    if hasattr(widget, "log_activity"):
                        widget.log_activity("Outputs FROZEN (snapshot saved).")
                    mark_workflow_unsaved(widget)
                elif not ok:
                    widget.freeze_outputs = False
                    widget.frozen_snapshot_id = ""
                    style_freeze_button(btn_freeze, False, export_btn=btn_export)
                    if hasattr(widget, "log_activity"):
                        widget.log_activity("ERROR: Failed to save frozen output snapshot.")

            t.done.connect(_on_done)
            widget._snapshot_save_thread = t
            t.start()
            return
        else:
            widget.log_activity("Outputs FROZEN (no active output yet; exports blocked).")
    else:
        old_id = getattr(widget, "frozen_snapshot_id", "")
        if old_id:
            delete_frozen_snapshot(old_id)
            widget.frozen_snapshot_id = ""
        widget.log_activity("Outputs UNFROZEN.")
    style_freeze_button(btn_freeze, widget.freeze_outputs, export_btn=btn_export)
    mark_workflow_unsaved(widget)


def restore_frozen_outputs(widget: Any, corpus_cls: Any = None) -> None:
    sweep_orphaned_snapshots(exclude_id=getattr(widget, "frozen_snapshot_id", ""))
    if not getattr(widget, "freeze_outputs", False) or not getattr(widget, "frozen_snapshot_id", ""):
        return
    if not _validate_snapshot_id(widget.frozen_snapshot_id):
        if hasattr(widget, "Warning") and hasattr(widget.Warning, "missing_upstream"):
            widget.Warning.missing_upstream("Invalid frozen snapshot ID; unfreeze and re-run to refresh.")
        if hasattr(widget, "log_activity"):
            widget.log_activity("WARNING: Invalid frozen snapshot ID rejected.")
        return
    corpus = load_frozen_snapshot(widget.frozen_snapshot_id)
    if corpus is None:
        if hasattr(widget, "Warning") and hasattr(widget.Warning, "missing_upstream"):
            widget.Warning.missing_upstream("Frozen output snapshot is missing or unreadable; unfreeze and re-run to refresh.")
        if hasattr(widget, "log_activity"):
            widget.log_activity("WARNING: Frozen output snapshot could not be restored (file missing or corrupt).")
        if hasattr(widget.Outputs, "corpus") and widget.Outputs.corpus is not None:
            widget.Outputs.corpus.send(None)
        if hasattr(widget.Outputs, "data") and widget.Outputs.data is not None:
            widget.Outputs.data.send(None)
        return
    widget._last_emitted_corpus = corpus
    if corpus_cls is not None and isinstance(corpus, corpus_cls) and hasattr(widget.Outputs, "corpus"):
        widget.Outputs.corpus.send(corpus)
    if hasattr(widget.Outputs, "data"):
        widget.Outputs.data.send(corpus)
    if hasattr(widget, "log_activity"):
        widget.log_activity(f"Restored frozen outputs ({len(corpus)} rows).")