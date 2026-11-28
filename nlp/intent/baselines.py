# -*- coding: utf-8 -*-
"""Baselines, all selected on the validation split only.

  B0 current_routing  what the bot does today: every free-text message goes to lesson Q&A
  B1 tfidf_lr         TF-IDF (word or char n-grams) + logistic regression
  B2 frozen_minilm_lr MiniLM mean-pooled sentence vectors (no fine-tuning) + logistic regression

    MINILM_DIR=/path/to/minilm python baselines.py
"""
import itertools
import sys
import time
from pathlib import Path

import numpy as np
import torch
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

sys.path.insert(0, str(Path(__file__).parent))
from common import LABELS, RESULTS, dump, load, normalize, scores   # noqa: E402
from train_minilm import oct_setup_rows                             # noqa: E402

SPLITS = ("val", "test", "challenge", "oct_setup")


def save(name, data, preds, confs, extra):
    for split in SPLITS:
        dump([{"text": r["text"], "label": r["label"], "lang": r["lang"], "group": r["group"],
               "pred": p, "conf": c} for r, p, c in zip(data[split], preds[split], confs[split])],
             RESULTS / "runs" / name / f"preds_{split}.json")
    dump(extra, RESULTS / "runs" / name / "run.json")


def current_routing(data):
    preds = {s: ["lesson"] * len(data[s]) for s in SPLITS}
    confs = {s: [1.0] * len(data[s]) for s in SPLITS}
    save("current_routing", data, preds, confs, {"rule": "every free-text message -> lesson"})


def fit_lr(Xtr, ytr, Xva, yva, Cs):
    best = None
    for C in Cs:
        clf = LogisticRegression(C=C, max_iter=3000, random_state=13).fit(Xtr, ytr)
        f = scores(yva, clf.predict(Xva).tolist())["macro_f1"]
        if best is None or f > best[0]:
            best = (f, C, clf)
    return best


def tfidf(data):
    txt = {s: [normalize(r["text"]) for r in data[s]] for s in ("train",) + SPLITS}
    y = {s: [r["label"] for r in data[s]] for s in ("train",) + SPLITS}
    grid = {"analyzer": [("word", (1, 2)), ("char_wb", (2, 5))], "C": [0.5, 2.0, 8.0, 32.0, 128.0]}
    trials, best = [], None
    for (an, ng) in grid["analyzer"]:
        vec = TfidfVectorizer(analyzer=an, ngram_range=ng, lowercase=True, sublinear_tf=True, min_df=1)
        Xtr = vec.fit_transform(txt["train"])
        f, C, clf = fit_lr(Xtr, y["train"], vec.transform(txt["val"]), y["val"], grid["C"])
        for c in grid["C"]:
            clf_c = LogisticRegression(C=c, max_iter=3000, random_state=13).fit(Xtr, y["train"])
            trials.append({"analyzer": an, "ngram": list(ng), "C": c,
                           "val_macro_f1": scores(y["val"], clf_c.predict(vec.transform(txt["val"])).tolist())["macro_f1"]})
        if best is None or f > best[0]:
            best = (f, an, ng, C, vec, clf)
    f, an, ng, C, vec, clf = best
    preds, confs = {}, {}
    for s in SPLITS:
        P = clf.predict_proba(vec.transform(txt[s]))
        preds[s] = [clf.classes_[i] for i in P.argmax(1)]
        confs[s] = P.max(1).tolist()
    t = time.perf_counter()
    for x in txt["test"][:100]:
        clf.predict(vec.transform([x]))
    lat = (time.perf_counter() - t) * 10
    save("tfidf_lr", data, preds, confs, {"selected": {"analyzer": an, "ngram": list(ng), "C": C, "val_macro_f1": f},
                                          "grid": trials, "vocab_size": len(vec.vocabulary_), "latency_ms_mean": lat})
    print("tfidf selected", an, ng, C, round(f, 4))


@torch.no_grad()
def embed(texts, tok, enc, bs=32):
    out = []
    for i in range(0, len(texts), bs):
        e = tok(texts[i:i + bs], padding=True, truncation=True, max_length=64, return_tensors="pt")
        h = enc(**e).last_hidden_state
        m = e["attention_mask"].unsqueeze(-1).float()
        out.append(((h * m).sum(1) / m.sum(1)).numpy())
    return np.vstack(out)


def frozen(data):
    from model import DEFAULT_DIR
    from transformers import AutoModel, AutoTokenizer
    tok, enc = AutoTokenizer.from_pretrained(DEFAULT_DIR), AutoModel.from_pretrained(DEFAULT_DIR).eval()
    X = {s: embed([normalize(r["text"]) for r in data[s]], tok, enc) for s in ("train",) + SPLITS}
    y = {s: [r["label"] for r in data[s]] for s in ("train",) + SPLITS}
    f, C, clf = fit_lr(X["train"], y["train"], X["val"], y["val"], [0.5, 2.0, 8.0, 32.0, 128.0])
    preds, confs = {}, {}
    for s in SPLITS:
        P = clf.predict_proba(X[s])
        preds[s] = [clf.classes_[i] for i in P.argmax(1)]
        confs[s] = P.max(1).tolist()
    save("frozen_minilm_lr", data, preds, confs, {"selected": {"C": C, "val_macro_f1": f}})
    print("frozen selected C", C, round(f, 4))


def main():
    data = {s: load(s) for s in ("train", "val", "test", "challenge")}
    data["oct_setup"] = oct_setup_rows()
    current_routing(data)
    tfidf(data)
    if "--no-frozen" not in sys.argv:
        frozen(data)


if __name__ == "__main__":
    main()
