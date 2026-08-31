import os
import sys
import urllib.request
import zipfile

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ADDON_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, "..", ".."))
NER_MODELS_DIR = os.path.join(ADDON_ROOT, "DATA", "models", "NER")

NAMETAG_DIR = os.path.join(NER_MODELS_DIR, "nametag")
NAMETAG_FILE = os.path.join(NAMETAG_DIR, "czech-cnec2.0-140304.ner")
NAMETAG_URL = "https://lindat.mff.cuni.cz/repository/server/api/core/bitstreams/d5a9dec0-c1a4-4fe2-b8a3-2ff68622f19d/content"

ROBECZECH_DIR = os.path.join(NER_MODELS_DIR, "robeczech_ner")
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

    config_path = os.path.join(ROBECZECH_DIR, "config.json")
    model_weight1 = os.path.join(ROBECZECH_DIR, "model.safetensors")
    model_weight2 = os.path.join(ROBECZECH_DIR, "pytorch_model.bin")
    if os.path.exists(config_path) and (os.path.exists(model_weight1) or os.path.exists(model_weight2)):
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

    try:
        os.makedirs(ROBECZECH_DIR, exist_ok=True)
        print("DOWNLOADING")
        print("PROGRESS:10", flush=True)
        snapshot_download(
            repo_id=ROBECZECH_REPO,
            local_dir=ROBECZECH_DIR,
            local_dir_use_symlinks=False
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
