# -*- coding: utf-8 -*-
import json
import re
import unicodedata
from pathlib import Path

import numpy as np
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support

ROOT = Path(__file__).parent
DATA = ROOT / "data"
RESULTS = ROOT / "results"
LABELS = ["lesson", "explain", "advice", "setup", "pine", "account", "other"]
L2I = {l: i for i, l in enumerate(LABELS)}

# what the bot does with each intent
ROUTE = {
    "lesson": "lesson search (RAG over lessons_kb) + Haiku answer",
    "explain": "alert JSON -> text explanation",
    "advice": "polite refusal: education only, no trade calls",
    "setup": "slot filling -> save_alert_settings (confirm button)",
    "pine": "Sonnet Pine Script v6 writer (counts against the code limit)",
    "account": "tariffs / limits / access reply, no LLM call",
    "other": "short off-topic reply, no LLM call",
}


def load(name):
    with open(DATA / f"{name}.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def normalize(text):
    """Same normalization for every model: Unicode NFKC, ё->е, collapse spaces. Case is kept:
    the MiniLM SentencePiece tokenizer is case-sensitive, TF-IDF lower-cases in the vectorizer."""
    t = unicodedata.normalize("NFKC", text).replace("ё", "е").replace("Ё", "Е")
    return re.sub(r"\s+", " ", t).strip()


def scores(y_true, y_pred):
    y_true = [L2I[y] if isinstance(y, str) else y for y in y_true]
    y_pred = [L2I[y] if isinstance(y, str) else y for y in y_pred]
    labels = list(range(len(LABELS)))
    p, r, f, s = precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0)
    mp, mr, mf, _ = precision_recall_fscore_support(y_true, y_pred, labels=labels, average="macro", zero_division=0)
    _, _, wf, _ = precision_recall_fscore_support(y_true, y_pred, labels=labels, average="weighted", zero_division=0)
    return {
        "n": len(y_true),
        "accuracy": accuracy_score(y_true, y_pred),
        "macro_precision": mp, "macro_recall": mr, "macro_f1": mf, "weighted_f1": wf,
        "per_class": {LABELS[i]: {"precision": p[i], "recall": r[i], "f1": f[i], "support": int(s[i])} for i in labels},
        "confusion": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
    }


def group_bootstrap(rows, y_pred, n_boot=2000, seed=13):
    """95% CI of accuracy and macro-F1, resampling whole frames (groups), not single messages."""
    rng = np.random.default_rng(seed)
    groups = sorted({r["group"] for r in rows})
    idx = {g: [i for i, r in enumerate(rows) if r["group"] == g] for g in groups}
    y_true = np.array([L2I[r["label"]] for r in rows])
    y_pred = np.array([L2I[y] if isinstance(y, str) else y for y in y_pred])
    acc, f1 = [], []
    for _ in range(n_boot):
        pick = rng.choice(len(groups), size=len(groups), replace=True)
        ii = [i for g in pick for i in idx[groups[g]]]
        acc.append(accuracy_score(y_true[ii], y_pred[ii]))
        f1.append(precision_recall_fscore_support(y_true[ii], y_pred[ii], labels=list(range(len(LABELS))),
                                                  average="macro", zero_division=0)[2])
    q = lambda a: [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))]
    return {"accuracy_ci95": q(acc), "macro_f1_ci95": q(f1)}


def dump(obj, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=float), encoding="utf-8")


def paired_bootstrap(rows, pred_a, pred_b, n_boot=2000, seed=13):
    """95% CI of macro-F1(a) - macro-F1(b) on the same messages, resampling whole frames."""
    rng = np.random.default_rng(seed)
    groups = sorted({r["group"] for r in rows})
    idx = {g: [i for i, r in enumerate(rows) if r["group"] == g] for g in groups}
    y = np.array([L2I[r["label"]] for r in rows])
    a = np.array([L2I[x] for x in pred_a]); b = np.array([L2I[x] for x in pred_b])
    f = lambda yt, yp: precision_recall_fscore_support(yt, yp, labels=list(range(len(LABELS))),
                                                       average="macro", zero_division=0)[2]
    d = []
    for _ in range(n_boot):
        pick = rng.choice(len(groups), size=len(groups), replace=True)
        ii = [i for g in pick for i in idx[groups[g]]]
        d.append(f(y[ii], a[ii]) - f(y[ii], b[ii]))
    d = np.array(d)
    return {"diff": float(f(y, a) - f(y, b)), "ci95": [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))],
            "share_above_0": float((d > 0).mean())}
