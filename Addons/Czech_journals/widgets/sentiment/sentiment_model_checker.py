import os
import sys

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, "..", "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from Addons.Czech_journals.utils.models import get_sentiment_model_path, is_sentiment_model_available

HF_OFFICIAL_REPO = "Memokre/spravodajske_weby"

MODEL_SPECS = {
    "robeczech": {
        "hf_repo": HF_OFFICIAL_REPO,
        "subfolder": "SENTIMENT/polarity_robeczech_int8",
        "fallback_repo": ""
    },
    "xlmr_sentiment": {
        "hf_repo": "cardiffnlp/twitter-xlm-roberta-base-sentiment-multilingual",
        "subfolder": "",
        "fallback_repo": "cardiffnlp/twitter-xlm-roberta-base-sentiment-multilingual"
    },
    "slovakbert_sentiment": {
        "hf_repo": "crabz/slovakbert-sentiment-analysis",
        "subfolder": "",
        "fallback_repo": "crabz/slovakbert-sentiment-analysis"
    },
    "fernet_c5": {
        "hf_repo": "fav-kky/FERNET-C5",
        "subfolder": "",
        "fallback_repo": "fav-kky/FERNET-C5"
    },
    "czert_b": {
        "hf_repo": "UWB-AIR/Czert-B-base-cased",
        "subfolder": "",
        "fallback_repo": "UWB-AIR/Czert-B-base-cased"
    },
    "emotion_roberta": {
        "hf_repo": HF_OFFICIAL_REPO,
        "subfolder": "SENTIMENT/emotion_roberta_czech_int8",
        "fallback_repo": "visegradmedia-emotion/Emotion_RoBERTa_czech6"
    }
}

def check_model(model_key):
    try:
        import torch
        import transformers
    except ImportError as e:
        print(f"ERROR_IMPORT:Missing dependencies: {e}. Please install torch and transformers")
        return False
    if is_sentiment_model_available(model_key):
        print("EXISTS")
        return True
    print("NOT_FOUND")
    return False

def download_model(model_key):
    try:
        import torch
        import transformers
        from huggingface_hub import snapshot_download
    except ImportError as e:
        print(f"ERROR_IMPORT:{e}")
        return False

    spec = MODEL_SPECS.get(model_key)
    if not spec:
        print(f"ERROR_UNKNOWN_MODEL:{model_key}")
        return False

    target_dir = get_sentiment_model_path(model_key)
    try:
        os.makedirs(target_dir, exist_ok=True)
        print("DOWNLOADING")
        print("PROGRESS:-1", flush=True)

        download_success = False
        primary_error = None
        if spec.get("subfolder"):
            try:
                sub = spec["subfolder"]
                snapshot_download(
                    repo_id=spec["hf_repo"],
                    allow_patterns=f"{sub}/*",
                    local_dir=os.path.dirname(target_dir)
                )
                source_sub = os.path.join(os.path.dirname(target_dir), sub)
                if os.path.isdir(source_sub):
                    import shutil
                    for item_name in os.listdir(source_sub):
                        src_item = os.path.join(source_sub, item_name)
                        dst_item = os.path.join(target_dir, item_name)
                        if os.path.isdir(src_item):
                            shutil.copytree(src_item, dst_item, dirs_exist_ok=True)
                        else:
                            shutil.copy2(src_item, dst_item)
                download_success = is_sentiment_model_available(model_key)
            except Exception as e:
                primary_error = e
                download_success = False

        if not download_success and spec.get("fallback_repo"):
            if primary_error is not None:
                msg = str(primary_error).lower()
                if isinstance(primary_error, (ConnectionError, TimeoutError)) or any(
                    tok in msg for tok in ("connection", "timed out", "timeout", "offline", "name resolution", "dns", "max retries")
                ):
                    raise primary_error
            try:
                snapshot_download(
                    repo_id=spec["fallback_repo"],
                    local_dir=target_dir
                )
            except Exception as fb_err:
                if primary_error is not None:
                    raise RuntimeError(f"Primary download failed ({primary_error}); fallback failed ({fb_err})") from fb_err
                raise
        elif not download_success and primary_error is not None:
            raise primary_error

        if not is_sentiment_model_available(model_key):
            raise RuntimeError(f"Downloaded files for '{model_key}' failed validation (incomplete or incompatible format).")

        print("PROGRESS:100", flush=True)
        print("SUCCESS")
        return True
    except Exception as e:
        print(f"ERROR_DOWNLOAD:{e}")
        return False

def main():
    if len(sys.argv) < 3:
        print("Usage: python sentiment_model_checker.py [check|download] [model_key]")
        sys.exit(1)

    action = sys.argv[1].lower()
    model_key = sys.argv[2].lower()

    if action == "check":
        check_model(model_key)
    elif action == "download":
        download_model(model_key)
    else:
        print("UNKNOWN_ACTION")

if __name__ == "__main__":
    main()
