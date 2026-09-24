import os
import sys
import threading
import datetime
import traceback
import faulthandler

def get_playground_dir():
    candidate = os.path.dirname(os.path.abspath(__file__))
    root_playground = None
    for _ in range(6):
        if os.path.isfile(os.path.join(candidate, "GEMINI.md")):
            root_playground = os.path.join(candidate, "playground")
            break
        candidate = os.path.dirname(candidate)
    if root_playground:
        os.makedirs(root_playground, exist_ok=True)
        return os.path.abspath(root_playground)
    fallback = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "playground"))
    os.makedirs(fallback, exist_ok=True)
    return fallback

_FAULT_FILE = None

def init_crash_handlers():
    global _FAULT_FILE
    try:
        p_dir = get_playground_dir()
        crash_log_path = os.path.join(p_dir, "crash_faulthandler.log")
        if _FAULT_FILE is None or _FAULT_FILE.closed:
            _FAULT_FILE = open(crash_log_path, "a", encoding="utf-8")
        faulthandler.enable(file=_FAULT_FILE, all_threads=True)

        def custom_excepthook(exc_type, exc_value, exc_tb):
            log_error("UNCAUGHT_GLOBAL_EXCEPTION", exc_value, exc_tb)
            sys.__excepthook__(exc_type, exc_value, exc_tb)

        sys.excepthook = custom_excepthook

        if hasattr(threading, "excepthook"):
            def thread_excepthook(args):
                log_error(f"THREAD_EXCEPTION_{args.thread.name}", args.exc_value, args.exc_traceback)
            threading.excepthook = thread_excepthook
    except Exception:
        pass

def log_trace(step_name, detail=""):
    try:
        p_dir = get_playground_dir()
        trace_path = os.path.join(p_dir, "similarity_trace.log")
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        line = f"[{now_str}] [TRACE] {step_name}"
        if detail:
            line = f"{line} | {detail}"
        line = f"{line}\n"
        with open(trace_path, "a", encoding="utf-8") as f:
            f.write(line)
            f.flush()
    except Exception:
        pass

def log_error(location, exc, exc_tb=None):
    try:
        p_dir = get_playground_dir()
        error_path = os.path.join(p_dir, "similarity_error.log")
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        if exc_tb:
            formatted_tb = "".join(traceback.format_exception(type(exc), exc, exc_tb))
        else:
            formatted_tb = traceback.format_exc()
        header = f"\n{'='*70}\n[{now_str}] ERROR AT: {location}\nMessage: {exc}\n{'='*70}\n"
        with open(error_path, "a", encoding="utf-8") as f:
            f.write(header)
            f.write(formatted_tb)
            f.write("\n")
            f.flush()
        if _FAULT_FILE and not _FAULT_FILE.closed:
            _FAULT_FILE.flush()
    except Exception:
        pass
