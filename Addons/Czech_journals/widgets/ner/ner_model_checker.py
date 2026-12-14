import os
import sys
import urllib.request
import zipfile

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, "..", "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from Addons.Czech_journals.utils.models import get_ner_models_dir, get_ner_model_path

NER_MODELS_DIR = get_ner_models_dir()
NAMETAG_FILE = get_ner_model_path("nametag")
NAMETAG_DIR = os.path.dirname(NAMETAG_FILE)
NAMETAG_URL = "https://lindat.mff.cuni.cz/repository/server/api/core/bitstreams/d5a9dec0-c1a4-4fe2-b8a3-2ff68622f19d/content"

ROBECZECH_DIR = get_ner_model_path("robeczech")
ROBECZECH_REPO = "Babelscape/wikineural-multilingual-ner"


def check_nametag():
    try:
        import ufal.nametag
    except ImportError:
        print("ERROR_IMPORT:ufal.nametag is not installed. Please run pip install ufal.nametag")
        return False

    if os.path.exists(NAMETAG_FILE) and os.path.getsize(NAMETAG_FILE) > 1000000:
        print("EXISTS")
        return True
    print("NOT_FOUND")
    return False

def _is_connection_error(exc: Exception) -> bool:
    import socket
    import urllib.error
    if isinstance(exc, (ConnectionError, TimeoutError, socket.timeout, urllib.error.URLError)):
        return True
    msg = str(exc).lower()
    return any(tok in msg for tok in ("connection", "timed out", "timeout", "offline", "name resolution", "dns", "max retries"))


def download_nametag():
    import tempfile
    zip_temp = ""
    ner_temp = ""
    try:
        os.makedirs(NAMETAG_DIR, exist_ok=True)
        print("DOWNLOADING")
        fd, zip_temp = tempfile.mkstemp(prefix=".cnec_", suffix=".zip.tmp", dir=NAMETAG_DIR)
        os.close(fd)
        ner_temp = NAMETAG_FILE + ".tmp"

        with urllib.request.urlopen(NAMETAG_URL, timeout=30) as resp:
            total_size = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            last_pct = -1
            with open(zip_temp, "wb") as out_f:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out_f.write(chunk)
                    downloaded += len(chunk)
                    if total_size > 0:
                        pct = min(100, int(downloaded * 100 / total_size))
                        if pct != last_pct:
                            last_pct = pct
                            print(f"PROGRESS:{pct}", flush=True)

        found = False
        with zipfile.ZipFile(zip_temp, "r") as z:
            for member in z.namelist():
                if member.endswith("czech-cnec2.0-140304.ner"):
                    with z.open(member) as source, open(ner_temp, "wb") as target:
                        while True:
                            buf = source.read(65536)
                            if not buf:
                                break
                            target.write(buf)
                    found = True
                    break

        if not found or not os.path.exists(ner_temp) or os.path.getsize(ner_temp) <= 1000000:
            print("ERROR_DOWNLOAD:Downloaded file is incomplete or corrupted.")
            return False

        os.replace(ner_temp, NAMETAG_FILE)
        ner_temp = ""
        print("SUCCESS")
        return True
    except Exception as e:
        print(f"ERROR_DOWNLOAD:{e}")
        return False
    finally:
        for tmp_f in (zip_temp, ner_temp):
            if tmp_f and os.path.exists(tmp_f):
                try:
                    os.remove(tmp_f)
                except Exception:
                    pass

def check_robeczech():
    try:
        import torch
        import transformers
    except ImportError as e:
        print(f"ERROR_IMPORT:Missing dependencies: {e}. Please run pip install torch transformers")
        return False

    from Addons.Czech_journals.utils.models import is_ner_model_available
    if is_ner_model_available("robeczech"):
        print("EXISTS")
        return True
    print("NOT_FOUND")
    return False

def download_robeczech():
    try:
        import torch
        import transformers
        from huggingface_hub import snapshot_download
    except ImportError as e:
        print(f"ERROR_IMPORT:{e}")
        return False

    target_dir = get_ner_model_path("robeczech")
    try:
        os.makedirs(target_dir, exist_ok=True)
        print("DOWNLOADING")
        print("PROGRESS:-1", flush=True)
        download_success = False
        primary_error = None
        try:
            snapshot_download(
                repo_id="Memokre/spravodajske_weby",
                allow_patterns="NER/robeczech_ner_int8/*",
                local_dir=os.path.dirname(target_dir)
            )
            src_sub = os.path.join(os.path.dirname(target_dir), "NER", "robeczech_ner_int8")
            if os.path.isdir(src_sub):
                import shutil
                for item_name in os.listdir(src_sub):
                    s_item = os.path.join(src_sub, item_name)
                    d_item = os.path.join(target_dir, item_name)
                    if os.path.isdir(s_item):
                        shutil.copytree(s_item, d_item, dirs_exist_ok=True)
                    else:
                        shutil.copy2(s_item, d_item)
            from Addons.Czech_journals.utils.models import is_ner_model_available
            download_success = is_ner_model_available("robeczech")
        except Exception as e:
            primary_error = e
            download_success = False

        if not download_success:
            if primary_error is not None and _is_connection_error(primary_error):
                raise primary_error
            try:
                snapshot_download(
                    repo_id=ROBECZECH_REPO,
                    local_dir=target_dir
                )
            except Exception as fb_err:
                if primary_error is not None:
                    raise RuntimeError(f"Primary download failed ({primary_error}); fallback failed ({fb_err})") from fb_err
                raise
        print("PROGRESS:100", flush=True)
        print("SUCCESS")
        return True
    except Exception as e:
        print(f"ERROR_DOWNLOAD:{e}")
        return False

def main():
    if len(sys.argv) < 3:
        print("Usage: python ner_model_checker.py [check|download] [nametag|robeczech]")
        sys.exit(1)

    action = sys.argv[1].lower()
    engine = sys.argv[2].lower()

    if action == "check":
        if engine == "nametag":
            check_nametag()
        elif engine == "robeczech":
            check_robeczech()
        else:
            print("UNKNOWN_ENGINE")
    elif action == "download":
        if engine == "nametag":
            download_nametag()
        elif engine == "robeczech":
            download_robeczech()
        else:
            print("UNKNOWN_ENGINE")

if __name__ == "__main__":
    main()
