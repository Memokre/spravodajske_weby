import os
import sys

current_dir = os.path.dirname(os.path.abspath(__file__))
addon_root = os.path.abspath(os.path.join(current_dir, "..", "..", ".."))
if addon_root not in sys.path:
    sys.path.insert(0, addon_root)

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
    import inspect
    import stanza
    from Addons.Czech_journals.utils.models.stanza_utils import ensure_stanza_models
    res_dir = ensure_stanza_models('cs')
    kwargs = {
        "dir": res_dir,
        "processors": "tokenize,pos,lemma",
        "tokenize_no_ssplit": True,
        "verbose": False,
        "use_gpu": False,
    }
    if "download_method" in inspect.signature(stanza.Pipeline.__init__).parameters:
        kwargs["download_method"] = None
    return stanza.Pipeline('cs', **kwargs)

def _get_feat(word, key):
    feats = getattr(word, "feats", None) or ""
    for part in feats.split("|"):
        if part.startswith(f"{key}="):
            return part.split("=", 1)[1]
    return ""


def _agree_adj_lemma(lem, noun_word):
    if not lem or not lem.endswith("ý"):
        return lem
    gender = _get_feat(noun_word, "Gender")
    number = _get_feat(noun_word, "Number")
    if number == "Plur":
        if gender == "Fem":
            return lem[:-1] + "é"
        if gender == "Neut":
            return lem[:-1] + "á"
        if gender == "Masc":
            return lem[:-1] + "é"
    if gender == "Fem":
        return lem[:-1] + "á"
    if gender == "Neut":
        return lem[:-1] + "é"
    return lem


def lemmatize_single_phrase(mention, nlp):
    if not mention or not mention.strip():
        return {"lemma": mention, "pos": "X"}
    mention = mention.strip()
    if len(mention) <= 3 or mention.isupper():
        return {"lemma": mention, "pos": "X"}
    doc = nlp(mention)
    words = [w for sent in doc.sentences for w in sent.words]
    lemmas = []
    pos_tags = []
    for idx, w in enumerate(words):
        lem = w.lemma if w.lemma else w.text
        if w.text and (len(w.text) <= 2 or w.text.isupper() or len(lem) > len(w.text) + 2):
            lem = w.text
        elif w.upos == "ADJ" and idx + 1 < len(words) and words[idx + 1].upos in ("NOUN", "PROPN"):
            lem = _agree_adj_lemma(lem, words[idx + 1])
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
    import time

    total_unique = len(unique_mentions)
    print(f"LOG:Checking word cache for {total_unique} unique entities...", flush=True)
    cached_lemmas = database.get_lemmas_batch(unique_mentions, namespace="ner_norm_v2")

    blank_spots = [m for m in unique_mentions if m not in cached_lemmas]

    if not blank_spots:
        print(f"LOG:Word cache: matched {len(cached_lemmas)} / {total_unique} entities (all found in cache).", flush=True)
        return {k: v["lemma"] for k, v in cached_lemmas.items()}

    total_blank = len(blank_spots)
    is_multi = num_threads > 1
    print(f"LOG:Word cache: matched {len(cached_lemmas)} / {total_unique} entities ({total_blank} new entities to process).", flush=True)

    new_results = {}
    chunk_size = 50
    chunks = [blank_spots[i:i + chunk_size] for i in range(0, total_blank, chunk_size)]
    total_chunks = len(chunks)
    last_log_time = time.time()

    multiprocessing_done = False
    if is_multi and total_chunks > 1:
        print(f"LOG:Spawning {num_threads} Stanza worker(s)...", flush=True)
        try:
            import multiprocessing as mp
            with mp.Pool(processes=num_threads, initializer=_init_stanza_worker) as pool:
                for idx, res_chunk in enumerate(pool.imap_unordered(_stanza_worker_task, chunks)):
                    new_results.update(res_chunk)
                    curr_time = time.time()
                    items_done = min(total_blank, (idx + 1) * chunk_size)
                    if curr_time - last_log_time >= 1.0 or idx == total_chunks - 1:
                        print(f"PROGRESS_NORM:{items_done}/{total_blank}", flush=True)
                    if curr_time - last_log_time >= 5.0 or idx == total_chunks - 1:
                        pct = int((items_done / total_blank) * 100)
                        print(f"LOG:Normalised {items_done} / {total_blank} new entities ({pct}%)...", flush=True)
                        last_log_time = curr_time
            multiprocessing_done = True
        except Exception as e:
            print(f"LOG:Multiprocessing normalization failed: {e}. Falling back to single-thread mode.", flush=True)

    if not multiprocessing_done:
        if not is_multi:
            print("LOG:Processing entities with Stanza (Single thread)...", flush=True)
        nlp = get_stanza_pipeline()
        remaining = [m for m in blank_spots if m not in new_results]
        rem_chunks = [remaining[i:i + chunk_size] for i in range(0, len(remaining), chunk_size)]
        for idx, chunk in enumerate(rem_chunks):
            for m in chunk:
                new_results[m] = lemmatize_single_phrase(m, nlp)
            curr_time = time.time()
            items_done = len(new_results)
            if curr_time - last_log_time >= 1.0 or idx == len(rem_chunks) - 1:
                print(f"PROGRESS_NORM:{items_done}/{total_blank}", flush=True)
            if curr_time - last_log_time >= 5.0 or idx == len(rem_chunks) - 1:
                pct = int((items_done / total_blank) * 100)
                print(f"LOG:Normalised {items_done} / {total_blank} new entities ({pct}%)...", flush=True)
                last_log_time = curr_time

    print(f"LOG:Saving {len(new_results)} new entities to SQLite cache...", flush=True)
    database.save_lemmas_batch(new_results, namespace="ner_norm_v2")
    try:
        database.prune_lemmas_cache(headroom=0.1)
    except Exception:
        pass

    final_map = {}
    for m in unique_mentions:
        if m in cached_lemmas:
            final_map[m] = cached_lemmas[m]["lemma"]
        elif m in new_results:
            final_map[m] = new_results[m]["lemma"]
        else:
            final_map[m] = m

    return final_map
