import os
import json
from .loader import get_topic_maps_dir, get_topic_models_dir, find_topic_model_file

_DISCOVERED_MODELS_CACHE = {"sig": None, "items": None}

def is_model_downloaded(model_name):
    model_file = find_topic_model_file(model_name)
    if not model_file or not os.path.exists(model_file):
        return False
    if "word2vec" in model_name.lower() or "glove" in model_name.lower():
        if model_file.endswith(".kv"):
            vectors_path = f"{model_file}.vectors.npy"
            if not os.path.exists(vectors_path):
                return False
        centroids_path = os.path.join(os.path.dirname(model_file), "topic_centroids.npy")
        if not os.path.exists(centroids_path):
            return False
    if model_file.endswith("model_config.json"):
        mdir = os.path.dirname(model_file)
        centroids_path = os.path.join(mdir, "topic_centroids.npy")
        transformer_dir = os.path.join(mdir, "transformer")
        has_onnx = os.path.isfile(os.path.join(mdir, "model_quantized.onnx")) or os.path.isfile(os.path.join(mdir, "model.onnx"))
        if not os.path.exists(centroids_path) or not (os.path.isdir(transformer_dir) or has_onnx):
            return False
    return True

def discover_topic_models():
    maps_dir = get_topic_maps_dir()
    if not os.path.exists(maps_dir):
        return []

    json_files = [
        fname for fname in sorted(os.listdir(maps_dir))
        if fname.endswith(".json")
        and "super" not in fname.lower()
        and "cache" not in fname.lower()
        and "merged" not in fname.lower()
    ]
    sig = (
        maps_dir,
        tuple((f, os.path.getmtime(os.path.join(maps_dir, f))) for f in json_files),
    )
    if _DISCOVERED_MODELS_CACHE["sig"] == sig and _DISCOVERED_MODELS_CACHE["items"] is not None:
        return [dict(item, is_downloaded=is_model_downloaded(item["model_name"])) for item in _DISCOVERED_MODELS_CACHE["items"]]

    discovered = []
    for fname in json_files:
        fpath = os.path.join(maps_dir, fname)
        base_name = os.path.splitext(fname)[0]
        meta_info = {}
        data = None
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict) and "_meta" in data:
                    meta_info = data["_meta"]
        except Exception:
            pass

        model_name = meta_info.get("model_name", base_name)
        orange_name = meta_info.get("orange_name", model_name)
        if orange_name == model_name and isinstance(data, dict):
            topic_count = len([k for k in data.keys() if k.startswith("Topic_") or k.startswith("SuperTopic_")])
            if topic_count > 0:
                orange_name = f"{model_name} ({topic_count} Topics)"
        hf_repo = meta_info.get("hf_repo", "Memokre/spravodajske_weby")
        hf_folder = meta_info.get("hf_folder", f"TOPIC_MODELING/{model_name}")

        downloaded = is_model_downloaded(model_name)

        discovered.append({
            "model_name": model_name,
            "orange_name": orange_name,
            "map_file": fpath,
            "hf_repo": hf_repo,
            "hf_folder": hf_folder,
            "is_downloaded": downloaded
        })

    _DISCOVERED_MODELS_CACHE["sig"] = sig
    _DISCOVERED_MODELS_CACHE["items"] = [dict(item) for item in discovered]
    return discovered
