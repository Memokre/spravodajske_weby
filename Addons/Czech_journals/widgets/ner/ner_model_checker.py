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

def download_nametag():
    try:
        os.makedirs(NAMETAG_DIR, exist_ok=True)
        print("DOWNLOADING")
        zip_temp = os.path.join(NAMETAG_DIR, "temp_cnec.zip")

        def reporthook(count, block_size, total_size):
            if total_size > 0:
                percent = int(count * block_size * 100 / total_size)
                if percent <= 100:
                    print(f"PROGRESS:{percent}", flush=True)

        urllib.request.urlretrieve(NAMETAG_URL, zip_temp, reporthook)
        
        with zipfile.ZipFile(zip_temp, 'r') as z:
            for member in z.namelist():
                if member.endswith("czech-cnec2.0-140304.ner"):
                    with z.open(member) as source, open(NAMETAG_FILE, 'wb') as target:
                        target.write(source.read())
                    break

        if os.path.exists(zip_temp):
            os.remove(zip_temp)

        if os.path.exists(NAMETAG_FILE) and os.path.getsize(NAMETAG_FILE) > 1000000:
            print("SUCCESS")
            return True
        else:
            print("ERROR_DOWNLOAD:Downloaded file is incomplete or corrupted.")
            return False
    except Exception as e:
        print(f"ERROR_DOWNLOAD:{e}")
        return False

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
        print("PROGRESS:10", flush=True)
        download_success = False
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
                    if not os.path.exists(d_item):
                        if os.path.isdir(s_item):
                            shutil.copytree(s_item, d_item)
                        else:
                            shutil.copy2(s_item, d_item)
            from Addons.Czech_journals.utils.models import is_ner_model_available
            download_success = is_ner_model_available("robeczech")
        except Exception:
            download_success = False

        if not download_success:
            snapshot_download(
                repo_id=ROBECZECH_REPO,
                local_dir=target_dir
            )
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
