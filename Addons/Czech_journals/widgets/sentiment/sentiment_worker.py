import os
import sys
import json
import gc
import traceback
import numpy as np

current_dir = os.path.dirname(os.path.abspath(__file__))
addon_root = os.path.abspath(os.path.join(current_dir, "..", "..", ".."))
if addon_root not in sys.path:
    sys.path.insert(0, addon_root)

if hasattr(sys.stdin, "reconfigure"):
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import torch
from transformers import AutoTokenizer, AutoConfig, AutoModelForSequenceClassification

try:
    import onnxruntime as ort
    HAVE_ONNX = True
except ImportError:
    HAVE_ONNX = False

def get_polarity_label_map(model_config):
    raw_map = getattr(model_config, "id2label", {})
    if not raw_map:
        return {0: "negative", 1: "neutral", 2: "positive"}
    first_val = str(list(raw_map.values())[0]).lower()
    if "label_" in first_val:
        return {0: "negative", 1: "neutral", 2: "positive"}
    mapped = {}
    for k, v in raw_map.items():
        idx = int(k)
        val_str = str(v).lower()
        if "pos" in val_str:
            mapped[idx] = "positive"
        elif "neg" in val_str:
            mapped[idx] = "negative"
        elif "neu" in val_str:
            mapped[idx] = "neutral"
        else:
            mapped[idx] = val_str
    return mapped

def get_emotion_label_map(model_config):
    raw_map = getattr(model_config, "id2label", {})
    default_map = {0: "anger", 1: "fear", 2: "disgust", 3: "sadness", 4: "joy", 5: "neutral"}
    if not raw_map:
        return default_map
    first_val = str(list(raw_map.values())[0]).lower()
    if "label_" in first_val:
        return default_map
    mapped = {}
    for k, v in raw_map.items():
        idx = int(k)
        val_str = str(v).lower()
        if "anger" in val_str or "hnev" in val_str:
            mapped[idx] = "anger"
        elif "fear" in val_str or "strach" in val_str:
            mapped[idx] = "fear"
        elif "disgust" in val_str or "znechut" in val_str:
            mapped[idx] = "disgust"
        elif "sad" in val_str or "smut" in val_str:
            mapped[idx] = "sadness"
        elif "joy" in val_str or "radost" in val_str:
            mapped[idx] = "joy"
        elif "none" in val_str or "neu" in val_str or "ziadn" in val_str:
            mapped[idx] = "neutral"
        else:
            mapped[idx] = val_str
    return mapped

def load_classification_model(model_path, device, num_threads=2):
    tokenizer = AutoTokenizer.from_pretrained(model_path)
    config = AutoConfig.from_pretrained(model_path)

    if device.type == "cuda":
        sys.stderr.write("STATUS:Engine: CUDA GPU (FP16/FP32 Native)...\n")
        sys.stderr.flush()
        model = AutoModelForSequenceClassification.from_pretrained(model_path)
        model.eval()
        model.to(device)
        return {
            "type": "torch",
            "model": model,
            "tokenizer": tokenizer,
            "config": config,
            "device": device
        }

    onnx_path = os.path.join(model_path, "model_quantized.onnx")
    if not os.path.isfile(onnx_path):
        onnx_path = os.path.join(model_path, "model.onnx")

    if HAVE_ONNX and os.path.isfile(onnx_path):
        sys.stderr.write(f"STATUS:Engine: ONNX Runtime INT8 (Vectorized CPU SIMD) | Active Threads: {num_threads}\n")
        sys.stderr.flush()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = num_threads
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        session = ort.InferenceSession(onnx_path, sess_options=opts, providers=["CPUExecutionProvider"])
        return {
            "type": "onnx",
            "session": session,
            "tokenizer": tokenizer,
            "config": config
        }

    quantized_weights = os.path.join(model_path, "pytorch_model_quantized.pt")
    if os.path.isfile(quantized_weights):
        sys.stderr.write(f"STATUS:Engine: PyTorch Dynamic INT8 (CPU Fallback) | Active Threads: {num_threads}\n")
        sys.stderr.flush()
        base_model = AutoModelForSequenceClassification.from_config(config)
        model = torch.ao.quantization.quantize_dynamic(base_model, {torch.nn.Linear}, dtype=torch.qint8)
        state_dict = torch.load(quantized_weights, map_location="cpu", weights_only=True)
        model.load_state_dict(state_dict)
    else:
        sys.stderr.write(f"STATUS:Engine: Standard FP32 (CPU) | Active Threads: {num_threads}\n")
        sys.stderr.flush()
        model = AutoModelForSequenceClassification.from_pretrained(model_path)

    model.eval()
    return {
        "type": "torch",
        "model": model,
        "tokenizer": tokenizer,
        "config": config,
        "device": torch.device("cpu")
    }

def split_text_into_chunks(text, tokenizer=None, max_tokens=240, max_chars=900):
    if text is None:
        return []
    if not isinstance(text, str):
        text = str(text)
    text = text.strip()
    if not text:
        return []

    import re
    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', text) if s.strip()]
    if not sentences:
        sentences = [text]

    def _fits(cand):
        if tokenizer is not None:
            try:
                return len(tokenizer.encode(cand, add_special_tokens=False)) <= max_tokens
            except Exception:
                pass
        return len(cand) <= max_chars

    chunks = []
    cur = []
    for sent in sentences:
        cand = " ".join(cur + [sent]) if cur else sent
        if _fits(cand):
            cur.append(sent)
        else:
            if cur:
                ctext = " ".join(cur)
                chunks.append((ctext, max(1, len(ctext))))
                cur = []
            if _fits(sent):
                cur = [sent]
            else:
                words = sent.split()
                wbuf = []
                for w in words:
                    wcand = " ".join(wbuf + [w]) if wbuf else w
                    if _fits(wcand):
                        wbuf.append(w)
                    else:
                        if wbuf:
                            wt = " ".join(wbuf)
                            chunks.append((wt, max(1, len(wt))))
                        wbuf = [w]
                if wbuf:
                    wt = " ".join(wbuf)
                    chunks.append((wt, max(1, len(wt))))
    if cur:
        ctext = " ".join(cur)
        chunks.append((ctext, max(1, len(ctext))))
    return chunks

_QUOTE_VERBS = {
    "řekl", "řekla", "uvedl", "uvedla", "prohlásil", "prohlásila",
    "tvrdí", "dodal", "dodala", "sdělil", "sdělila", "poznamenal", "poznamenala",
}


def _split_sentences_list(text):
    import re
    if text is None:
        return []
    s = str(text).strip()
    if not s:
        return []
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", s) if len(p.strip()) >= 15]
    if not parts:
        return [s]
    return parts


def _is_quoted_sentence(sentence):
    import re
    if "„" in sentence or "“" in sentence or '"' in sentence:
        return True
    words = set(re.findall(r"[a-záčďéěíňóřšťúůýž]+", sentence.lower()))
    return bool(words.intersection(_QUOTE_VERBS))


def _build_bert_sentence_evidence(sent_texts, sent_probs, label_map):
    inv = {v: k for k, v in label_map.items()}
    pos_idx = inv.get("positive", 2)
    neg_idx = inv.get("negative", 0)
    neu_idx = inv.get("neutral", 1)
    scores = []
    author_scores = []
    quoted_scores = []
    sentence_records = []
    for order_idx, (s_txt, prob) in enumerate(zip(sent_texts, sent_probs)):
        p_pos = float(prob[pos_idx])
        p_neu = float(prob[neu_idx])
        p_neg = float(prob[neg_idx])
        sc = p_pos - p_neg
        lbl = max((("positive", p_pos), ("neutral", p_neu), ("negative", p_neg)), key=lambda kv: kv[1])[0]
        quoted = _is_quoted_sentence(s_txt)
        scores.append(sc)
        if quoted:
            quoted_scores.append(sc)
        else:
            author_scores.append(sc)
        sentence_records.append({
            "order": order_idx,
            "sentence": s_txt,
            "quoted": bool(quoted),
            "label": lbl,
            "score": round(sc, 4),
            "p_pos": round(p_pos, 4),
            "p_neu": round(p_neu, 4),
            "p_neg": round(p_neg, 4),
        })
    arr = np.asarray(scores, dtype=float)
    trimmed = np.sort(arr)[1:-1] if len(arr) >= 5 else arr
    evidence = {
        "n_sents": int(len(scores)),
        "mean": round(float(np.mean(arr)), 4),
        "trimmed_mean": round(float(np.mean(trimmed)), 4),
        "max_abs": round(float(arr[np.argmax(np.abs(arr))]), 4),
        "std": round(float(np.std(arr)), 4),
        "author_mean": round(float(np.mean(author_scores)) if author_scores else 0.0, 4),
        "quoted_mean": round(float(np.mean(quoted_scores)) if quoted_scores else 0.0, 4),
        "quoted_ratio": round(float(len(quoted_scores) / len(scores)), 4),
    }
    return evidence, sentence_records


def run_batched_inference(items, engine_dict, label_map, stage_prefix, batch_size=16, max_len=256, granularity="article"):
    total_items = len(items)
    tokenizer = engine_dict["tokenizer"]
    engine_type = engine_dict["type"]

    item_chunk_count = {}
    item_urls = {}
    flat_chunks = []
    flat_weights = []
    chunk_to_item = []

    for item in items:
        iid = item["id"]
        item_urls[iid] = item.get("url", "")
        if granularity == "sentence":
            sents = _split_sentences_list(item.get("text", ""))
            chunks = [(s, max(1, len(s))) for s in sents]
        else:
            chunks = split_text_into_chunks(item.get("text", ""), tokenizer=tokenizer, max_tokens=max_len - 16)
        item_chunk_count[iid] = len(chunks)
        for c_text, c_weight in chunks:
            flat_chunks.append(c_text)
            flat_weights.append(c_weight)
            chunk_to_item.append(iid)

    finished_buffer = []
    completed_items = 0

    for iid, count in item_chunk_count.items():
        if count == 0:
            item_res = {
                "label": "",
                "score": float("nan"),
                "probs": {}
            }
            finished_buffer.append({"id": iid, "url": item_urls[iid], "data": item_res})
            completed_items += 1

    item_probs = {iid: [] for iid, count in item_chunk_count.items() if count > 0}
    item_weights = {iid: [] for iid, count in item_chunk_count.items() if count > 0}
    item_texts = {iid: [] for iid, count in item_chunk_count.items() if count > 0}
    item_chunks_done = {iid: 0 for iid, count in item_chunk_count.items() if count > 0}
    total_chunks = len(flat_chunks)

    if total_chunks > 0:
        for i in range(0, total_chunks, batch_size):
            batch_texts = flat_chunks[i:i + batch_size]
            batch_weights = flat_weights[i:i + batch_size]
            batch_item_ids = chunk_to_item[i:i + batch_size]

            if engine_type == "onnx":
                inputs = tokenizer(
                    batch_texts,
                    max_length=max_len,
                    padding=True,
                    truncation=True,
                    return_tensors="np"
                )
                feed = {
                    "input_ids": inputs["input_ids"].astype(np.int64),
                    "attention_mask": inputs["attention_mask"].astype(np.int64)
                }
                logits = engine_dict["session"].run(None, feed)[0]
                exp_logits = np.exp(logits - np.max(logits, axis=-1, keepdims=True))
                probs = exp_logits / np.sum(exp_logits, axis=-1, keepdims=True)
            else:
                inputs = tokenizer(
                    batch_texts,
                    max_length=max_len,
                    padding=True,
                    truncation=True,
                    return_tensors="pt"
                )
                tgt_dev = engine_dict["device"]
                input_ids = inputs["input_ids"].to(tgt_dev)
                attention_mask = inputs["attention_mask"].to(tgt_dev)
                with torch.no_grad():
                    out = engine_dict["model"](input_ids=input_ids, attention_mask=attention_mask)
                    probs = torch.softmax(out.logits, dim=-1).cpu().numpy()

            for p, w, txt, iid in zip(probs, batch_weights, batch_texts, batch_item_ids):
                item_probs[iid].append(p)
                item_weights[iid].append(w)
                if granularity == "sentence" and stage_prefix == "POL":
                    item_texts[iid].append(txt)
                item_chunks_done[iid] += 1
                if item_chunks_done[iid] == item_chunk_count[iid]:
                    w_arr = np.asarray(item_weights[iid], dtype=float)
                    mean_prob = np.average(item_probs[iid], axis=0, weights=w_arr)
                    res_probs = {}
                    for c_idx, val in enumerate(mean_prob):
                        lbl = label_map.get(c_idx, f"class_{c_idx}")
                        res_probs[lbl] = float(val)

                    best_label = max(res_probs, key=res_probs.get)
                    best_score = float(res_probs[best_label])

                    item_res = {
                        "label": best_label,
                        "score": round(best_score, 4),
                        "probs": {k: round(v, 4) for k, v in res_probs.items()}
                    }
                    if granularity == "sentence" and stage_prefix == "POL":
                        ev_dict, sent_recs = _build_bert_sentence_evidence(
                            item_texts[iid], item_probs[iid], label_map
                        )
                        item_res["evidence"] = ev_dict
                        item_res["sentences"] = sent_recs
                    finished_buffer.append({"id": iid, "url": item_urls[iid], "data": item_res})
                    del item_probs[iid]
                    item_texts.pop(iid, None)
                    completed_items += 1

            if len(finished_buffer) >= 20 or (i + batch_size) >= total_chunks:
                sys.stdout.write(json.dumps({"type": "batch", "stage": stage_prefix, "records": finished_buffer}, ensure_ascii=False) + "\n")
                sys.stdout.flush()
                finished_buffer = []

            chunks_done = min(i + batch_size, total_chunks)
            sys.stderr.write(f"PROGRESS:{stage_prefix}:{chunks_done}/{total_chunks}:{completed_items}/{total_items}\n")
            sys.stderr.flush()

    if finished_buffer:
        sys.stdout.write(json.dumps({"type": "batch", "stage": stage_prefix, "records": finished_buffer}, ensure_ascii=False) + "\n")
        sys.stdout.flush()
        finished_buffer = []

    sys.stderr.write(f"PROGRESS:{stage_prefix}:{total_chunks}/{total_chunks}:{total_items}/{total_items}\n")
    sys.stderr.flush()

def main():
    if len(sys.argv) < 6:
        sys.stderr.write("Usage: python sentiment_worker.py <do_polarity> <pol_path> <do_emotion> <emo_path> <num_threads>\n")
        sys.exit(1)

    do_polarity = sys.argv[1].lower() in ("true", "1")
    pol_model_path = sys.argv[2]
    do_emotion = sys.argv[3].lower() in ("true", "1")
    emo_model_path = sys.argv[4]
    num_threads = int(sys.argv[5])
    granularity = sys.argv[6].strip().lower() if len(sys.argv) >= 7 else "article"
    if granularity not in ("article", "sentence"):
        granularity = "article"

    if torch.cuda.is_available():
        device = torch.device("cuda")
    else:
        device = torch.device("cpu")
        if num_threads > 0:
            torch.set_num_threads(num_threads)

    raw_input = sys.stdin.read()
    if not raw_input:
        sys.stdout.write(json.dumps({"type": "done"}, ensure_ascii=False) + "\n")
        sys.stdout.flush()
        sys.exit(0)

    items = json.loads(raw_input)
    batch_size = 16 if num_threads <= 4 else 32

    if do_polarity:
        sys.stderr.write("STATUS:Loading Polarity weights...\n")
        sys.stderr.flush()
        pol_engine = load_classification_model(pol_model_path, device, num_threads=num_threads)
        pol_label_map = get_polarity_label_map(pol_engine["config"])
        sys.stderr.write(f"STATUS:Polarity ready. Starting batched inference (batch_size={batch_size}, threads={num_threads})...\n")
        sys.stderr.flush()

        run_batched_inference(
            items, pol_engine, pol_label_map,
            stage_prefix="POL", batch_size=batch_size, granularity=granularity
        )

        del pol_engine
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        sys.stderr.write("STATUS:Polarity stage complete. Memory freed.\n")
        sys.stderr.flush()

    if do_emotion:
        sys.stderr.write("STATUS:Loading Emotion weights...\n")
        sys.stderr.flush()
        emo_engine = load_classification_model(emo_model_path, device, num_threads=num_threads)
        emo_label_map = get_emotion_label_map(emo_engine["config"])
        sys.stderr.write(f"STATUS:Emotion ready. Starting batched inference (batch_size={batch_size}, threads={num_threads})...\n")
        sys.stderr.flush()

        run_batched_inference(
            items, emo_engine, emo_label_map,
            stage_prefix="EMO", batch_size=batch_size, granularity=granularity
        )

        del emo_engine
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        sys.stderr.write("STATUS:Emotion stage complete. Memory freed.\n")
        sys.stderr.flush()

    sys.stdout.write(json.dumps({"type": "done"}, ensure_ascii=False) + "\n")
    sys.stdout.flush()
    sys.exit(0)

if __name__ == "__main__":
    main()
