import os
import time
from collections import OrderedDict

def map_hf_group(group_name):
    if not group_name:
        return "MISC"
    g = group_name.upper()
    if "PER" in g or g.startswith("P"):
        return "PERSON"
    elif "ORG" in g or g.startswith("I") or "INST" in g:
        return "ORGANIZATION"
    elif "LOC" in g or "GEO" in g or g.startswith("G") or g.startswith("L"):
        return "LOCATION"
    return "MISC"

def extract_robeczech(model_path, items, enabled_cats):
    from transformers import pipeline, AutoTokenizer, AutoModelForTokenClassification, AutoConfig
    import torch

    print("LOG:Loading RobeCzech model and tokenizer...", flush=True)
    tokenizer = AutoTokenizer.from_pretrained(model_path)
    config = AutoConfig.from_pretrained(model_path)

    pt_quant_path = os.path.join(model_path, "pytorch_model_quantized.pt")
    if os.path.exists(pt_quant_path):
        print("LOG:Loading INT8 dynamically quantized RobeCzech NER...", flush=True)
        base_model = AutoModelForTokenClassification.from_config(config)
        base_model.eval()
        quantized_model = torch.ao.quantization.quantize_dynamic(
            base_model,
            {torch.nn.Linear},
            dtype=torch.qint8
        )
        state_dict = torch.load(pt_quant_path, map_location="cpu", weights_only=True)
        quantized_model.load_state_dict(state_dict)
        model = quantized_model
    else:
        model = AutoModelForTokenClassification.from_pretrained(model_path)

    ner_pipe = pipeline("ner", model=model, tokenizer=tokenizer, aggregation_strategy="simple")

    raw_results = []
    total = len(items)

    MAX_TOKENS = 480
    MIN_SCORE = 0.50

    all_chunks = []
    chunk_to_item = []

    import re
    print("LOG:Chunking texts for RobeCzech inference...", flush=True)
    for item in items:
        text = item.get("text", "")
        item_id = item.get("id")

        if not text or len(text.strip()) == 0:
            continue

        sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', text.strip()) if s.strip()]
        if not sentences:
            sentences = [text.strip()]
        cur = []
        for sent in sentences:
            cand = " ".join(cur + [sent]) if cur else sent
            if len(tokenizer.encode(cand, add_special_tokens=False)) <= MAX_TOKENS:
                cur.append(sent)
            else:
                if cur:
                    all_chunks.append(" ".join(cur))
                    chunk_to_item.append(item_id)
                    cur = []
                if len(tokenizer.encode(sent, add_special_tokens=False)) <= MAX_TOKENS:
                    cur = [sent]
                else:
                    wbuf = []
                    for w in sent.split():
                        wcand = " ".join(wbuf + [w]) if wbuf else w
                        if len(tokenizer.encode(wcand, add_special_tokens=False)) <= MAX_TOKENS:
                            wbuf.append(w)
                        else:
                            if wbuf:
                                all_chunks.append(" ".join(wbuf))
                                chunk_to_item.append(item_id)
                            wbuf = [w]
                    if wbuf:
                        all_chunks.append(" ".join(wbuf))
                        chunk_to_item.append(item_id)
        if cur:
            all_chunks.append(" ".join(cur))
            chunk_to_item.append(item_id)

    results_map = {item.get("id"): OrderedDict([(cat, []) for cat in ["PERSON", "ORGANIZATION", "LOCATION", "MISC"]]) for item in items}

    if not all_chunks:
        return [{"id": item.get("id"), "extracted": results_map[item.get("id")]} for item in items]

    def data_generator():
        for chunk in all_chunks:
            yield chunk

    total_chunks = len(all_chunks)
    BATCH_SIZE = 16
    last_log_time = time.time()

    print(f"LOG:Running RobeCzech inference on {total_chunks} chunks...", flush=True)

    for chunk_idx, preds in enumerate(ner_pipe(data_generator(), batch_size=BATCH_SIZE)):
        item_id = chunk_to_item[chunk_idx]
        extracted = results_map[item_id]

        if isinstance(preds, list):
            for ent in preds:
                score = float(ent.get("score", 1.0))
                if score < MIN_SCORE:
                    continue
                group = ent.get("entity_group", "")
                cat = map_hf_group(group)
                if cat in extracted:
                    mention = ent.get("word", "").strip()
                    if mention and mention not in extracted[cat]:
                        extracted[cat].append(mention)

        current_time = time.time()
        if current_time - last_log_time >= 1.0 or chunk_idx == total_chunks - 1:
            items_done = int((chunk_idx + 1) / total_chunks * total)
            print(f"PROGRESS_NER:{items_done}/{total}", flush=True)
        if current_time - last_log_time >= 5.0 or chunk_idx == total_chunks - 1:
            pct = int(((chunk_idx + 1) / total_chunks) * 100)
            print(f"LOG:RobeCzech processed {chunk_idx + 1} / {total_chunks} chunks ({pct}%)...", flush=True)
            last_log_time = current_time

    for item in items:
        raw_results.append({
            "id": item.get("id"),
            "extracted": results_map[item.get("id")]
        })

    return raw_results
