import os


def clear_stanza_locks(res_dir=None):
    if res_dir is None:
        res_dir = os.path.expanduser("~/stanza_resources")
    if not os.path.exists(res_dir):
        return res_dir
    for root, _, files in os.walk(res_dir):
        for fname in files:
            if fname.endswith(".lock"):
                try:
                    os.remove(os.path.join(root, fname))
                except Exception:
                    pass
    return res_dir


def ensure_stanza_models(lang="cs"):
    import stanza
    res_dir = clear_stanza_locks()
    if not os.path.exists(os.path.join(res_dir, lang)):
        stanza.download(lang, model_dir=res_dir)
    return res_dir
