import sys
import os

def main():
    try:
        import stanza
    except ImportError:
        print("ERROR_IMPORT")
        sys.exit(1)

    addon_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    if addon_root not in sys.path:
        sys.path.insert(0, addon_root)
    from Addons.Czech_journals.utils.models.stanza_utils import clear_stanza_locks, ensure_stanza_models

    lang = sys.argv[2] if len(sys.argv) > 2 else 'cs'
    mode = sys.argv[1] if len(sys.argv) > 1 else 'download'
    res_dir = clear_stanza_locks()
    if not os.path.exists(os.path.join(res_dir, lang)):
        if mode == 'check':
            print("MISSING")
            return
        print("DOWNLOADING", flush=True)
        print("PROGRESS:-1", flush=True)
        try:
            ensure_stanza_models(lang)
            print("PROGRESS:100", flush=True)
            print("SUCCESS", flush=True)
        except Exception as e:
            print(f"ERROR_DOWNLOAD:{e}", flush=True)
            sys.exit(1)
    else:
        print("EXISTS", flush=True)
        if mode == 'download':
            print("SUCCESS", flush=True)

if __name__ == "__main__":
    main()
