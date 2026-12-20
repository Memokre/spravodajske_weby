import re

SENTENCE_SPLIT_REGEX = re.compile(r'(?<=[.!?])\s+(?=[A-ZÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ0-9])')


def build_entity_gate_pattern(ename):
    tokens = str(ename).split()
    parts = []
    for tok in tokens:
        if len(tok) >= 4:
            stem = tok[:max(3, len(tok) - 2)]
            parts.append(rf'{re.escape(stem)}\w*')
        else:
            parts.append(re.escape(tok))
    joined = r'\s+'.join(parts)
    return re.compile(rf'(?<!\w){joined}(?!\w)', re.IGNORECASE)

def split_into_sentences(text):
    if not text:
        return []
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = [p.strip() for p in cleaned.split("\n") if p.strip()]
    sentences = []
    for p in paragraphs:
        splits = SENTENCE_SPLIT_REGEX.split(p)
        for s in splits:
            s_clean = s.strip()
            if s_clean:
                sentences.append(s_clean)
    return sentences

def extract_target_clause_from_sentence(sentence_obj, target_str):
    target_words = target_str.lower().split()
    words = sentence_obj.words
    matched_ids = []
    for i in range(len(words)):
        match = True
        for j, tw in enumerate(target_words):
            if i + j >= len(words):
                match = False
                break
            w_curr = words[i + j]
            text_low = w_curr.text.lower()
            lemma_low = (w_curr.lemma or "").lower()
            if tw not in text_low and tw not in lemma_low:
                match = False
                break
        if match:
            matched_ids = [w.id for w in words[i:i + len(target_words)]]
            break

    if not matched_ids:
        return sentence_obj.text

    word_by_id = {w.id: w for w in words}
    children_map = {}
    for w in words:
        children_map.setdefault(w.head, []).append(w.id)

    target_word = word_by_id[matched_ids[0]]
    curr = target_word
    visited = set()
    while curr.head != 0 and curr.id not in visited:
        visited.add(curr.id)
        head_word = word_by_id.get(curr.head)
        if not head_word:
            break
        if curr.deprel in ("nsubj", "obj", "iobj", "obl", "nsubj:pass"):
            curr = head_word
            break
        if head_word.upos in ("VERB", "ADJ", "AUX"):
            curr = head_word
            break
        curr = head_word

    clause_root_id = curr.id

    def get_subtree(root_id):
        sub = [root_id]
        stack = [root_id]
        while stack:
            nid = stack.pop()
            for cid in children_map.get(nid, []):
                cw = word_by_id[cid]
                if cw.deprel in ("conj", "advcl") and cid != root_id:
                    continue
                sub.append(cid)
                stack.append(cid)
        return sub

    subtree_ids = set(get_subtree(clause_root_id))
    clause_words = [w for w in words if w.id in subtree_ids]
    clause_words.sort(key=lambda w: w.id)
    raw_clause = " ".join(w.text for w in clause_words).strip()
    if len(raw_clause) < 12:
        return sentence_obj.text
    return raw_clause

def extract_entity_mentions_from_article(doc_id, url, title, text, entity_dict, nlp=None, use_syntax=True, window_size=0):
    sentences = split_into_sentences(text)
    if not sentences or not entity_dict:
        return []

    entity_patterns = {}
    for ename in entity_dict.keys():
        entity_patterns[ename] = build_entity_gate_pattern(ename)

    sentence_mentions = []
    for s_idx, s_text in enumerate(sentences):
        matched_in_sent = []
        for ename, pattern in entity_patterns.items():
            if pattern.search(s_text):
                matched_in_sent.append(ename)
        if matched_in_sent:
            sentence_mentions.append((s_idx, s_text, matched_in_sent))

    if not sentence_mentions:
        return []

    records = []
    for s_idx, s_text, matched_entities in sentence_mentions:
        stanza_sent = None
        if use_syntax and nlp is not None:
            try:
                doc = nlp(s_text)
                if doc and doc.sentences:
                    stanza_sent = doc.sentences[0]
            except Exception:
                stanza_sent = None

        start_w = max(0, s_idx - window_size)
        end_w = min(len(sentences), s_idx + window_size + 1)
        window_text = " ".join(sentences[start_w:end_w])

        for ename in matched_entities:
            etype = entity_dict.get(ename, "MISC")
            if stanza_sent is not None:
                clause = extract_target_clause_from_sentence(stanza_sent, ename)
            else:
                clause = window_text

            records.append({
                "doc_id": doc_id,
                "url": url,
                "title": title,
                "entity": ename,
                "type": etype,
                "clause": clause,
                "sentence": s_text,
                "sentence_idx": s_idx
            })

    return records
