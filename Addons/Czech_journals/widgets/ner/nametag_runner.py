import os
import time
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
