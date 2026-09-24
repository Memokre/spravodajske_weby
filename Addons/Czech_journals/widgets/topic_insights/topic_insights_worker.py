import sys
import json
import os

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from Addons.Czech_journals.utils.models import load_topic_model, extract_topic_words

def main():
    if len(sys.argv) < 3:
        print("Usage: python topic_insights_worker.py <model_file> <model_type> [top_n] [level]")
        sys.exit(1)

    model_file = sys.argv[1]
    model_type = sys.argv[2]

    top_n = 30
    if len(sys.argv) >= 4:
        top_n = int(sys.argv[3])

    level = sys.argv[4] if len(sys.argv) >= 5 else "sub"

    print(f"[Worker] Starting extraction. model_type: {model_type}, top_n: {top_n}, level: {level}", file=sys.stderr)
    model_info = load_topic_model(model_file, model_type)
    output = extract_topic_words(model_info, top_n=top_n, level=level)

    print(f"[Worker] Done. Returning {len(output)} topics.", file=sys.stderr)
    print(json.dumps(output, ensure_ascii=False))

if __name__ == "__main__":
    main()
