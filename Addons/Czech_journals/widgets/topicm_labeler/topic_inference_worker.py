import sys
import json
import ast

def main():
    if len(sys.argv) < 4:
        print("Usage: python topic_inference_worker.py <model_file> <model_type> <input_json> <output_json> <threshold>")
        sys.exit(1)

    model_file = sys.argv[1]
    model_type = sys.argv[2]
    input_json = sys.argv[3]
    output_json = sys.argv[4]
    threshold = float(sys.argv[5])

    # Read inputs
    with open(input_json, 'r', encoding='utf-8') as f:
        data = json.load(f)
        
    is_gensim = model_file.endswith(".model")
    
    # Load Model
    if is_gensim:
        from gensim.models import LdaModel
        model = LdaModel.load(model_file)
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

    results = []

    # If Tomotopy, we can batch
    if not is_gensim:
        docs = [model.make_doc(item["tokens"]) if item["tokens"] else model.make_doc([""]) for item in data]
        # Force Tomotopy to use all available CPU cores via OpenMP
        model.infer(docs, workers=0)
        
        for i, doc in enumerate(docs):
            if not data[i]["tokens"]:
                results.append({"id": data[i]["id"], "topics": []})
            else:
                dist = [(tid, prob) for tid, prob in enumerate(doc.get_topic_dist())]
                valid = [(t, float(p)) for t, p in dist if p >= threshold]
                valid.sort(key=lambda x: x[1], reverse=True)
                results.append({"id": data[i]["id"], "topics": valid})
                
    else:
        for item in data:
            tokens = item["tokens"]
            if not tokens:
                results.append({"id": item["id"], "topics": []})
            else:
                bow = model.id2word.doc2bow(tokens)
                dist = model[bow]
                if isinstance(dist, tuple) and len(dist) == 3:
                    dist = dist[0]
                valid = [(t, float(p)) for t, p in dist if p >= threshold]
                valid.sort(key=lambda x: x[1], reverse=True)
                results.append({"id": item["id"], "topics": valid})

    with open(output_json, 'w', encoding='utf-8') as f:
        json.dump(results, f)

if __name__ == "__main__":
    main()
