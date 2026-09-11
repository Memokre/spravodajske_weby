import os
import sys
import json
import time
import traceback
from collections import OrderedDict

# Ensure the Addons package is in the path for imports
current_dir = os.path.dirname(os.path.abspath(__file__))
addon_root = os.path.abspath(os.path.join(current_dir, "..", "..", ".."))
if addon_root not in sys.path:
    sys.path.insert(0, addon_root)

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
        return {"lemma": mention, "pos": "X"}
    mention = mention.strip()
    doc = nlp(mention)
    lemmas = []
    pos_tags = []
    for sent in doc.sentences:
        for w in sent.words:
            lem = w.lemma if w.lemma else w.text
            if w.text and w.text[0].isupper() and lem:
                lem = lem[0].upper() + lem[1:]
            lemmas.append(lem)
            pos_tags.append(w.upos if w.upos else "X")
    
    return {
        "lemma": " ".join(lemmas) if lemmas else mention,
        "pos": " ".join(pos_tags) if pos_tags else "X"
    }

_STANZA_WORKER_NLP = None

def _init_stanza_worker():
    global _STANZA_WORKER_NLP
    _STANZA_WORKER_NLP = get_stanza_pipeline()

def _stanza_worker_task(mentions):
    global _STANZA_WORKER_NLP
    if _STANZA_WORKER_NLP is None:
        _STANZA_WORKER_NLP = get_stanza_pipeline()
    results = {}
    for m in mentions:
        results[m] = lemmatize_single_phrase(m, _STANZA_WORKER_NLP)
    return results

def normalize_mentions_batch(unique_mentions, num_threads):
    if not unique_mentions:
        return {}
        
    import Addons.Czech_journals.utils.database as database
    
    # 1. Fetch from SQLite Cache
    print(f"LOG:Querying SQLite cache for {len(unique_mentions)} entities...", flush=True)
    cached_lemmas = database.get_lemmas_batch(unique_mentions)
    
    # 2. Identify blank spots
    blank_spots = [m for m in unique_mentions if m not in cached_lemmas]
    
    if not blank_spots:
        print("LOG:All entities found in cache! Skipping Stanza.", flush=True)
        # We only need the lemma string for the NER widget output
        return {k: v['lemma'] for k, v in cached_lemmas.items()}
        
    print(f"LOG:Found {len(cached_lemmas)} in cache. Normalising {len(blank_spots)} new entities (Multithread: {num_threads > 1}, Workers: {num_threads})...", flush=True)

    new_results = {}
    total = len(blank_spots)
    last_log_time = time.time()
    
    # Chunk mentions into arrays of 50 to minimize IPC overhead
    chunk_size = 50
    chunks = [blank_spots[i:i + chunk_size] for i in range(0, total, chunk_size)]
    total_chunks = len(chunks)

    multiprocessing_done = False
    if num_threads > 1 and total_chunks > 1:
        try:
            import multiprocessing as mp
            with mp.Pool(processes=num_threads, initializer=_init_stanza_worker) as pool:
                for idx, res_chunk in enumerate(pool.imap_unordered(_stanza_worker_task, chunks)):
                    new_results.update(res_chunk)
                    curr_time = time.time()
                    if curr_time - last_log_time >= 1.0 or idx == total_chunks - 1:
                        items_done = min(total, (idx + 1) * chunk_size)
                        print(f"PROGRESS_NORM:{items_done}/{total}", flush=True)
                    if curr_time - last_log_time >= 5.0 or idx == total_chunks - 1:
                        items_done = min(total, (idx + 1) * chunk_size)
                        pct = int((items_done / total) * 100)
                        print(f"LOG:Normalised {items_done} / {total} new entities ({pct}%)...", flush=True)
                        last_log_time = curr_time
            multiprocessing_done = True
        except Exception as e:
            print(f"LOG:Multiprocessing normalization failed: {e}. Falling back to single-thread mode.", flush=True)

    if not multiprocessing_done:
        global _STANZA_WORKER_NLP
        if _STANZA_WORKER_NLP is None:
            _STANZA_WORKER_NLP = get_stanza_pipeline()
        remaining_blank_spots = [m for m in blank_spots if m not in new_results]
        remaining_chunks = [remaining_blank_spots[i:i + chunk_size] for i in range(0, len(remaining_blank_spots), chunk_size)]
        for idx, chunk in enumerate(remaining_chunks):
            new_results.update(_stanza_worker_task(chunk))
            curr_time = time.time()
            if curr_time - last_log_time >= 1.0 or idx == len(remaining_chunks) - 1:
                items_done = len(new_results)
                print(f"PROGRESS_NORM:{items_done}/{total}", flush=True)
            if curr_time - last_log_time >= 5.0 or idx == len(remaining_chunks) - 1:
                items_done = len(new_results)
                pct = int((items_done / total) * 100)
                print(f"LOG:Normalised {items_done} / {total} new entities ({pct}%)...", flush=True)
                last_log_time = curr_time

    # 3. Save new discoveries to cache
    print(f"LOG:Saving {len(new_results)} new entities to SQLite cache...", flush=True)
    database.save_lemmas_batch(new_results)
    
    # 4. Merge cache and new results for output
    final_map = {}
    for m, data in cached_lemmas.items():
        final_map[m] = data['lemma']
    for m, data in new_results.items():
        final_map[m] = data['lemma']

    return final_map

_NAMETAG_WORKER_MODEL = None
_NAMETAG_WORKER_ENABLED_CATS = None

def _init_nametag_worker(model_path, enabled_cats):
    global _NAMETAG_WORKER_MODEL, _NAMETAG_WORKER_ENABLED_CATS
    import ufal.nametag as ufal_nt
    if not os.path.exists(model_path):
        raise FileNotFoundError(f"NameTag model file not found: {model_path}")
    _NAMETAG_WORKER_MODEL = ufal_nt.Ner.load(model_path)
    _NAMETAG_WORKER_ENABLED_CATS = enabled_cats
    if not _NAMETAG_WORKER_MODEL:
        raise RuntimeError(f"Failed to load NameTag model from {model_path}")

def _nametag_worker_task(item):
    global _NAMETAG_WORKER_MODEL, _NAMETAG_WORKER_ENABLED_CATS
    import ufal.nametag as ufal_nt
    
    ner = _NAMETAG_WORKER_MODEL
    enabled_cats = _NAMETAG_WORKER_ENABLED_CATS
    
    tokenizer = ner.newTokenizer()
    forms = ufal_nt.Forms()
    entities = ufal_nt.NamedEntities()
    
    item_id = item.get("id")
    text = item.get("text", "")
    
    extracted = OrderedDict()
    for cat in ["PERSON", "ORGANIZATION", "LOCATION", "MISC"]:
        extracted[cat] = []
        
    if text:
        text = str(text).encode('utf-8', 'ignore').decode('utf-8').replace("\x00", "")
    if text and len(text.strip()) > 0:
        tokenizer.setText(text)
        while tokenizer.nextSentence(forms, None):
            ner.recognize(forms, entities)
            sentence_spans = []
            for ent in entities:
                cat = map_cnec_type(ent.type)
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
                    
    return {
        "id": item_id,
        "extracted": extracted
    }

def extract_nametag(model_path, items, enabled_cats, num_threads=1):
    import multiprocessing as mp
    
    raw_results = []
    total = len(items)
    last_log_time = time.time()
    
    if num_threads > 1 and total > 1:
        print(f"LOG:Extracting entities with NameTag 2 (Multithread: {num_threads} workers)...", flush=True)
        with mp.Pool(processes=num_threads, initializer=_init_nametag_worker, initargs=(model_path, enabled_cats)) as pool:
            for idx, res in enumerate(pool.imap_unordered(_nametag_worker_task, items, chunksize=10)):
                raw_results.append(res)
                current_time = time.time()
                if current_time - last_log_time >= 1.0 or idx == total - 1:
                    print(f"PROGRESS_NER:{idx + 1}/{total}", flush=True)
                if current_time - last_log_time >= 5.0 or idx == total - 1:
                    print(f"LOG:Extracted entities for {idx + 1} / {total} articles", flush=True)
                    last_log_time = current_time
    else:
        print("LOG:Extracting entities with NameTag 2 (Single thread)...", flush=True)
        _init_nametag_worker(model_path, enabled_cats)
        for idx, item in enumerate(items):
            raw_results.append(_nametag_worker_task(item))
            current_time = time.time()
            if current_time - last_log_time >= 1.0 or idx == total - 1:
                print(f"PROGRESS_NER:{idx + 1}/{total}", flush=True)
            if current_time - last_log_time >= 5.0 or idx == total - 1:
                print(f"LOG:Extracted entities for {idx + 1} / {total} articles", flush=True)
                last_log_time = current_time
                
    return raw_results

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
    
    CHUNK_SIZE = 2000
    OVERLAP = 200
    
    all_chunks = []
    chunk_to_item = []
    
    print("LOG:Chunking texts for RobeCzech inference...", flush=True)
    for item in items:
        text = item.get("text", "")
        item_id = item.get("id")
        
        if not text or len(text.strip()) == 0:
            continue
            
        start = 0
        while start < len(text):
            end = start + CHUNK_SIZE
            chunk = text[start:end]
            all_chunks.append(chunk)
            chunk_to_item.append(item_id)
            start += (CHUNK_SIZE - OVERLAP)
            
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

def main():
    sys.stdin.reconfigure(encoding='utf-8')
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    import io
    sys.stdout = sys.stderr

    if len(sys.argv) < 4:
        print("Usage: python ner_worker.py <engine> <model_path> <categories> [normalize] [num_threads]")
        sys.exit(1)

    engine = sys.argv[1].lower()
    model_path = sys.argv[2]
    categories_str = sys.argv[3]
    normalize_arg = sys.argv[4].lower() == "true" if len(sys.argv) > 4 else True
    num_threads = int(sys.argv[5]) if len(sys.argv) > 5 else 1
    num_threads = max(1, min(num_threads, 16))

    enabled_cats = set(c.strip().upper() for c in categories_str.split(",") if c.strip())

    try:
        input_data = sys.stdin.read()
        items = json.loads(input_data)

        if engine == "nametag":
            raw_results = extract_nametag(model_path, items, enabled_cats, num_threads)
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

        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
        sys.__stdout__.write(json.dumps(results, ensure_ascii=False))
        sys.__stdout__.flush()

    except Exception as e:
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
