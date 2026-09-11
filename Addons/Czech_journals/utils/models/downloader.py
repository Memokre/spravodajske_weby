import os
import sys

def download_hf_subfolder(hf_repo, hf_folder, models_dir=None):
    from huggingface_hub import snapshot_download
    if not models_dir:
        addon_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        models_dir = os.path.join(addon_root, "DATA", "models")
    os.makedirs(models_dir, exist_ok=True)
    snapshot_download(
        repo_id=hf_repo,
        allow_patterns=f"{hf_folder}/*",
        local_dir=models_dir
    )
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
        print("SUCCESS", flush=True)
    except Exception as e:
        print(f"ERROR:{e}", flush=True)
        sys.exit(1)

if __name__ == "__main__":
    main()
