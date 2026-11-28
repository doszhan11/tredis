# -*- coding: utf-8 -*-
"""Build the TREDIS intent dataset from frames.py and split it by frame.

    python build_dataset.py          -> data/train.jsonl, data/val.jsonl, data/test.jsonl,
                                        data/challenge.jsonl, data/stats.json
"""
import json
import random
import re
import string
from collections import Counter, defaultdict
from pathlib import Path

from frames import FRAMES, SLOTS
from challenge import CHALLENGE

SEED = 13
VARIANTS = 4                 # fills per frame with slots
NOISE_VARIANTS = 3           # copies per frame without slots
SPLIT = (0.70, 0.15, 0.15)   # by frame, inside each label
OUT = Path(__file__).parent / "data"
LABELS = ["lesson", "explain", "advice", "setup", "pine", "account", "other"]

PREFIX = {"en": ["hi, ", "hey ", "pls "], "ru": ["привет, ", "слушай, ", "подскажи, "],
          "kk": ["сәлем, ", "ағай, ", "айтшы, "], "mix": ["салем, ", "hi, "]}
SUFFIX = {"en": [" pls", " thanks", " 🙏"], "ru": [" пж", " спасибо", " 🙏"], "kk": [" өтінем", " рахмет", " 🙏"],
          "mix": [" pls", " рахмет"]}


def slot_lang(lang, rnd):
    return SLOTS[rnd.choice(["ru", "kk", "en"])] if lang == "mix" else SLOTS[lang]


def fill(tpl, lang, rnd):
    s = slot_lang(lang, rnd)
    used = {}

    def pick(name):
        base = name.rstrip("2")
        pool = s.get(base) or SLOTS["ru"].get(base)
        choice = rnd.choice(pool)
        if name.endswith("2"):
            while choice == used.get(base) and len(pool) > 1:
                choice = rnd.choice(pool)
        used.setdefault(base, choice)
        return choice

    return re.sub(r"\{(\w+)\}", lambda m: pick(m.group(1)), tpl)


def typo(text, rnd):
    words = text.split()
    idx = [i for i, w in enumerate(words) if len(w) > 4 and w.isalpha()]
    if not idx:
        return text
    i = rnd.choice(idx)
    w = words[i]
    j = rnd.randrange(len(w) - 1)
    words[i] = w[:j] + w[j + 1] + w[j] + w[j + 2:]
    return " ".join(words)


def noisy(text, lang, rnd):
    if rnd.random() < 0.35:
        text = text.lower()
    if rnd.random() < 0.35:
        text = text.rstrip("?.!")
    if rnd.random() < 0.15:
        text = typo(text, rnd)
    if rnd.random() < 0.12:
        text = rnd.choice(PREFIX[lang]) + text[0].lower() + text[1:]
    if rnd.random() < 0.12:
        text = text + rnd.choice(SUFFIX[lang])
    return text


def build():
    rnd = random.Random(SEED)
    rows = []
    for label, frames in FRAMES.items():
        for k, (lang, tpl) in enumerate(frames):
            group = f"{label}-{k:02d}"
            n = VARIANTS if "{" in tpl else NOISE_VARIANTS
            seen = set()
            for _ in range(n * 3):
                if len(seen) >= n:
                    break
                text = noisy(fill(tpl, lang, rnd), lang, rnd)
                key = text.lower().strip(string.punctuation + " ")
                if key in seen:
                    continue
                seen.add(key)
                rows.append({"text": text, "label": label, "lang": lang, "group": group})
    return rows


def split(rows):
    rnd = random.Random(SEED)
    by_label = defaultdict(list)
    for g in sorted({(r["label"], r["group"]) for r in rows}):
        by_label[g[0]].append(g[1])
    assign = {}
    for label, groups in by_label.items():
        rnd.shuffle(groups)
        n = len(groups)
        n_test, n_val = round(n * SPLIT[2]), round(n * SPLIT[1])
        for i, g in enumerate(groups):
            assign[g] = "test" if i < n_test else "val" if i < n_test + n_val else "train"
    out = defaultdict(list)
    for r in rows:
        out[assign[r["group"]]].append(r)
    return out


def grams(text, n=3):
    t = re.sub(r"\s+", " ", text.lower())
    return {t[i:i + n] for i in range(max(1, len(t) - n + 1))}


def max_overlap(a_rows, b_rows):
    """For each row in a: highest char-3gram Jaccard with any row in b."""
    bg = [grams(r["text"]) for r in b_rows]
    res = []
    for r in a_rows:
        g = grams(r["text"])
        res.append(max(len(g & h) / len(g | h) for h in bg))
    return res


def main():
    OUT.mkdir(exist_ok=True)
    parts = split(build())
    parts["challenge"] = [{"text": t, "label": l, "lang": g, "group": f"ch-{i:02d}"}
                          for i, (l, g, t) in enumerate(CHALLENGE)]
    for name in ("train", "val", "test", "challenge"):
        with open(OUT / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for r in parts[name]:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    groups = {k: {r["group"] for r in v} for k, v in parts.items()}
    assert not (groups["train"] & groups["test"]) and not (groups["train"] & groups["val"]) \
        and not (groups["val"] & groups["test"])
    leak = {}
    for name in ("val", "test", "challenge"):
        ov = max_overlap(parts[name], parts["train"])
        leak[name] = {"max_jaccard": round(max(ov), 3), "mean_max_jaccard": round(sum(ov) / len(ov), 3),
                      "n_above_0.8": sum(o > 0.8 for o in ov)}
    stats = {
        "seed": SEED,
        "sizes": {k: len(v) for k, v in parts.items()},
        "frames": {k: len(v) for k, v in groups.items()},
        "labels": {k: dict(sorted(Counter(r["label"] for r in v).items(), key=lambda x: LABELS.index(x[0])))
                   for k, v in parts.items()},
        "langs": {k: dict(Counter(r["lang"] for r in v)) for k, v in parts.items()},
        "exact_duplicates_across_splits": len({r["text"].lower() for r in parts["train"]} &
                                              {r["text"].lower() for r in parts["test"] + parts["val"]}),
        "near_duplicate_check": leak,
        "words_per_message": {k: round(sum(len(r["text"].split()) for r in v) / len(v), 1) for k, v in parts.items()},
    }
    (OUT / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
