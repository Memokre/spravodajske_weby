import sys
import os

def main():
    try:
        import stanza
    except ImportError:
        print("ERROR_IMPORT")
        sys.exit(1)

    lang = 'cs'
    res_dir = os.path.expanduser('~/stanza_resources')
    
    if os.path.exists(res_dir):
        for root, dirs, files in os.walk(res_dir):
            for file in files:
                if file.endswith('.lock'):
                    try:
                        os.remove(os.path.join(root, file))
                    except:
                        pass
    
    if not os.path.exists(os.path.join(res_dir, lang)):
        print("DOWNLOADING")
        try:
            stanza.download(lang, model_dir=res_dir)
            print("SUCCESS")
        except Exception as e:
            print(f"ERROR_DOWNLOAD:{e}")
            sys.exit(1)
    else:
        print("EXISTS")

if __name__ == "__main__":
    main()
