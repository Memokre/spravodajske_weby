import os
import re
import json
import numpy as np

SIMILARITY_MODELS = [
    {
        "key": "multilingual_e5",
        "name": "Multilingual E5 (ONNX INT8) [Best Quality]",
        "type": "transformer",
        "hf_repo": "Memokre/spravodajske_weby",
        "hf_folder": "TOPIC_MODELING/multilingual_e5",
        "preferred_attr": "full_content",
        "max_len": 256
    },
    {
        "key": "multilingual_minilm",
        "name": "Multilingual MiniLM (ONNX INT8) [Faster]",
        "type": "transformer",
        "hf_repo": "Memokre/spravodajske_weby",
        "hf_folder": "TOPIC_MODELING/multilingual_minilm",
        "preferred_attr": "full_content",
        "max_len": 256
    },
    {
        "key": "word2vec",
        "name": "Word2Vec (Czech News 300d)",
        "type": "vector",
        "hf_repo": "Memokre/spravodajske_weby",
        "hf_folder": "RAW_VECTOR_MODELS/word2vec",
        "preferred_attr": "processed_content"
    },
    {
        "key": "glove",
        "name": "GloVe (Czech News 300d)",
        "type": "vector",
        "hf_repo": "Memokre/spravodajske_weby",
        "hf_folder": "RAW_VECTOR_MODELS/glove",
        "preferred_attr": "processed_content"
    },
    {
        "key": "tfidf",
        "name": "TF-IDF (Lexical Baseline)",
        "type": "tfidf",
        "hf_repo": None,
        "hf_folder": None,
        "preferred_attr": "processed_content"
    }
]

def get_models_base_dir():
    current_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.abspath(os.path.join(current_dir, "..", "..", "DATA", "models"))

def get_model_local_path(model_meta):
    mtype = model_meta["type"]
    mkey = model_meta["key"]
    base_dir = get_models_base_dir()
    if mtype == "transformer":
        return os.path.join(base_dir, "TOPIC_MODELING", mkey, "model_quantized.onnx")
    if mtype == "vector":
        return os.path.join(base_dir, "RAW_VECTOR_MODELS", mkey, f"{mkey}.bin")
    return None

def is_similarity_model_downloaded(model_meta):
    if model_meta["type"] == "tfidf":
        return True
    path = get_model_local_path(model_meta)
    if not path:
        return False
    return os.path.isfile(path) and os.path.getsize(path) > 10000

def resolve_content_attribute(corpus, model_meta):
    if not corpus:
        return None, True, ""
    all_vars = corpus.domain.variables + corpus.domain.metas
    var_names = [v.name for v in all_vars]
    var_lower = {v.name.lower(): v.name for v in all_vars}
    preferred = model_meta["preferred_attr"]
    candidate_preferred = [preferred]
    if preferred == "processed_content":
        candidate_preferred = ["processed_content", "filtered_content", "tagged_content", "lemmatized_content"]
    elif preferred == "full_content":
        candidate_preferred = ["full_content", "body", "content", "clanek", "text"]
    for cand in candidate_preferred:
        if cand in var_names:
            return cand, True, ""
        if cand.lower() in var_lower:
            return var_lower[cand.lower()], True, ""
    fallback_candidates = []
    if preferred == "full_content":
        fallback_candidates = ["processed_content", "filtered_content", "content", "body", "text"]
        reason = "Transformer embeddings yield optimal semantic accuracy on raw, unlemmatized text."
    else:
        fallback_candidates = ["full_content", "body", "content", "text"]
        reason = "Word2Vec/GloVe perform best with lemmatized Czech tokens to avoid out-of-vocabulary inflections."
    for cand in fallback_candidates:
        if cand in var_names:
            msg = f"Notice: Preferred '{preferred}' not found. Falling back to '{cand}'. {reason}"
            return cand, False, msg
        if cand.lower() in var_lower:
            found_name = var_lower[cand.lower()]
            msg = f"Notice: Preferred '{preferred}' not found. Falling back to '{found_name}'. {reason}"
            return found_name, False, msg
    for v in all_vars:
        if getattr(v, "is_string", False):
            msg = f"Notice: Preferred '{preferred}' not found. Falling back to string attribute '{v.name}'. {reason}"
            return v.name, False, msg
    return None, False, "No usable text attribute found in corpus."

def tokenize_simple(text):
    if not text:
        return []
    return [w.lower() for w in re.findall(r"\b\w+\b", str(text))]

def find_local_tokenizer_source(model_dir, hf_name):
    local_dir = os.path.join(model_dir, "transformer")
    if os.path.isdir(local_dir):
        return local_dir, True
    user_home = os.path.expanduser("~")
    hub_name = "models--" + hf_name.replace("/", "--")
    hub_path = os.path.join(user_home, ".cache", "huggingface", "hub", hub_name, "snapshots")
    if os.path.isdir(hub_path):
        snaps = os.listdir(hub_path)
        if snaps:
            candidate = os.path.join(hub_path, snaps[0])
            if os.path.isfile(os.path.join(candidate, "tokenizer.json")) or os.path.isfile(os.path.join(candidate, "tokenizer_config.json")):
                return candidate, True
    return hf_name, False

def load_similarity_engine(model_meta, num_threads=4):
    mtype = model_meta["type"]
    mkey = model_meta["key"]
    if mtype == "tfidf":
        from sklearn.feature_extraction.text import TfidfVectorizer
        vectorizer = TfidfVectorizer(max_features=20000, sublinear_tf=True)
        return {
            "type": "tfidf",
            "model": vectorizer
        }
    if mtype == "vector":
        path = get_model_local_path(model_meta)
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(f"Model file missing: {path}")
        from gensim.models import KeyedVectors
        try:
            kv = KeyedVectors.load_word2vec_format(path, binary=True, mmap="r")
        except Exception:
            kv = KeyedVectors.load_word2vec_format(path, binary=True)
        return {
            "type": "vector",
            "model": kv,
            "dim": kv.vector_size
        }
    if mtype == "transformer":
        model_file = get_model_local_path(model_meta)
        model_dir = os.path.dirname(model_file)
        cfg_file = os.path.join(model_dir, "model_config.json")
        hf_fallback = (
            "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
            if "minilm" in mkey
            else "intfloat/multilingual-e5-base"
        )
        max_len = model_meta.get("max_len", 128)
        if os.path.exists(cfg_file):
            try:
                with open(cfg_file, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                    hf_fallback = cfg.get("hf_name", hf_fallback)
                    max_len = cfg.get("max_len", max_len)
            except Exception:
                pass
        model_source, is_local = find_local_tokenizer_source(model_dir, hf_fallback)
        from transformers import AutoTokenizer
        try:
            tokenizer = AutoTokenizer.from_pretrained(model_source, local_files_only=is_local)
        except Exception:
            tokenizer = AutoTokenizer.from_pretrained(hf_fallback)
        ort_session = None
        if os.path.isfile(model_file):
            try:
                import onnxruntime as ort
                sess_options = ort.SessionOptions()
                sess_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                ort_session = ort.InferenceSession(model_file, sess_options, providers=["CPUExecutionProvider"])
            except Exception:
                ort_session = None
        if ort_session is not None:
            return {
                "type": "transformer",
                "backend": "onnx",
                "key": mkey,
                "session": ort_session,
                "tokenizer": tokenizer,
                "max_len": max_len
            }
        import torch
        from transformers import AutoModel
        if num_threads:
            torch.set_num_threads(max(1, num_threads))
        model = AutoModel.from_pretrained(model_source)
        model.eval()
        return {
            "type": "transformer",
            "backend": "pytorch",
            "key": mkey,
            "model": model,
            "tokenizer": tokenizer,
            "max_len": max_len
        }
    raise ValueError(f"Unknown model type: {mtype}")

def compute_embeddings(engine, texts, progress_callback=None, batch_size=32):
    etype = engine["type"]
    n_docs = len(texts)
    if n_docs == 0:
        return np.zeros((0, 1), dtype=np.float32)
    if etype == "tfidf":
        matrix = engine["model"].fit_transform(texts)
        dense = matrix.toarray().astype(np.float32)
        norms = np.linalg.norm(dense, axis=1, keepdims=True)
        norms[norms == 0] = 1e-10
        return dense / norms
    if etype == "vector":
        kv = engine["model"]
        dim = engine["dim"]
        vectors = np.zeros((n_docs, dim), dtype=np.float32)
        for i, text in enumerate(texts):
            tokens = tokenize_simple(text)
            tok_vecs = [kv[t] for t in tokens if t in kv]
            if tok_vecs:
                vec = np.mean(tok_vecs, axis=0)
                norm = np.linalg.norm(vec)
                if norm > 0:
                    vectors[i] = vec / norm
            if progress_callback and (i % 50 == 0 or i == n_docs - 1):
                progress_callback((i + 1) / n_docs * 100.0)
        return vectors
    if etype == "transformer":
        backend = engine["backend"]
        tokenizer = engine["tokenizer"]
        max_len = engine["max_len"]
        mkey = engine.get("key", "")
        if mkey == "multilingual_e5":
            texts = [f"passage: {t}" if not t.startswith("passage:") else t for t in texts]
        all_embeddings = []
        if backend == "onnx":
            session = engine["session"]
            for b_idx in range(0, n_docs, batch_size):
                b_texts = texts[b_idx:b_idx + batch_size]
                clean_batch = [" ".join(str(t).split()[:max_len * 2]) for t in b_texts]
                clean_batch = [t if t.strip() else "prázdný článek" for t in clean_batch]
                encoded = tokenizer(
                    clean_batch,
                    padding=True,
                    truncation=True,
                    max_length=max_len,
                    return_tensors="np"
                )
                feed = {
                    "input_ids": encoded["input_ids"].astype(np.int64),
                    "attention_mask": encoded["attention_mask"].astype(np.int64)
                }
                outputs = session.run(None, feed)
                token_embeddings = outputs[0]
                attention_mask = encoded["attention_mask"]
                mask_expanded = np.expand_dims(attention_mask, -1).astype(np.float32)
                sum_embeddings = np.sum(token_embeddings * mask_expanded, axis=1)
                sum_mask = np.clip(np.sum(mask_expanded, axis=1), 1e-9, None)
                mean_pooled = sum_embeddings / sum_mask
                norms = np.linalg.norm(mean_pooled, axis=1, keepdims=True)
                norms[norms == 0] = 1e-10
                all_embeddings.append(mean_pooled / norms)
                if progress_callback:
                    progress_callback(min(100.0, (b_idx + len(b_texts)) / n_docs * 100.0))
        else:
            import torch
            model = engine["model"]
            device = next(model.parameters()).device
            with torch.no_grad():
                for b_idx in range(0, n_docs, batch_size):
                    b_texts = texts[b_idx:b_idx + batch_size]
                    encoded = tokenizer(
                        b_texts,
                        padding=True,
                        truncation=True,
                        max_length=max_len,
                        return_tensors="pt"
                    )
                    input_ids = encoded["input_ids"].to(device)
                    attention_mask = encoded["attention_mask"].to(device)
                    outputs = model(input_ids=input_ids, attention_mask=attention_mask)
                    token_embeddings = outputs[0]
                    mask_expanded = attention_mask.unsqueeze(-1).expand(token_embeddings.size()).float()
                    sum_embeddings = torch.sum(token_embeddings * mask_expanded, dim=1)
                    sum_mask = torch.clamp(mask_expanded.sum(dim=1), min=1e-9)
                    mean_pooled = sum_embeddings / sum_mask
                    normed = torch.nn.functional.normalize(mean_pooled, p=2, dim=1)
                    all_embeddings.append(normed.cpu().numpy())
                    if progress_callback:
                        progress_callback(min(100.0, (b_idx + len(b_texts)) / n_docs * 100.0))
        return np.vstack(all_embeddings).astype(np.float32)
    return np.zeros((n_docs, 1), dtype=np.float32)
