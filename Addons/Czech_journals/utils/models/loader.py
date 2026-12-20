import os
import json
import numpy as np

def get_addon_root():
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def get_user_data_dir():
    from Addons.Czech_journals.utils.database.core import DB_DIR
    return os.path.dirname(DB_DIR)


def get_models_root_dir():
    return os.path.join(get_user_data_dir(), "models")


def _resolve_model_subdir(sub):
    path = os.path.join(get_models_root_dir(), sub)
    os.makedirs(path, exist_ok=True)
    return path


def get_topic_models_dir():
    return _resolve_model_subdir("TOPIC_MODELING")


def get_topic_maps_dir():
    return os.path.join(get_addon_root(), "DATA", "topicmaps")


def get_ner_models_dir():
    return _resolve_model_subdir("NER")


def get_sentiment_models_dir():
    return _resolve_model_subdir("SENTIMENT")

def get_sentiment_model_path(model_name):
    lowered = model_name.lower()
    if "emotion" in lowered:
        int8_path = os.path.join(get_sentiment_models_dir(), "emotion_roberta_int8")
        if os.path.isdir(int8_path):
            return int8_path
        return os.path.join(get_sentiment_models_dir(), "emotion_roberta")
    if "robeczech" in lowered or "polarity" in lowered:
        int8_path = os.path.join(get_sentiment_models_dir(), "robeczech_sentiment_int8")
        if os.path.isdir(int8_path):
            return int8_path
        return os.path.join(get_sentiment_models_dir(), "robeczech_sentiment")
    return os.path.join(get_sentiment_models_dir(), model_name)

def _is_valid_json_file(path):
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        return False
    try:
        with open(path, "r", encoding="utf-8") as f:
            json.load(f)
        return True
    except Exception:
        return False


def _has_nonempty_weight(path, candidates):
    for name in candidates:
        fp = os.path.join(path, name)
        if os.path.isfile(fp) and os.path.getsize(fp) > 1024:
            return True
    return False


def is_sentiment_model_available(model_name):
    path = get_sentiment_model_path(model_name)
    if not path or not os.path.isdir(path):
        return False
    has_config = _is_valid_json_file(os.path.join(path, "config.json"))
    has_weights = _has_nonempty_weight(path, (
        "model_quantized.onnx",
        "model.onnx",
        "pytorch_model_quantized.pt",
        "model.safetensors",
        "pytorch_model.bin",
    ))
    return has_config and has_weights

def get_ner_model_path(engine_name):
    lowered = engine_name.lower()
    if "nametag" in lowered:
        return os.path.join(get_ner_models_dir(), "nametag", "czech-cnec2.0-140304.ner")
    if "robeczech" in lowered:
        int8_path = os.path.join(get_ner_models_dir(), "robeczech_ner_int8")
        if os.path.isdir(int8_path):
            return int8_path
        return os.path.join(get_ner_models_dir(), "robeczech_ner")
    return None

def is_ner_model_available(engine_name):
    path = get_ner_model_path(engine_name)
    if not path:
        return False
    lowered = engine_name.lower()
    if "nametag" in lowered:
        return os.path.isfile(path) and os.path.getsize(path) > 1000000
    if "robeczech" in lowered:
        if not os.path.isdir(path):
            return False
        has_config = _is_valid_json_file(os.path.join(path, "config.json"))
        has_weights = _has_nonempty_weight(path, (
            "model_quantized.onnx",
            "pytorch_model_quantized.pt",
            "model.safetensors",
            "pytorch_model.bin",
        ))
        return has_config and has_weights
    return False

def find_topic_model_file(model_name):
    mdir = os.path.join(get_topic_models_dir(), model_name)
    if not os.path.exists(mdir):
        return None
    cfg_file = os.path.join(mdir, "model_config.json")
    if os.path.exists(cfg_file):
        return cfg_file
    for fname in sorted(os.listdir(mdir)):
        if fname.endswith(".kv"):
            return os.path.join(mdir, fname)
    for fname in sorted(os.listdir(mdir)):
        if fname.endswith(".bin") or fname.endswith(".model"):
            return os.path.join(mdir, fname)
    return None

def is_bert_topic_model(model_name="", model_file=""):
    if model_file and str(model_file).endswith("model_config.json"):
        return True
    lowered = str(model_name or "").lower()
    return any(tok in lowered for tok in ("bert", "minilm", "retromae", "e5"))


def load_topic_model(model_file, model_type):
    if not os.path.exists(model_file):
        raise FileNotFoundError(f"Model file not found: {model_file}")

    if is_bert_topic_model(model_type, model_file):
        model_dir = os.path.dirname(model_file) if os.path.isfile(model_file) else model_file
        cfg_path = model_file if model_file.endswith("model_config.json") else os.path.join(model_dir, "model_config.json")
        config = {}
        if os.path.exists(cfg_path):
            with open(cfg_path, "r", encoding="utf-8") as f:
                config = json.load(f)
        centroids_path = os.path.join(model_dir, "topic_centroids.npy")
        if not os.path.exists(centroids_path):
            raise FileNotFoundError(f"topic_centroids.npy missing for {model_type} at {centroids_path}")
        centroids = np.load(centroids_path)

        local_transformer_dir = os.path.join(model_dir, "transformer")
        onnx_model_path = os.path.join(model_dir, "model_quantized.onnx")
        if not os.path.isfile(onnx_model_path):
            onnx_model_path = os.path.join(model_dir, "model.onnx")
        use_onnx = os.path.isfile(onnx_model_path)

        from transformers import AutoTokenizer
        if os.path.isdir(local_transformer_dir):
            tokenizer = AutoTokenizer.from_pretrained(local_transformer_dir, local_files_only=True)
        elif use_onnx and config.get("hf_name"):
            tokenizer = AutoTokenizer.from_pretrained(config["hf_name"])
            os.makedirs(local_transformer_dir, exist_ok=True)
            tokenizer.save_pretrained(local_transformer_dir)
        else:
            raise FileNotFoundError(
                f"Local transformer directory missing for {model_type} at {local_transformer_dir}. Please download the model first."
            )

        ort_session = None

        if use_onnx:
            try:
                import onnxruntime as ort
                sess_options = ort.SessionOptions()
                sess_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                ort_session = ort.InferenceSession(onnx_model_path, sess_options, providers=["CPUExecutionProvider"])
            except Exception:
                ort_session = None

        if ort_session is not None:
            return {
                "type": "bert",
                "backend": "onnx",
                "model_type": model_type,
                "session": ort_session,
                "tokenizer": tokenizer,
                "centroids": centroids,
                "num_topics": centroids.shape[0],
                "max_len": config.get("max_len", 128),
                "dim": config.get("dim", centroids.shape[1]),
                "model_dir": model_dir
            }

        from transformers import AutoModel
        model = AutoModel.from_pretrained(local_transformer_dir, local_files_only=True)
        model.eval()

        return {
            "type": "bert",
            "backend": "pytorch",
            "model_type": model_type,
            "model": model,
            "tokenizer": tokenizer,
            "centroids": centroids,
            "num_topics": centroids.shape[0],
            "max_len": config.get("max_len", 128),
            "dim": config.get("dim", centroids.shape[1]),
            "model_dir": model_dir
        }

    if model_file.endswith(".model"):
        from gensim.models import LdaModel
        # Gensim LdaModel.load uses pickle; only load models from trusted sources.
        model = LdaModel.load(model_file)
        return {
            "type": "gensim",
            "model_type": model_type,
            "model": model,
            "num_topics": model.num_topics
        }

    is_vector = "Word2Vec" in model_type or "GloVe" in model_type
    if is_vector:
        from gensim.models import KeyedVectors
        if model_file.endswith(".kv"):
            # Gensim KeyedVectors.load uses pickle; only load models from trusted sources.
            try:
                kv = KeyedVectors.load(model_file, mmap="r")
            except Exception:
                kv = KeyedVectors.load(model_file)
        else:
            try:
                kv = KeyedVectors.load_word2vec_format(model_file, binary=True, mmap='r')
            except Exception:
                kv = KeyedVectors.load_word2vec_format(model_file, binary=True)
        centroids_path = os.path.join(os.path.dirname(model_file), "topic_centroids.npy")
        if not os.path.exists(centroids_path):
            raise FileNotFoundError(f"topic_centroids.npy missing for {model_type} at {centroids_path}")
        centroids = np.load(centroids_path)
        mean_path = os.path.join(os.path.dirname(model_file), "mean_vector.npy")
        mean_vec = np.load(mean_path) if os.path.exists(mean_path) else None
        return {
            "type": "vector",
            "model_type": model_type,
            "model": kv,
            "centroids": centroids,
            "mean_vec": mean_vec,
            "num_topics": centroids.shape[0],
            "model_dir": os.path.dirname(model_file)
        }

    import tomotopy as tp
    if "CTM" in model_type:
        model = tp.CTModel.load(model_file)
    elif "PAM" in model_type:
        model = tp.PAModel.load(model_file)
    elif "LDA" in model_type:
        model = tp.LDAModel.load(model_file)
    else:
        raise ValueError(f"Unsupported topic model type: {model_type}")

    is_pam = "PAM" in model_type
    k1 = getattr(model, "k1", None)
    k2 = getattr(model, "k2", None)
    num_topics = k2 if is_pam and k2 else model.k

    return {
        "type": "tomotopy",
        "model_type": model_type,
        "model": model,
        "is_pam": is_pam,
        "k1": k1,
        "k2": k2,
        "num_topics": num_topics
    }

