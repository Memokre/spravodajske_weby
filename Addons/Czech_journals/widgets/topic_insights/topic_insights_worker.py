import sys
import json
import os

# Ensure we can import Addons.Czech_journals even if run from a weird CWD
ADDON_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
if ADDON_ROOT not in sys.path:
    sys.path.insert(0, ADDON_ROOT)

from Addons.Czech_journals.utils.theme import get_color_for_topic

def main():
    if len(sys.argv) < 4:
        print("Usage: python topic_insights_worker.py <model_file> <model_type> <topic_map_json> [top_n]")
        sys.exit(1)

    model_file = sys.argv[1]
    model_type = sys.argv[2]
    map_file = sys.argv[3]
    
    if len(sys.argv) < 5:
        top_n = 30
    else:
        top_n = int(sys.argv[4])
        
    map_mode = 1
    if len(sys.argv) >= 6:
        map_mode = int(sys.argv[5])
        
    print(f"[Worker] Starting extraction. model_type: {model_type}, top_n: {top_n}", file=sys.stderr)

    topic_map = {}
    if os.path.exists(map_file):
        with open(map_file, 'r', encoding='utf-8') as f:
            topic_map = json.load(f)

    topic_names = {}
    for tid_str, dist in topic_map.items():
        if tid_str.startswith("Topic_"):
            tid = int(tid_str.split("_")[1])
        else:
            try:
                tid = int(tid_str)
            except:
                continue
                
        if map_mode == 2:
            top_label = f"Topic {tid}"
        elif isinstance(dist, dict) and ("general" in dist or "narrow" in dist):
            target_key = "general" if map_mode == 0 else "narrow"
            target_dist = dist.get(target_key, {})
            if target_dist:
                top_label = max(target_dist.items(), key=lambda x: float(x[1]))[0]
            else:
                top_label = f"Topic {tid}"
        elif dist:
            top_label = max(dist.items(), key=lambda x: float(x[1]))[0]
        else:
            top_label = f"Topic {tid}"
            
        topic_names[tid] = top_label

    is_gensim = model_file.endswith(".model")
    
    print(f"[Worker] Loading model {model_file} (is_gensim={is_gensim})", file=sys.stderr)
    
    if is_gensim:
        from gensim.models import LdaModel
        model = LdaModel.load(model_file)
        num_topics = model.num_topics
    else:
        import tomotopy as tp
        if "CTM" in model_type:
            model = tp.CTModel.load(model_file)
        elif "PAM" in model_type:
            model = tp.PAModel.load(model_file)
        elif "LDA" in model_type:
            model = tp.LDAModel.load(model_file)
        else:
            raise ValueError(f"Unsupported model type {model_type}")
        num_topics = model.k
        
    print(f"[Worker] Model loaded successfully. Num topics: {num_topics}", file=sys.stderr)

    # Group topics by their resolved name to avoid duplicates
    grouped_topics = {}
    
    print(f"[Worker] Compiling and grouping topics.", file=sys.stderr)
    
    for tid in range(num_topics):
        keywords = []
        if is_gensim:
            word_probs = model.show_topic(tid, topn=top_n)
            for word, weight in word_probs:
                keywords.append({"word": str(word), "weight": float(weight)})
        else:
            if "PAM" in model_type:
                word_probs = model.get_topic_words(tid, top_n=top_n)
            else:
                word_probs = model.get_topic_words(tid, top_n=top_n)
                
            for word, weight in word_probs:
                keywords.append({"word": str(word), "weight": float(weight)})

        name = topic_names.get(tid, f"Topic {tid}")
        
        if name not in grouped_topics:
            grouped_topics[name] = {
                "id": f"grouped_{abs(hash(name))}",
                "name": name,
                "color": get_color_for_topic(name),
                "desc": f"Aggregated from {model_type}",
                "prob": 0.0,
                "keywords": []
            }
            
        # Add keywords
        for kw in keywords:
            # check if word exists in this group
            existing = next((item for item in grouped_topics[name]["keywords"] if item["word"] == kw["word"]), None)
            if existing:
                existing["weight"] = max(existing["weight"], kw["weight"])
            else:
                grouped_topics[name]["keywords"].append(kw)

    # Finalize groups
    output_topics = []
    for name, group in grouped_topics.items():
        # Sort keywords by weight
        group["keywords"].sort(key=lambda x: x["weight"], reverse=True)
        # Keep top_n aggregated
        group["keywords"] = group["keywords"][:top_n]
        
        # Normalize weights for visualization
        if group["keywords"]:
            max_w = group["keywords"][0]["weight"]
            if max_w > 0:
                for k in group["keywords"]:
                    k["weight"] = k["weight"] / max_w
                    
        output_topics.append(group)
        
    print(f"[Worker] Done. Returning {len(output_topics)} grouped topics.", file=sys.stderr)
    print(json.dumps(output_topics))

if __name__ == "__main__":
    main()
