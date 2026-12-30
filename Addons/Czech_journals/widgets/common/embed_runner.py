import json
import sys
import numpy as np
from sklearn.preprocessing import normalize


def main():
    in_path = sys.argv[1]
    out_path = sys.argv[2]
    with open(in_path, "r", encoding="utf-8") as f:
        payload = json.load(f)

    texts = payload["texts"]
    model_name = payload["model_name"]
    batch_size = int(payload.get("batch_size", 32))

    import torch
    from transformers import AutoModel, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(model_name, local_files_only=True)
    model = AutoModel.from_pretrained(model_name, local_files_only=True)
    model.eval()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)

    all_embs = []
    total = max(1, len(texts))
    with torch.no_grad():
        for start in range(0, len(texts), batch_size):
            batch = [t[:1000] for t in texts[start : start + batch_size]]
            enc = tokenizer(
                batch,
                padding=True,
                truncation=True,
                max_length=256,
                return_tensors="pt",
            ).to(device)
            out = model(**enc)
            mask = enc["attention_mask"].unsqueeze(-1).expand(out.last_hidden_state.size()).float()
            summed = torch.sum(out.last_hidden_state * mask, dim=1)
            counts = torch.clamp(mask.sum(dim=1), min=1e-9)
            all_embs.append((summed / counts).cpu().numpy())
            done = min(total, start + len(batch))
            print(f"PROGRESS:{int((done / total) * 100)}", flush=True)

    mat = normalize(np.vstack(all_embs), norm="l2")
    np.savez_compressed(out_path, embeddings=mat)


if __name__ == "__main__":
    main()
