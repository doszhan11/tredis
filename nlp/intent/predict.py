# -*- coding: utf-8 -*-
"""Live demo: show every step from raw text to the bot route.

    MINILM_DIR=/path/to/minilm python predict.py "Алтынға свип 60 минут, мсс 3 минут, тек лонг"
    MINILM_DIR=/path/to/minilm python predict.py            # interactive
"""
import json
import sys
import time
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).parent))
from common import LABELS, RESULTS, ROOT, ROUTE, normalize   # noqa: E402
from model import DEFAULT_DIR, load_checkpoint, tokenizer      # noqa: E402


def selected_checkpoint():
    m = json.loads((RESULTS / "metrics.json").read_text())
    return ROOT / "checkpoints" / f"{m['selected_model']}.pt"


def show(text, tok, model, cfg):
    t0 = time.perf_counter()
    clean = normalize(text)
    enc = tok(clean, return_tensors="pt", truncation=True, max_length=cfg["max_length"])
    with torch.no_grad():
        probs = torch.softmax(model(enc["input_ids"], enc["attention_mask"]), -1)[0]
    ms = (time.perf_counter() - t0) * 1000
    ids = enc["input_ids"][0].tolist()
    print(f"\nraw        : {text}")
    print(f"normalized : {clean}")
    print(f"tokens ({len(ids)}): {tok.convert_ids_to_tokens(ids)}")
    print(f"token ids  : {ids}")
    print(f"mask       : {enc['attention_mask'][0].tolist()}")
    order = probs.argsort(descending=True).tolist()
    for i in order[:3]:
        print(f"  {LABELS[i]:8s} {probs[i]:.3f}")
    best = LABELS[order[0]]
    print(f"intent     : {best}  (confidence {probs[order[0]]:.2f}, {ms:.0f} ms)")
    print(f"route      : {ROUTE[best]}")


def main():
    model, ck = load_checkpoint(selected_checkpoint(), DEFAULT_DIR)
    tok = tokenizer(DEFAULT_DIR)
    if len(sys.argv) > 1:
        show(" ".join(sys.argv[1:]), tok, model, ck["config"])
        return
    while True:
        try:
            text = input("\nmessage> ").strip()
        except EOFError:
            break
        if text:
            show(text, tok, model, ck["config"])


if __name__ == "__main__":
    main()
