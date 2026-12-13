from collections import defaultdict

def extract_topic_words(model_info, top_n=30, level="sub"):
    mtype = model_info.get("type")
    output = []

    if mtype == "tomotopy":
        model = model_info["model"]
        if model_info.get("is_pam") and level == "super":
            k1 = model_info.get("k1", 20)
            for s in range(k1):
                sub_topics = model.get_sub_topics(s)
                word_scores = defaultdict(float)
                for sub_id, sub_prob in sub_topics:
                    for w, p in model.get_topic_words(sub_id, top_n=top_n * 2):
                        word_scores[w] += p * sub_prob
                sorted_words = sorted(word_scores.items(), key=lambda x: x[1], reverse=True)[:top_n]
                keywords = [{"word": str(w), "weight": float(score)} for w, score in sorted_words]
                output.append({"tid": s, "keywords": keywords})
            return output

        num_topics = model_info.get("num_topics", model.k)
        for tid in range(num_topics):
            word_probs = model.get_topic_words(tid, top_n=top_n)
            keywords = [{"word": str(w), "weight": float(p)} for w, p in word_probs]
            output.append({"tid": tid, "keywords": keywords})
        return output

    if mtype == "gensim":
        model = model_info["model"]
        num_topics = model_info.get("num_topics", model.num_topics)
        for tid in range(num_topics):
            word_probs = model.show_topic(tid, topn=top_n)
            keywords = [{"word": str(w), "weight": float(p)} for w, p in word_probs]
            output.append({"tid": tid, "keywords": keywords})
        return output

    if mtype == "vector":
        import os
        import csv
        model_dir = model_info.get("model_dir", "")
        csv_path = os.path.join(model_dir, "topics_30_words_map.csv")
        if os.path.exists(csv_path):
            with open(csv_path, "r", encoding="utf-8") as f:
                reader = csv.reader(f)
                header = next(reader, None)
                for row_idx, row in enumerate(reader):
                    if len(row) < 4:
                        continue
                    tid_raw = str(row[0]).strip()
                    if tid_raw.startswith("Topic_"):
                        try:
                            tid = int(tid_raw.split("_")[1])
                        except Exception:
                            tid = row_idx
                    else:
                        try:
                            tid = int(tid_raw)
                        except Exception:
                            tid = row_idx
                    raw_words = row[3]
                    words_list = [w.strip() for w in raw_words.split(",") if w.strip()][:top_n]
                    keywords = [{"word": str(w), "weight": float(round(1.0 / (idx + 1.0), 4))} for idx, w in enumerate(words_list)]
                    output.append({"tid": tid, "keywords": keywords})
            if output:
                return output
        kv = model_info["model"]
        centroids = model_info["centroids"]
        num_topics = model_info.get("num_topics", centroids.shape[0])
        for tid in range(num_topics):
            centroid = centroids[tid]
            sim_words = kv.most_similar(positive=[centroid], topn=top_n)
            keywords = [{"word": str(w), "weight": float(p)} for w, p in sim_words]
            output.append({"tid": tid, "keywords": keywords})
        return output

    if mtype == "bert":
        import os
        import csv
        model_dir = model_info.get("model_dir", "")
        csv_path = os.path.join(model_dir, "topics_30_words_map.csv")
        num_topics = model_info.get("num_topics", 0)
        if os.path.exists(csv_path):
            with open(csv_path, "r", encoding="utf-8") as f:
                reader = csv.reader(f)
                header = next(reader, None)
                for row_idx, row in enumerate(reader):
                    if len(row) < 4:
                        continue
                    raw_words = row[3]
                    words_list = [w.strip() for w in raw_words.split(",") if w.strip()][:top_n]
                    keywords = [{"word": str(w), "weight": float(round(1.0 / (idx + 1.0), 4))} for idx, w in enumerate(words_list)]
                    output.append({"tid": row_idx, "keywords": keywords})
            if output:
                return output
        kv = model_info.get("kv")
        centroids = model_info.get("centroids")
        if kv is not None and centroids is not None and len(centroids) > 0:
            for tid in range(min(num_topics, len(centroids))):
                sim_words = kv.most_similar(positive=[centroids[tid]], topn=top_n)
                keywords = [{"word": str(w), "weight": float(p)} for w, p in sim_words]
                output.append({"tid": tid, "keywords": keywords})
            return output
        for tid in range(num_topics):
            output.append({"tid": tid, "keywords": []})
        return output

    raise ValueError(f"Unknown model info type: {mtype}")
