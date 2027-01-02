import sys
import json
import os

ADDON_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
if ADDON_ROOT not in sys.path:
    sys.path.insert(0, ADDON_ROOT)

from Addons.Czech_journals.utils.models import load_topic_model, infer_topic_distributions

def main():
    sys.stdin.reconfigure(encoding='utf-8')
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    sys.stdout = sys.stderr

    if len(sys.argv) < 4:
        print("Usage: python topic_inference_worker.py <model_file> <model_type> <threshold> [level]")
        sys.exit(1)

    model_file = sys.argv[1]
    model_type = sys.argv[2]
    threshold = float(sys.argv[3])
    level = sys.argv[4] if len(sys.argv) > 4 else "sub"
    num_threads = int(sys.argv[5]) if len(sys.argv) > 5 else 4

    input_data = sys.stdin.read()
    data = json.loads(input_data)

    model_info = load_topic_model(model_file, model_type)
    results = infer_topic_distributions(model_info, data, threshold=threshold, level=level, num_threads=num_threads)

    sys.__stdout__.write(json.dumps(results))
    sys.__stdout__.flush()

if __name__ == "__main__":
    main()
