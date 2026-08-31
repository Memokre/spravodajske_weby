import json
from collections import defaultdict
import numpy as np

def generate_network_data(corpus, probability_threshold=0.1):
    if corpus is None or len(corpus) == 0:
        return {"nodes": [], "links": []}
        
    domain = corpus.domain
    topic_var = None
    for meta in domain.metas:
        if meta.name in ["TOPICS", "topics_json", "topics"]:
            topic_var = meta
            break
            
    if not topic_var:
        return {"nodes": [], "links": []}

    # Count node mentions and link co-occurrences
    node_mentions = defaultdict(int)
    link_counts = defaultdict(int)
    
    for item in corpus:
        val = item[topic_var]
        if not val or str(val) == "nan" or str(val) == "":
            continue
            
        try:
            parsed = json.loads(str(val))
        except Exception:
            continue
            
        # Get active topics for this article
        active_topics = []
        
        if isinstance(parsed, list):
            for t_dict in parsed:
                topic = t_dict.get("name", "")
                prob = float(t_dict.get("value", 0.0))
                if topic and prob >= probability_threshold:
                    active_topics.append(topic)
                    node_mentions[topic] += 1
        elif isinstance(parsed, dict):
            for topic, prob in parsed.items():
                if float(prob) >= probability_threshold:
                    active_topics.append(topic)
                    node_mentions[topic] += 1
                
        # Co-occurrence pairs (undirected, so sort alphabetically)
        active_topics = list(set(active_topics))
        active_topics.sort()
        for i in range(len(active_topics)):
            for j in range(i + 1, len(active_topics)):
                t1 = active_topics[i]
                t2 = active_topics[j]
                link_counts[(t1, t2)] += 1
                
    # Format for D3
    nodes = []
    colors = [
        '#3b82f6', '#a855f7', '#06b6d4', '#ef4444', '#f59e0b', 
        '#10b981', '#ec4899', '#8b5cf6', '#f97316', '#64748b',
        '#4ade80', '#c084fc', '#f472b6', '#38bdf8', '#fbbf24',
        '#f87171', '#818cf8', '#34d399', '#a3e635', '#2dd4bf'
    ]
    
    sorted_topics = sorted(node_mentions.keys(), key=lambda t: node_mentions[t], reverse=True)
    max_mentions = max(node_mentions.values()) if node_mentions else 1
    
    for i, topic in enumerate(sorted_topics):
        count = node_mentions[topic]
        # Calculate radius (min 10, max 35) based on area mapping
        rad = 12 + (23 * np.sqrt(count / max_mentions))
        
        nodes.append({
            "id": topic,
            "name": topic,
            "color": colors[i % len(colors)],
            "mentions": count,
            "radius": round(rad, 1)
        })
        
    links = []
    for (t1, t2), count in link_counts.items():
        links.append({
            "source": t1,
            "target": t2,
            "value": count
        })
        
    return {
        "nodes": nodes,
        "links": links
    }
