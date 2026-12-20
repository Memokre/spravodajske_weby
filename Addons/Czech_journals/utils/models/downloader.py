import os
import sys

def download_hf_subfolder(hf_repo, hf_folder, models_dir=None):
    from transformers import AutoTokenizer
    from huggingface_hub import snapshot_download
    if not models_dir:
        from Addons.Czech_journals.utils.models.loader import get_models_root_dir
        models_dir = get_models_root_dir()
    os.makedirs(models_dir, exist_ok=True)
    snapshot_download(
        repo_id=hf_repo,
        allow_patterns=f"{hf_folder}/**",
        local_dir=models_dir
    )
    model_dir = os.path.join(models_dir, *hf_folder.strip("/\\").split("/"))
    cfg_path = os.path.join(model_dir, "model_config.json")
    local_transformer_dir = os.path.join(model_dir, "transformer")
    if os.path.isfile(cfg_path) and not os.path.isdir(local_transformer_dir):
        import json
        with open(cfg_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        hf_name = cfg.get("hf_name")
        if hf_name:
            from transformers import AutoTokenizer
            tok = AutoTokenizer.from_pretrained(hf_name)
            os.makedirs(local_transformer_dir, exist_ok=True)
            tok.save_pretrained(local_transformer_dir)
    return True

def main():
    if len(sys.argv) < 3:
        print("Usage: python downloader.py <hf_repo> <hf_folder>")
        sys.exit(1)
    hf_repo = sys.argv[1]
    hf_folder = sys.argv[2]
    print(f"DOWNLOADING:{hf_folder}", flush=True)
    try:
        download_hf_subfolder(hf_repo, hf_folder)
        model_name = os.path.basename(hf_folder.rstrip("/\\"))
        if hf_folder.startswith("TOPIC_MODELING/"):
            from Addons.Czech_journals.utils.models.registry import is_model_downloaded
            if not is_model_downloaded(model_name):
                raise RuntimeError(f"Downloaded files for '{model_name}' are incomplete (missing transformer/ or centroids).")
        print("SUCCESS", flush=True)
    except Exception as e:
        print(f"ERROR:{e}", flush=True)
        sys.exit(1)

if __name__ == "__main__":
    main()
