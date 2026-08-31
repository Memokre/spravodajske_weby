import os
import sys
import json
import time
import traceback
from collections import OrderedDict

def map_cnec_type(raw_type):
    if not raw_type:
        return "MISC"
    first = raw_type[0].upper()
    if first == 'P':
        return "PERSON"
    elif first == 'I':
        return "ORGANIZATION"
    elif first in ('G', 'L'):
        return "LOCATION"
    return "MISC"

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

def _clear_stanza_locks(res_dir):
    if not os.path.exists(res_dir):
        return
    for root, dirs, files in os.walk(res_dir):
        for f in files:
            if f.endswith('.lock'):
                try:
                    os.remove(os.path.join(root, f))
                except Exception:
                    pass

def get_stanza_pipeline():
    import stanza
    res_dir = os.path.expanduser('~/stanza_resources')
    _clear_stanza_locks(res_dir)
    try:
        return stanza.Pipeline('cs', dir=res_dir, processors='tokenize,pos,lemma', tokenize_no_ssplit=True, verbose=False, use_gpu=False, download_method=None)
    except TypeError:
        return stanza.Pipeline('cs', dir=res_dir, processors='tokenize,pos,lemma', tokenize_no_ssplit=True, verbose=False, use_gpu=False)

def lemmatize_single_phrase(mention, nlp):
    if not mention or not mention.strip():
        return mention
    mention = mention.strip()
    doc = nlp(mention)
    lemmas = []
    for sent in doc.sentences:
        for w in sent.words:
            lem = w.lemma if w.lemma else w.text
            if w.text and w.text[0].isupper() and lem:
                lem = lem[0].upper() + lem[1:]
            lemmas.append(lem)
    return " ".join(lemmas) if lemmas else mention

_STANZA_WORKER_NLP = None

def _init_stanza_worker():
    global _STANZA_WORKER_NLP
    _STANZA_WORKER_NLP = get_stanza_pipeline()

def _stanza_worker_task(mention):
    global _STANZA_WORKER_NLP
    return mention, lemmatize_single_phrase(mention, _STANZA_WORKER_NLP)

def normalize_mentions_batch(unique_mentions, num_threads):
    if not unique_mentions:
        return {}
    
    norm_map = {}
    total = len(unique_mentions)
    last_log_time = time.time()
    print(f"LOG:Normalising {total} unique entities (Multithread: {num_threads > 1}, Workers: {num_threads})...", flush=True)

    if num_threads > 1 and total > 1:
        import multiprocessing as mp
        with mp.Pool(processes=num_threads, initializer=_init_stanza_worker) as pool:
            for idx, (mention, norm_res) in enumerate(pool.imap(_stanza_worker_task, unique_mentions, chunksize=5)):
                norm_map[mention] = norm_res
                curr_time = time.time()
                if curr_time - last_log_time >= 1.0 or idx == total - 1:
                    print(f"PROGRESS_NORM:{idx + 1}/{total}", flush=True)
                if curr_time - last_log_time >= 5.0 or idx == total - 1:
                    pct = int(((idx + 1) / total) * 100)
                    print(f"LOG:Normalised {idx + 1} / {total} entities ({pct}%)...", flush=True)
                    last_log_time = curr_time
    else:
        nlp = get_stanza_pipeline()
        for idx, mention in enumerate(unique_mentions):
            norm_map[mention] = lemmatize_single_phrase(mention, nlp)
            curr_time = time.time()
            if curr_time - last_log_time >= 1.0 or idx == total - 1:
                print(f"PROGRESS_NORM:{idx + 1}/{total}", flush=True)
            if curr_time - last_log_time >= 5.0 or idx == total - 1:
                pct = int(((idx + 1) / total) * 100)
                print(f"LOG:Normalised {idx + 1} / {total} entities ({pct}%)...", flush=True)
                last_log_time = curr_time

    return norm_map

def extract_nametag(model_path, items, enabled_cats):
    import ufal.nametag as ufal_nt

    if not os.path.exists(model_path):
        raise FileNotFoundError(f"NameTag model file not found: {model_path}")

    ner = ufal_nt.Ner.load(model_path)
    if not ner:
        raise RuntimeError(f"Failed to load NameTag model from {model_path}")

    tokenizer = ner.newTokenizer()
    forms = ufal_nt.Forms()
    entities = ufal_nt.NamedEntities()

    raw_results = []
    total = len(items)
    last_log_time = time.time()

    for idx, item in enumerate(items):
        item_id = item.get("id", idx)
        text = item.get("text", "")
        
        extracted = OrderedDict()
        for cat in ["PERSON", "ORGANIZATION", "LOCATION", "MISC"]:
            extracted[cat] = []

        if text and len(text.strip()) > 0:
            tokenizer.setText(text)
            while tokenizer.nextSentence(forms, None):
                ner.recognize(forms, entities)
                sentence_spans = []
                for ent in entities:
                    cat = map_cnec_type(ent.type)
                    if cat in enabled_cats:
                        tokens = [forms[i] for i in range(ent.start, ent.start + ent.length)]
                        mention = " ".join(tokens).strip()
                        if mention:
                            sentence_spans.append((ent.start, ent.length, cat, mention))

                sentence_spans.sort(key=lambda s: s[1], reverse=True)
                final_spans = []
                for start, length, cat, mention in sentence_spans:
                    end = start + length
                    is_sub = False
                    for f_start, f_length, f_cat, _ in final_spans:
                        f_end = f_start + f_length
                        if f_cat == cat and f_start <= start and f_end >= end and f_length > length:
                            is_sub = True
                            break
                    if not is_sub:
                        final_spans.append((start, length, cat, mention))

                for start, length, cat, mention in sorted(final_spans, key=lambda s: s[0]):
                    if mention not in extracted[cat]:
                        extracted[cat].append(mention)

        raw_results.append({
            "id": item_id,
            "extracted": extracted
        })

        current_time = time.time()
        if current_time - last_log_time >= 1.0 or idx == total - 1:
            print(f"PROGRESS_NER:{idx + 1}/{total}", flush=True)
        if current_time - last_log_time >= 5.0 or idx == total - 1:
            print(f"LOG:Extracted entities for {idx + 1} / {total} articles", flush=True)
            last_log_time = current_time

    return raw_results

def extract_robeczech(model_path, items, enabled_cats):
    from transformers import pipeline, AutoTokenizer, AutoModelForTokenClassification

    tokenizer = AutoTokenizer.from_pretrained(model_path)
    model = AutoModelForTokenClassification.from_pretrained(model_path)
    ner_pipe = pipeline("ner", model=model, tokenizer=tokenizer, aggregation_strategy="simple")

    raw_results = []
    total = len(items)
    last_log_time = time.time()

    for idx, item in enumerate(items):
        item_id = item.get("id", idx)
        text = item.get("text", "")

        extracted = OrderedDict()
        for cat in ["PERSON", "ORGANIZATION", "LOCATION", "MISC"]:
            extracted[cat] = []

        if text and len(text.strip()) > 0:
            truncated = text[:4000]
            try:
                preds = ner_pipe(truncated)
                for ent in preds:
                    group = ent.get("entity_group", "")
                    cat = map_hf_group(group)
                    if cat in enabled_cats:
                        mention = ent.get("word", "").strip()
                        if mention and mention not in extracted[cat]:
                            extracted[cat].append(mention)
            except Exception:
                pass

        raw_results.append({
            "id": item_id,
            "extracted": extracted
        })

        current_time = time.time()
        if current_time - last_log_time >= 1.0 or idx == total - 1:
            print(f"PROGRESS_NER:{idx + 1}/{total}", flush=True)
        if current_time - last_log_time >= 5.0 or idx == total - 1:
            print(f"LOG:Extracted entities for {idx + 1} / {total} articles", flush=True)
            last_log_time = current_time

    return raw_results

def main():
    if len(sys.argv) < 6:
        print("Usage: python ner_worker.py <engine> <model_path> <temp_in> <temp_out> <categories> [normalize] [num_threads]")
        sys.exit(1)

    engine = sys.argv[1].lower()
    model_path = sys.argv[2]
    temp_in = sys.argv[3]
    temp_out = sys.argv[4]
    categories_str = sys.argv[5]
    normalize_arg = sys.argv[6].lower() == "true" if len(sys.argv) > 6 else True
    num_threads = int(sys.argv[7]) if len(sys.argv) > 7 else 1
    num_threads = max(1, min(num_threads, 16))

    enabled_cats = set(c.strip().upper() for c in categories_str.split(",") if c.strip())

    try:
        with open(temp_in, 'r', encoding='utf-8') as f:
            items = json.load(f)

        if engine == "nametag":
            raw_results = extract_nametag(model_path, items, enabled_cats)
        elif engine == "robeczech":
            raw_results = extract_robeczech(model_path, items, enabled_cats)
        else:
            raise ValueError(f"Unknown NER engine: {engine}")

        if normalize_arg:
            unique_mentions = set()
            for rec in raw_results:
                for cat_items in rec["extracted"].values():
                    for m in cat_items:
                        if m:
                            unique_mentions.add(m)

            norm_map = normalize_mentions_batch(list(unique_mentions), num_threads)
        else:
            norm_map = {}

        results = []
        for rec in raw_results:
            ext = rec["extracted"]
            record = {"id": rec["id"]}
            for cat, key in [("PERSON", "NER_PER"), ("ORGANIZATION", "NER_ORG"), ("LOCATION", "NER_LOC"), ("MISC", "NER_MISC")]:
                cat_items = ext.get(cat, [])
                if normalize_arg:
                    norm_items = []
                    for m in cat_items:
                        n = norm_map.get(m, m)
                        if n and n not in norm_items:
                            norm_items.append(n)
                    record[key] = ", ".join(norm_items)
                else:
                    record[key] = ", ".join(cat_items)
            results.append(record)

        with open(temp_out, 'w', encoding='utf-8') as f:
            json.dump(results, f, ensure_ascii=False)

        print("DONE", flush=True)
    except Exception as e:
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
