# -*- coding: utf-8 -*-
"""Fine-tune multilingual MiniLM for intent routing.

    MINILM_DIR=/path/to/paraphrase-multilingual-MiniLM-L12-v2 python train_minilm.py [--seeds 13 42 7]

Model selection uses the validation split only (best val macro-F1, ties -> lower val loss).
The test, challenge and October setup sets are scored once, after training, with the selected epoch.
"""
import argparse
import json
import random
import resource
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn
from transformers import get_linear_schedule_with_warmup

sys.path.insert(0, str(Path(__file__).parent))
from common import L2I, LABELS, RESULTS, ROOT, dump, load, normalize, scores   # noqa: E402
from model import DEFAULT_DIR, IntentModel, tokenizer, trainable_state           # noqa: E402

CKPT = ROOT / "checkpoints"


def oct_setup_rows():
    sys.path.insert(0, str(ROOT.parent))
    import nlp_data
    return [{"text": t, "label": "setup", "lang": "?", "group": f"oct-{i:02d}"}
            for i, (t, _) in enumerate(nlp_data.DEV + nlp_data.TEST)]


def seed_all(seed):
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)


def batches(rows, tok, cfg, shuffle=False, rnd=None):
    order = list(range(len(rows)))
    if shuffle:
        rnd.shuffle(order)
    for i in range(0, len(order), cfg["batch_size"]):
        chunk = [rows[j] for j in order[i:i + cfg["batch_size"]]]
        enc = tok([normalize(r["text"]) for r in chunk], padding=True, truncation=True,
                  max_length=cfg["max_length"], return_tensors="pt")
        y = torch.tensor([L2I[r["label"]] for r in chunk])
        yield enc["input_ids"], enc["attention_mask"], y


@torch.no_grad()
def predict(model, rows, tok, cfg):
    model.eval()
    probs, loss_sum = [], 0.0
    ce = nn.CrossEntropyLoss(reduction="sum")
    for ids, mask, y in batches(rows, tok, cfg):
        logits = model(ids, mask)
        loss_sum += ce(logits, y).item()
        probs.append(torch.softmax(logits, -1))
    p = torch.cat(probs).numpy()
    return p, loss_sum / len(rows)


def run(seed, cfg, model_dir, data, final=True, tag=None):
    seed_all(seed)
    rnd = random.Random(seed)
    tok = tokenizer(model_dir)
    model = IntentModel(model_dir, len(LABELS), cfg["dropout"])
    if cfg["freeze_word_embeddings"]:
        model.encoder.embeddings.word_embeddings.weight.requires_grad = False
    n_total = sum(p.numel() for p in model.parameters())
    n_train = sum(p.numel() for p in model.parameters() if p.requires_grad)

    enc_params = [p for n, p in model.named_parameters() if p.requires_grad and n.startswith("encoder.")]
    head_params = list(model.head.parameters())
    opt = torch.optim.AdamW([{"params": enc_params, "lr": cfg["lr"]},
                             {"params": head_params, "lr": cfg["head_lr"]}], weight_decay=cfg["weight_decay"])
    steps_per_epoch = -(-len(data["train"]) // cfg["batch_size"])
    total = steps_per_epoch * cfg["epochs"]
    sched = get_linear_schedule_with_warmup(opt, int(cfg["warmup_ratio"] * total), total)
    ce = nn.CrossEntropyLoss()

    history, steps, best, bad = [], [], None, 0
    t0 = time.time()
    for epoch in range(1, cfg["epochs"] + 1):
        model.train()
        te, tl, n = time.time(), 0.0, 0
        for ids, mask, y in batches(data["train"], tok, cfg, shuffle=True, rnd=rnd):
            logits = model(ids, mask)
            loss = ce(logits, y)
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(); sched.step()
            tl += loss.item() * len(y); n += len(y)
            steps.append(round(loss.item(), 5))
        p_val, val_loss = predict(model, data["val"], tok, cfg)
        sv = scores([r["label"] for r in data["val"]], p_val.argmax(1).tolist())
        p_tr, train_eval_loss = predict(model, data["train"], tok, cfg)
        st = scores([r["label"] for r in data["train"]], p_tr.argmax(1).tolist())
        h = {"epoch": epoch, "train_loss": tl / n, "train_eval_loss": train_eval_loss, "train_macro_f1": st["macro_f1"],
             "val_loss": val_loss, "val_accuracy": sv["accuracy"], "val_macro_f1": sv["macro_f1"],
             "lr_encoder": sched.get_last_lr()[0], "epoch_seconds": time.time() - te}
        history.append(h)
        print(f"seed {seed} ep {epoch:2d} train {h['train_loss']:.4f} val {val_loss:.4f} "
              f"valF1 {sv['macro_f1']:.4f} valAcc {sv['accuracy']:.4f} ({h['epoch_seconds']:.0f}s)", flush=True)
        key = (sv["macro_f1"], -val_loss)
        if best is None or key > best["key"]:
            best = {"key": key, "epoch": epoch, "state": trainable_state(model)}
            bad = 0
        else:
            bad += 1
            if bad >= cfg["early_stopping_patience"]:
                print(f"early stop after epoch {epoch}", flush=True)
                break
    train_seconds = time.time() - t0

    model.load_state_dict(best["state"], strict=False)
    model.eval()
    if not final:
        r = {"tag": tag, "seed": seed, "lr": cfg["lr"], "best_epoch": best["epoch"], "best_val_macro_f1": best["key"][0],
             "best_val_loss": -best["key"][1], "history": history, "train_seconds": train_seconds}
        dump(r, RESULTS / "sweep" / f"{tag}.json")
        return r
    out = {"seed": seed, "best_epoch": best["epoch"], "train_seconds": train_seconds,
           "params_total": n_total, "params_trainable": n_train, "history": history, "step_loss": steps}
    for split in ("val", "test", "challenge", "oct_setup"):
        p, loss = predict(model, data[split], tok, cfg)
        out[f"{split}_loss"] = loss
        dump([{"text": r["text"], "label": r["label"], "lang": r["lang"], "group": r["group"],
               "pred": LABELS[int(pp.argmax())], "conf": float(pp.max()),
               "probs": {LABELS[i]: round(float(x), 4) for i, x in enumerate(pp)}}
              for r, pp in zip(data[split], p)], RESULTS / "runs" / f"minilm_seed{seed}" / f"preds_{split}.json")

    # latency: one message at a time, as in the bot
    sample = [normalize(r["text"]) for r in data["test"][:100]]
    with torch.no_grad():
        for s in sample[:5]:
            e = tok(s, return_tensors="pt", truncation=True, max_length=cfg["max_length"])
            model(e["input_ids"], e["attention_mask"])
        lat = []
        for s in sample:
            t = time.perf_counter()
            e = tok(s, return_tensors="pt", truncation=True, max_length=cfg["max_length"])
            model(e["input_ids"], e["attention_mask"])
            lat.append((time.perf_counter() - t) * 1000)
    out["latency_ms"] = {"mean": float(np.mean(lat)), "p50": float(np.percentile(lat, 50)),
                         "p95": float(np.percentile(lat, 95)), "n": len(lat)}
    out["peak_rss_mb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    dump(out, RESULTS / "runs" / f"minilm_seed{seed}" / "run.json")
    CKPT.mkdir(exist_ok=True)
    torch.save({"state": best["state"], "labels": LABELS, "config": cfg, "seed": seed, "epoch": best["epoch"]},
               CKPT / f"minilm_seed{seed}.pt")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "configs" / "minilm.json"))
    ap.add_argument("--seeds", type=int, nargs="*")
    ap.add_argument("--sweep-lr", type=float, nargs="*", help="validation-only LR search with the first seed")
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    torch.set_num_threads(max(1, torch.get_num_threads()))
    data = {s: load(s) for s in ("train", "val", "test", "challenge")}
    data["oct_setup"] = oct_setup_rows()
    if a.sweep_lr:
        seed = (a.seeds or cfg["seeds"])[0]
        res = []
        for lr in a.sweep_lr:
            r = run(seed, dict(cfg, lr=lr), DEFAULT_DIR, data, final=False, tag=f"lr{lr:g}_seed{seed}")
            res.append((r["best_val_macro_f1"], -r["best_val_loss"], lr))
            print(f"lr {lr:g}: best val macro-F1 {r['best_val_macro_f1']:.4f} at epoch {r['best_epoch']}", flush=True)
        print("selected lr:", max(res)[2])
        return
    for seed in a.seeds or cfg["seeds"]:
        r = run(seed, cfg, DEFAULT_DIR, data)
        print(f"seed {seed}: best epoch {r['best_epoch']}, {r['train_seconds']:.0f}s, "
              f"trainable {r['params_trainable']:,} of {r['params_total']:,}", flush=True)


if __name__ == "__main__":
    main()
