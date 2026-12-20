import os
import json
import multiprocessing

nlp = None

def init_worker(log_queue=None, worker_id=None, pretokenized=True):
    global nlp
    pid = os.getpid()
    prefix = f"Worker #{worker_id}" if worker_id is not None else f"Worker (PID {pid})"

    if log_queue:
        log_queue.put({"pid": pid, "msg": f"{prefix}: loading Stanza pipeline..."})

    try:
        import torch
        torch.set_num_threads(1)
    except Exception:
        pass

    try:
        import inspect
        import stanza
        res_dir = os.path.expanduser('~/stanza_resources')
        kwargs = {
            "dir": res_dir,
            "processors": "tokenize,lemma,pos",
            "use_gpu": False,
            "verbose": False,
            "tokenize_pretokenized": bool(pretokenized),
        }
        if "download_method" in inspect.signature(stanza.Pipeline.__init__).parameters:
            kwargs["download_method"] = None
        nlp = stanza.Pipeline('cs', **kwargs)
    except Exception as e:
        if log_queue:
            log_queue.put({"pid": pid, "msg": f"{prefix} failed to load: {e}"})
        print(f"{prefix} init failed: {e}")
        pass

    if log_queue and nlp is not None:
        log_queue.put({"pid": pid, "msg": f"{prefix}: ready to process."})

def _sentence_to_result(sentence, fallback_word):
    lemmas = []
    pos_tags = []
    for wd in sentence.words:
        lemmas.append(wd.lemma if wd.lemma else wd.text)
        pos_tags.append(wd.upos if wd.upos else "X")
    l_str = " ".join(lemmas) if lemmas else fallback_word
    p_str = " ".join(pos_tags) if pos_tags else "X"
    res = {"lemma": l_str, "pos": p_str}
    if not lemmas:
        res["_fallback"] = True
    return res

def _process_words_single(words):
    global nlp
    results = {}
    for w in words:
        try:
            doc = nlp([[w]])
            if doc.sentences:
                results[w] = _sentence_to_result(doc.sentences[0], w)
            else:
                results[w] = {"lemma": w, "pos": "X", "_fallback": True}
        except Exception:
            results[w] = {"lemma": w, "pos": "X", "_fallback": True}
    return results

def process_words_batch(words):
    global nlp
    clean_words = [w for w in words if w.strip()]
    if not clean_words:
        return {}
    if nlp is None:
        raise RuntimeError("Stanza pipeline is not initialized in worker.")

    try:
        doc = nlp([[w] for w in clean_words])
        sentences = doc.sentences
    except Exception:
        return _process_words_single(clean_words)

    if len(sentences) != len(clean_words):
        return _process_words_single(clean_words)

    results = {}
    for w, sentence in zip(clean_words, sentences):
        results[w] = _sentence_to_result(sentence, w)
    return results

def process_article_text(item):
    global nlp
    row_idx, text = item
    if not text or not str(text).strip():
        return row_idx, [], None
    if nlp is None:
        raise RuntimeError("Stanza pipeline is not initialized in worker.")
    try:
        doc = nlp(str(text))
    except Exception as exc:
        return row_idx, [], str(exc)
    tokens = []
    for sentence in doc.sentences:
        for wd in sentence.words:
            w = wd.text or ""
            if not w.strip():
                continue
            l = wd.lemma if wd.lemma else w
            p = wd.upos if wd.upos else "X"
            tokens.append({"w": w, "l": l, "p": p})
    return row_idx, tokens, None


def process_line(json_line):
    """Deprecated"""
    global nlp
    if not json_line.strip():
        return None

    try:
        data = json.loads(json_line)
        row_id = data.get("id")
        text = data.get("text", "")

        if not text:
            return json.dumps({"id": row_id, "tags": []}, ensure_ascii=False)

        words = text.split()
        chunk_size = 500
        tokens_data = []

        for i in range(0, len(words), chunk_size):
            chunk = " ".join(words[i:i + chunk_size])
            doc = nlp(chunk)
            for sentence in doc.sentences:
                for word in sentence.words:
                    tokens_data.append({
                        "w": word.text,
                        "l": word.lemma if word.lemma else word.text,
                        "p": word.upos
                    })

        return json.dumps({"id": row_id, "tags": tokens_data}, ensure_ascii=False)
    except Exception as e:
        try:
            row_id = json.loads(json_line).get("id", -1)
            return json.dumps({"id": row_id, "tags": []}, ensure_ascii=False)
        except:
            return None
