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

from aggregation import resolve_polarity_label_map

SENTENCE_SPLIT_REGEX = re.compile(
    r'(?<!Ing)(?<!Mgr)(?<!Bc)(?<!PhDr)(?<!MUDr)(?<!JUDr)(?<!prof)(?<!doc)(?<!např)(?<!tj)(?<!tzv)(?<!atd)(?<!apod)(?<!č)(?<!str)(?<!tis)(?<!mil)(?<!mld)(?<=[.!?])\s+(?=[A-ZÁČĎÉĚÍŇÓŘŠŤÚŮÝŽÄĽĹÔŔ0-9"„])'
)


def _center_clause_around_entity(clause: str, entity: str, max_chars: int = 800) -> str:
    if not clause or len(clause) <= max_chars or not entity:
        return clause
    idx = clause.lower().find(entity.lower())
    if idx < 0:
        return clause[:max_chars]
    half = max_chars // 2
    start = max(0, idx - half)
    end = min(len(clause), start + max_chars)
    if end == len(clause):
        start = max(0, end - max_chars)
    return clause[start:end]

def split_into_paragraphs_and_sentences(text):
    if not text:
        return []
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = [p.strip() for p in cleaned.split("\n") if p.strip()]
    structured = []
    for p in paragraphs:
        s_list = [s.strip() for s in SENTENCE_SPLIT_REGEX.split(p) if s.strip()]
        if s_list:
            structured.append(s_list)
    return structured

def main():
    if len(sys.argv) < 3:
        sys.stderr.write("Usage: entity_sentiment_worker.py <model_dir> <num_threads>\n")
        sys.exit(1)

    model_dir = sys.argv[1]
    num_threads = int(sys.argv[2])

    from transformers import AutoTokenizer, AutoConfig
    import onnxruntime as ort

    tokenizer = AutoTokenizer.from_pretrained(model_dir)
    try:
        model_config = AutoConfig.from_pretrained(model_dir)
    except Exception:
        model_config = None
    label_map = resolve_polarity_label_map(model_dir=model_dir, model_config=model_config)
    inv_map = {lbl: idx for idx, lbl in label_map.items()}
    neg_idx = inv_map.get("negative", 0)
    neu_idx = inv_map.get("neutral", 1)
    pos_idx = inv_map.get("positive", 2)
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
    track_roles = bool(payload.get("track_roles", True))
    track_anaphora = bool(payload.get("track_anaphora", True))

    if not entity_names or not articles:
        print(json.dumps({"type": "done", "mentions": []}), flush=True)
        return

    nlp = None
    analyze_sentence_discourse = None
    if track_roles:
        import stanza
        from discourse_tracker import analyze_sentence_discourse as _asd
        addon_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
        if addon_root not in sys.path:
            sys.path.insert(0, addon_root)
        from Addons.Czech_journals.utils.models.stanza_utils import ensure_stanza_models
        analyze_sentence_discourse = _asd
        print(json.dumps({"type": "progress", "value": 5, "msg": "Initializing Stanza syntactic parser..."}), flush=True)
        res_dir = ensure_stanza_models("cs")
        nlp = stanza.Pipeline(lang="cs", dir=res_dir, processors="tokenize,mwt,pos,lemma,depparse", download_method=None)

    entity_patterns = {}
    for ename in entity_names:
        escaped = re.escape(ename)
        entity_patterns[ename] = re.compile(rf'(?<!\w){escaped}(?!\w)', re.IGNORECASE)

    all_mentions = []
    total_articles = len(articles)

    for idx, art in enumerate(articles):
        doc_id = art.get("id", idx)
        text = art.get("text", "")
        url = art.get("url", "")
        title = art.get("title", "")
        if not text:
            continue

        paragraphs = split_into_paragraphs_and_sentences(text)
        global_s_idx = 0

        for p_sentences in paragraphs:
            active_source = None
            for s_text in p_sentences:
                global_s_idx += 1

                if track_roles and nlp is not None and analyze_sentence_discourse is not None:
                    has_explicit_entity = any(p.search(s_text) for p in entity_patterns.values())
                    is_candidate = has_explicit_entity or (track_anaphora and active_source is not None)

                    if is_candidate:
                        try:
                            doc = nlp(s_text)
                            if doc and doc.sentences:
                                sent_obj = doc.sentences[0]
                                resolved, active_source = analyze_sentence_discourse(
                                    sent_obj, entity_names, active_source, track_anaphora=track_anaphora
                                )
                                for r in resolved:
                                    all_mentions.append({
                                        "doc_id": doc_id,
                                        "url": url,
                                        "title": title,
                                        "entity": r["entity"],
                                        "role": r["role"],
                                        "mention_type": r["mention_type"],
                                        "gov_lemma": r["gov_lemma"],
                                        "clause": r["clause"],
                                        "sentence": s_text,
                                        "sentence_idx": global_s_idx
                                    })
                        except Exception:
                            for ename, pattern in entity_patterns.items():
                                if pattern.search(s_text):
                                    all_mentions.append({
                                        "doc_id": doc_id,
                                        "url": url,
                                        "title": title,
                                        "entity": ename,
                                        "role": "MENTION",
                                        "mention_type": "NAME",
                                        "gov_lemma": "",
                                        "clause": s_text,
                                        "sentence": s_text,
                                        "sentence_idx": global_s_idx
                                    })
                    else:
                        active_source = None
                else:
                    matched_spans = []
                    for ename in sorted(entity_patterns.keys(), key=len, reverse=True):
                        pattern = entity_patterns[ename]
                        for m in pattern.finditer(s_text):
                            s_pos, e_pos = m.span()
                            if any(not (e_pos <= ms or s_pos >= me) for ms, me in matched_spans):
                                continue
                            matched_spans.append((s_pos, e_pos))
                            all_mentions.append({
                                "doc_id": doc_id,
                                "url": url,
                                "title": title,
                                "entity": ename,
                                "role": "MENTION",
                                "mention_type": "NAME",
                                "gov_lemma": "",
                                "clause": s_text,
                                "sentence": s_text,
                                "sentence_idx": global_s_idx
                            })

        if idx % 10 == 0 or idx == total_articles - 1:
            pct = 10 + int(50.0 * (idx + 1) / total_articles)
            print(json.dumps({"type": "progress", "value": pct, "msg": f"Scanned {idx + 1}/{total_articles} articles ({len(all_mentions)} mentions found)..."}), flush=True)

    if not all_mentions:
        print(json.dumps({"type": "done", "mentions": []}), flush=True)
        return

    print(json.dumps({"type": "progress", "value": 65, "msg": f"Running sentiment inference for {len(all_mentions)} mentions..."}), flush=True)

    batch_size = 32
    max_len = 256
    dedup_map = {}
    unique_clauses = []
    mention_map = []
    for m in all_mentions:
        c_text = _center_clause_around_entity(m["clause"], m["entity"])
        key = (c_text, m["entity"])
        if key not in dedup_map:
            dedup_map[key] = len(unique_clauses)
            unique_clauses.append(c_text)
        mention_map.append(dedup_map[key])

    total_clauses = len(unique_clauses)
    unique_results = [None] * total_clauses

    for b_start in range(0, total_clauses, batch_size):
        b_end = min(b_start + batch_size, total_clauses)
        batch = unique_clauses[b_start:b_end]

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
            uid = b_start + i
            best_idx = int(np.argmax(p))
            p_neg = float(p[neg_idx]) if neg_idx < len(p) else 0.0
            p_neu = float(p[neu_idx]) if neu_idx < len(p) else 0.0
            p_pos = float(p[pos_idx]) if pos_idx < len(p) else 0.0
            polarity_score = p_pos - p_neg
            unique_results[uid] = {
                "polarity_score": round(polarity_score, 4),
                "polarity_label": label_map.get(best_idx, f"class_{best_idx}"),
                "p_neg": round(p_neg, 4),
                "p_neu": round(p_neu, 4),
                "p_pos": round(p_pos, 4),
            }

        done_pct = 65 + int(25.0 * b_end / total_clauses)
        if b_start % (batch_size * 2) == 0 or b_end == total_clauses:
            print(json.dumps({"type": "progress", "value": done_pct, "msg": f"Classified {b_end}/{total_clauses} unique clauses..."}), flush=True)

    for idx_m, m in enumerate(all_mentions):
        res = unique_results[mention_map[idx_m]]
        m["polarity_score"] = res["polarity_score"]
        m["polarity_label"] = res["polarity_label"]
        m["p_neg"] = res["p_neg"]
        m["p_neu"] = res["p_neu"]
        m["p_pos"] = res["p_pos"]

    print(json.dumps({"type": "done", "mentions": all_mentions}), flush=True)

if __name__ == "__main__":
    main()
