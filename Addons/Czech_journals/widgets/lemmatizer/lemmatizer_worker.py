import os
import json
import multiprocessing

nlp = None

def init_worker(log_queue=None):
    """Initialize a separate Stanza pipeline inside each worker process."""
    global nlp
    pid = os.getpid()
    
    if log_queue:
        log_queue.put({"pid": pid, "msg": "Loading Stanza model..."})
        
    try:
        import stanza
        res_dir = os.path.expanduser('~/stanza_resources')
        nlp = stanza.Pipeline('cs', dir=res_dir, processors='tokenize,lemma,pos', use_gpu=False, verbose=False, download_method=None)
    except TypeError:
        import stanza
        res_dir = os.path.expanduser('~/stanza_resources')
        nlp = stanza.Pipeline('cs', dir=res_dir, processors='tokenize,lemma,pos', use_gpu=False, verbose=False)
    except Exception as e:
        if log_queue:
            log_queue.put({"pid": pid, "msg": f"Init failed: {e}"})
        print(f"Worker init failed: {e}")
        pass
        
    if log_queue and nlp is not None:
        log_queue.put({"pid": pid, "msg": "Model loaded. Ready to process."})

def process_line(json_line):
    """Worker function to lemmatize a single article from a JSON line."""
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
        # On failure, return empty tags so the process doesn't completely fail
        try:
            row_id = json.loads(json_line).get("id", -1)
            return json.dumps({"id": row_id, "tags": []}, ensure_ascii=False)
        except:
            return None
