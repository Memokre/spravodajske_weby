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

    lang = 'cs'
    res_dir = clear_stanza_locks()
    if not os.path.exists(os.path.join(res_dir, lang)):
        print("DOWNLOADING")
        try:
            ensure_stanza_models(lang)
            print("SUCCESS")
        except Exception as e:
            print(f"ERROR_DOWNLOAD:{e}")
            sys.exit(1)
    else:
        print("EXISTS")

if __name__ == "__main__":
    main()
