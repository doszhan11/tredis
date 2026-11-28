# -*- coding: utf-8 -*-
"""Score every system from its saved predictions and draw the plots.

    python evaluate.py   -> results/metrics.json, results/errors.md, results/*.png
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt   # noqa: E402
import numpy as np                # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from common import DATA, LABELS, RESULTS, dump, group_bootstrap, paired_bootstrap, scores   # noqa: E402

RUNS = RESULTS / "runs"
SEEDS = [13, 42, 7]
INK, GRID, MUTED = "#1f2937", "#e5e7eb", "#6b7280"
C_BASE, C_TFIDF, C_FROZEN, C_MODEL = "#9ca3af", "#f59e0b", "#60a5fa", "#2563eb"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "axes.edgecolor": "#cbd5e1",
                     "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
                     "axes.axisbelow": True, "figure.dpi": 160})


def preds(name, split):
    return json.loads((RUNS / name / f"preds_{split}.json").read_text())


def run_info(name):
    return json.loads((RUNS / name / "run.json").read_text())


def score_split(rows):
    s = scores([r["label"] for r in rows], [r["pred"] for r in rows])
    s.update(group_bootstrap(rows, [r["pred"] for r in rows]))
    return s


def by_lang(rows):
    out = defaultdict(lambda: [0, 0])
    for r in rows:
        out[r["lang"]][0] += r["pred"] == r["label"]
        out[r["lang"]][1] += 1
    return {k: {"accuracy": v[0] / v[1], "n": v[1]} for k, v in sorted(out.items())}


def main():
    systems = ["current_routing", "tfidf_lr", "frozen_minilm_lr"] + [f"minilm_seed{s}" for s in SEEDS]
    val_f1 = {s: max(h["val_macro_f1"] for h in run_info(f"minilm_seed{s}")["history"]) for s in SEEDS}
    selected_seed = max(SEEDS, key=lambda s: (val_f1[s], -s))
    selected = f"minilm_seed{selected_seed}"

    M = {"selected_model": selected, "selection_rule": "highest best-epoch validation macro-F1 among seeds",
         "val_macro_f1_by_seed": val_f1, "systems": {}}
    for name in systems:
        M["systems"][name] = {
            "val": scores([r["label"] for r in preds(name, "val")], [r["pred"] for r in preds(name, "val")]),
            "test": score_split(preds(name, "test")),
            "test_by_lang": by_lang(preds(name, "test")),
            "challenge": score_split(preds(name, "challenge")),
            "challenge_by_lang": by_lang(preds(name, "challenge")),
            "oct_setup_recall": float(np.mean([r["pred"] == "setup" for r in preds(name, "oct_setup")])),
        }
    agg = {}
    for split in ("test", "challenge"):
        for k in ("accuracy", "macro_f1"):
            v = [M["systems"][f"minilm_seed{s}"][split][k] for s in SEEDS]
            agg[f"{split}_{k}"] = {"mean": float(np.mean(v)), "std": float(np.std(v, ddof=1)), "values": v}
    v = [M["systems"][f"minilm_seed{s}"]["oct_setup_recall"] for s in SEEDS]
    agg["oct_setup_recall"] = {"mean": float(np.mean(v)), "std": float(np.std(v, ddof=1)), "values": v}
    M["minilm_seeds"] = agg
    ri = run_info(selected)
    M["selected_run"] = {k: ri[k] for k in ("seed", "best_epoch", "train_seconds", "params_total",
                                            "params_trainable", "latency_ms", "peak_rss_mb")}
    M["paired"] = {}
    for other in ("tfidf_lr", "frozen_minilm_lr"):
        for split in ("test", "challenge"):
            a, b = preds(selected, split), preds(other, split)
            M["paired"][f"{selected}_vs_{other}_{split}"] = paired_bootstrap(a, [r["pred"] for r in a],
                                                                             [r["pred"] for r in b])
    M["tfidf"] = run_info("tfidf_lr")["selected"] | {"vocab_size": run_info("tfidf_lr")["vocab_size"],
                                                     "latency_ms_mean": run_info("tfidf_lr")["latency_ms_mean"]}
    M["frozen"] = run_info("frozen_minilm_lr")["selected"]
    dump(M, RESULTS / "metrics.json")

    plot_distribution()
    plot_curves(selected_seed)
    plot_confusion(preds(selected, "test"), "confusion_minilm_test.png", f"Fine-tuned MiniLM (seed {selected_seed}) · test")
    plot_confusion(preds("tfidf_lr", "test"), "confusion_tfidf_test.png", "TF-IDF + LR · test")
    plot_confusion(preds(selected, "challenge"), "confusion_minilm_challenge.png",
                   f"Fine-tuned MiniLM (seed {selected_seed}) · challenge set")
    plot_per_class(M, selected)
    plot_lang(M, selected)
    plot_sweep()
    write_errors(selected)
    print(json.dumps({k: {s: round(M["systems"][k][s]["macro_f1"], 4) for s in ("val", "test", "challenge")}
                      for k in systems}, indent=1))
    print("selected", selected, json.dumps(agg, indent=1))


def plot_distribution():
    st = json.loads((DATA / "stats.json").read_text())
    fig, ax = plt.subplots(figsize=(8, 3.6))
    x = np.arange(len(LABELS))
    bottom = np.zeros(len(LABELS))
    for split, col in (("train", "#2563eb"), ("val", "#93c5fd"), ("test", "#f59e0b")):
        v = np.array([st["labels"][split][l] for l in LABELS])
        ax.bar(x, v, bottom=bottom, color=col, label=f"{split} ({st['sizes'][split]})", width=0.65)
        bottom += v
    for i, b in enumerate(bottom):
        ax.text(i, b + 3, int(b), ha="center", color=INK, fontsize=10)
    ax.set_xticks(x, LABELS)
    ax.set_ylabel("messages")
    ax.legend(frameon=False, ncol=3, loc="upper right")
    ax.set_ylim(0, bottom.max() * 1.18)
    fig.tight_layout()
    fig.savefig(RESULTS / "class_distribution.png")
    plt.close(fig)


def plot_curves(selected_seed):
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.9))
    cols = {13: "#2563eb", 42: "#16a34a", 7: "#9333ea"}
    for s in SEEDS:
        h = run_info(f"minilm_seed{s}")["history"]
        ep = [x["epoch"] for x in h]
        axes[0].plot(ep, [x["train_loss"] for x in h], "-", color=cols[s], lw=1.8, label=f"train · seed {s}")
        axes[0].plot(ep, [x["val_loss"] for x in h], "--", color=cols[s], lw=1.8, label=f"val · seed {s}")
        axes[1].plot(ep, [x["val_macro_f1"] for x in h], "-o", color=cols[s], ms=3.5, lw=1.8, label=f"seed {s}")
        b = run_info(f"minilm_seed{s}")["best_epoch"]
        axes[1].scatter([b], [h[b - 1]["val_macro_f1"]], s=90, facecolors="none", edgecolors=cols[s], lw=2, zorder=5)
    axes[0].set_title("Cross-entropy loss per epoch", color=INK, fontsize=12)
    axes[0].set_xlabel("epoch"); axes[0].set_ylabel("loss")
    axes[0].legend(frameon=False, fontsize=8.5, ncol=2)
    axes[1].set_title("Validation macro-F1 (circle = selected epoch)", color=INK, fontsize=12)
    axes[1].set_xlabel("epoch"); axes[1].set_ylabel("macro-F1")
    axes[1].legend(frameon=False, fontsize=9, loc="lower right")
    fig.tight_layout()
    fig.savefig(RESULTS / "learning_curves.png")
    plt.close(fig)

    st = run_info(f"minilm_seed{selected_seed}")["step_loss"]
    k = 10
    sm = np.convolve(st, np.ones(k) / k, mode="valid")
    fig, ax = plt.subplots(figsize=(8, 3.2))
    ax.plot(st, color="#bfdbfe", lw=1, label="per step")
    ax.plot(np.arange(k - 1, len(st)), sm, color="#2563eb", lw=2, label=f"moving average ({k} steps)")
    ax.set_xlabel("optimizer step (batch of 16)"); ax.set_ylabel("train loss")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(RESULTS / "step_loss.png")
    plt.close(fig)


def plot_confusion(rows, fname, title):
    cm = np.array(scores([r["label"] for r in rows], [r["pred"] for r in rows])["confusion"])
    fig, ax = plt.subplots(figsize=(5.6, 4.8))
    ax.grid(False)
    norm = cm / cm.sum(1, keepdims=True).clip(min=1)
    ax.imshow(norm, cmap="Blues", vmin=0, vmax=1)
    for i in range(len(LABELS)):
        for j in range(len(LABELS)):
            if cm[i, j]:
                ax.text(j, i, cm[i, j], ha="center", va="center", fontsize=10,
                        color="white" if norm[i, j] > 0.55 else INK)
    ax.set_xticks(range(len(LABELS)), LABELS, rotation=35, ha="right")
    ax.set_yticks(range(len(LABELS)), LABELS)
    ax.set_xlabel("predicted"); ax.set_ylabel("true")
    ax.set_title(title, color=INK, fontsize=11)
    for s in ax.spines.values():
        s.set_visible(False)
    fig.tight_layout()
    fig.savefig(RESULTS / fname)
    plt.close(fig)


def plot_per_class(M, selected):
    fig, ax = plt.subplots(figsize=(8.5, 3.6))
    x = np.arange(len(LABELS)); w = 0.38
    t = [M["systems"]["tfidf_lr"]["test"]["per_class"][l]["f1"] for l in LABELS]
    m = [M["systems"][selected]["test"]["per_class"][l]["f1"] for l in LABELS]
    ax.bar(x - w / 2, t, w, color=C_TFIDF, label="TF-IDF + LR")
    ax.bar(x + w / 2, m, w, color=C_MODEL, label="fine-tuned MiniLM")
    for i in range(len(LABELS)):
        ax.text(i - w / 2, t[i] + 0.015, f"{t[i]:.2f}", ha="center", fontsize=8.5, color=MUTED)
        ax.text(i + w / 2, m[i] + 0.015, f"{m[i]:.2f}", ha="center", fontsize=8.5, color=INK)
    ax.set_xticks(x, LABELS); ax.set_ylim(0, 1.12); ax.set_ylabel("F1 (test)")
    ax.legend(frameon=False, ncol=2, loc="upper center", bbox_to_anchor=(0.5, 1.13))
    fig.tight_layout()
    fig.savefig(RESULTS / "per_class_f1.png")
    plt.close(fig)


def plot_lang(M, selected):
    langs = ["en", "ru", "kk", "mix"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4), sharey=True)
    for ax, split in zip(axes, ("test", "challenge")):
        x = np.arange(len(langs)); w = 0.38
        t = [M["systems"]["tfidf_lr"][f"{split}_by_lang"][l]["accuracy"] for l in langs]
        m = [M["systems"][selected][f"{split}_by_lang"][l]["accuracy"] for l in langs]
        n = [M["systems"][selected][f"{split}_by_lang"][l]["n"] for l in langs]
        ax.bar(x - w / 2, t, w, color=C_TFIDF, label="TF-IDF + LR")
        ax.bar(x + w / 2, m, w, color=C_MODEL, label="fine-tuned MiniLM")
        for i in range(len(langs)):
            ax.text(i + w / 2, m[i] + 0.015, f"{m[i]:.2f}", ha="center", fontsize=9, color=INK)
            ax.text(i - w / 2, t[i] + 0.015, f"{t[i]:.2f}", ha="center", fontsize=9, color=MUTED)
        ax.set_xticks(x, [f"{l}\nn={k}" for l, k in zip(langs, n)])
        ax.set_title(split, color=INK, fontsize=12)
        ax.set_ylim(0, 1.15)
    axes[0].set_ylabel("accuracy")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, frameon=False, ncol=2, loc="upper center", bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(RESULTS / "accuracy_by_language.png")
    plt.close(fig)


def plot_sweep():
    files = sorted((RESULTS / "sweep").glob("lr*_seed13.json"), key=lambda f: json.loads(f.read_text())["lr"])
    if not files:
        return
    fig, ax = plt.subplots(figsize=(6.5, 3.4))
    for f, col in zip(files, ("#93c5fd", "#2563eb", "#1e3a8a")):
        r = json.loads(f.read_text())
        h = r["history"]
        ax.plot([x["epoch"] for x in h], [x["val_macro_f1"] for x in h], "-o", ms=3, color=col,
                label=f"lr {r['lr']:g} · best {r['best_val_macro_f1']:.3f}")
    ax.set_xlabel("epoch"); ax.set_ylabel("val macro-F1"); ax.legend(frameon=False, fontsize=9)
    ax.set_title("Learning-rate search (seed 13, validation only)", color=INK, fontsize=11)
    fig.tight_layout()
    fig.savefig(RESULTS / "lr_search.png")
    plt.close(fig)


def write_errors(selected):
    lines = [f"# Error analysis · {selected}", ""]
    for split in ("test", "challenge"):
        rows = preds(selected, split)
        wrong = [r for r in rows if r["pred"] != r["label"]]
        lines += [f"## {split}: {len(wrong)} errors of {len(rows)}", "",
                  "| true | predicted | conf | lang | text |", "|---|---|---|---|---|"]
        for r in sorted(wrong, key=lambda r: -r["conf"]):
            lines.append(f"| {r['label']} | {r['pred']} | {r['conf']:.2f} | {r['lang']} | {r['text']} |")
        right = sorted([r for r in rows if r["pred"] == r["label"]], key=lambda r: r["conf"])
        lines += ["", f"### {split}: lowest-confidence correct predictions", "",
                  "| label | conf | lang | text |", "|---|---|---|---|"]
        for r in right[:8]:
            lines.append(f"| {r['label']} | {r['conf']:.2f} | {r['lang']} | {r['text']} |")
        lines.append("")
    oct_rows = preds(selected, "oct_setup")
    miss = [r for r in oct_rows if r["pred"] != "setup"]
    lines += [f"## October alert-setup sentences: {len(oct_rows) - len(miss)}/{len(oct_rows)} routed to setup", ""]
    for r in miss:
        lines.append(f"- {r['pred']} ({r['conf']:.2f}): {r['text']}")
    (RESULTS / "errors.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
