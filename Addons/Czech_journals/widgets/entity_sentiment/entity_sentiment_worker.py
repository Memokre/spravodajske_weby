import os
import sys
import json
import re
import numpy as np

if hasattr(sys.stdin, "reconfigure"):
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SENTENCE_SPLIT_REGEX = re.compile(r'(?<=[.!?])\s+(?=[A-ZÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ0-9])')
LABEL_MAP = {0: "negative", 1: "neutral", 2: "positive"}

def split_into_sentences(text):
    if not text:
        return []
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = [p.strip() for p in cleaned.split("\n") if p.strip()]
    sentences = []
    for p in paragraphs:
        for s in SENTENCE_SPLIT_REGEX.split(p):
            sc = s.strip()
            if sc:
                sentences.append(sc)
    return sentences

def main():
    if len(sys.argv) < 3:
        sys.stderr.write("Usage: entity_sentiment_worker.py <model_dir> <num_threads>\n")
        sys.exit(1)

    model_dir = sys.argv[1]
    num_threads = int(sys.argv[2])

    from transformers import AutoTokenizer
    import onnxruntime as ort

    tokenizer = AutoTokenizer.from_pretrained(model_dir)
    onnx_path = os.path.join(model_dir, "model_quantized.onnx")
    if not os.path.isfile(onnx_path):
        onnx_path = os.path.join(model_dir, "model.onnx")

    sess_options = ort.SessionOptions()
    sess_options.intra_op_num_threads = max(1, num_threads)
    session = ort.InferenceSession(onnx_path, sess_options, providers=["CPUExecutionProvider"])

    raw_input = sys.stdin.read()
    if not raw_input.strip():
        print(json.dumps({"type": "done", "mentions": []}), flush=True)
        return

    payload = json.loads(raw_input)
    entity_names = payload.get("entity_names", [])
    articles = payload.get("articles", [])

    if not entity_names or not articles:
        print(json.dumps({"type": "done", "mentions": []}), flush=True)
        return

    entity_patterns = {}
    for ename in entity_names:
        escaped = re.escape(ename)
        entity_patterns[ename] = re.compile(rf'(?<!\w){escaped}(?!\w)', re.IGNORECASE)

    all_mentions = []
    total_articles = len(articles)

    for doc_id, art in enumerate(articles):
        text = art.get("text", "")
        url = art.get("url", f"doc_{doc_id}")
        title = art.get("title", "")
        if not text:
            continue

        sentences = split_into_sentences(text)
        for s_idx, s_text in enumerate(sentences):
            for ename, pattern in entity_patterns.items():
                if pattern.search(s_text):
                    all_mentions.append({
                        "doc_id": doc_id,
                        "url": url,
                        "title": title,
                        "entity": ename,
                        "clause": s_text,
                        "sentence": s_text,
                        "sentence_idx": s_idx
                    })

        if doc_id % 15 == 0 or doc_id == total_articles - 1:
            pct = 15 + int(45.0 * (doc_id + 1) / total_articles)
            print(json.dumps({"type": "progress", "value": pct, "msg": f"Scanned {doc_id + 1}/{total_articles} articles ({len(all_mentions)} mentions found)..."}), flush=True)

    if not all_mentions:
        print(json.dumps({"type": "done", "mentions": []}), flush=True)
        return

    print(json.dumps({"type": "progress", "value": 65, "msg": f"Running sentiment inference for {len(all_mentions)} mentions..."}), flush=True)

    batch_size = 32
    max_len = 256
    total_clauses = len(all_mentions)
    clauses = [m["clause"] for m in all_mentions]

    for b_start in range(0, total_clauses, batch_size):
        b_end = min(b_start + batch_size, total_clauses)
        batch = clauses[b_start:b_end]

        inputs = tokenizer(
            batch,
            max_length=max_len,
            padding=True,
            truncation=True,
            return_tensors="np"
        )
        feed = {
            "input_ids": inputs["input_ids"].astype(np.int64),
            "attention_mask": inputs["attention_mask"].astype(np.int64)
        }
        logits = session.run(None, feed)[0]
        exp_logits = np.exp(logits - np.max(logits, axis=-1, keepdims=True))
        probs = exp_logits / np.sum(exp_logits, axis=-1, keepdims=True)

        for i, p in enumerate(probs):
            mid = b_start + i
            best_idx = int(np.argmax(p))
            polarity_score = float(p[2] - p[0])
            all_mentions[mid]["polarity_score"] = round(polarity_score, 4)
            all_mentions[mid]["polarity_label"] = LABEL_MAP[best_idx]
            all_mentions[mid]["p_neg"] = round(float(p[0]), 4)
            all_mentions[mid]["p_neu"] = round(float(p[1]), 4)
            all_mentions[mid]["p_pos"] = round(float(p[2]), 4)

        done_pct = 65 + int(25.0 * b_end / total_clauses)
        if b_start % (batch_size * 2) == 0 or b_end == total_clauses:
            print(json.dumps({"type": "progress", "value": done_pct, "msg": f"Classified {b_end}/{total_clauses} clauses..."}), flush=True)

    print(json.dumps({"type": "done", "mentions": all_mentions}), flush=True)

if __name__ == "__main__":
    main()
