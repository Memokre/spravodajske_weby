import os
import sys
import json

current_dir = os.path.dirname(os.path.abspath(__file__))
addon_root = os.path.abspath(os.path.join(current_dir, "..", "..", ".."))
if addon_root not in sys.path:
    sys.path.insert(0, addon_root)
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

try:
    from .nametag_runner import (
        map_cnec_type,
        _init_nametag_worker,
        _nametag_worker_task,
        extract_nametag
    )
    from .robeczech_runner import (
        map_hf_group,
        extract_robeczech
    )
    from .stanza_normalizer import (
        _clear_stanza_locks,
        get_stanza_pipeline,
        lemmatize_single_phrase,
        _init_stanza_worker,
        _stanza_worker_task,
        normalize_mentions_batch
    )
except ImportError:
    from nametag_runner import (
        map_cnec_type,
        _init_nametag_worker,
        _nametag_worker_task,
        extract_nametag
    )
    from robeczech_runner import (
        map_hf_group,
        extract_robeczech
    )
    from stanza_normalizer import (
        _clear_stanza_locks,
        get_stanza_pipeline,
        lemmatize_single_phrase,
        _init_stanza_worker,
        _stanza_worker_task,
        normalize_mentions_batch
    )

def main():
    sys.stdin.reconfigure(encoding='utf-8')
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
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

    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
