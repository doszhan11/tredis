# Intent routing for the TREDIS AI assistant

Today the Telegram bot sends every free-text message to lesson Q&A; only `/pine` and `/setup` reach other
handlers. This folder trains and evaluates a classifier that reads one message (Kazakh, Russian, English or
mixed) and picks one of 7 intents, so the bot can route it.

| intent | route in the bot |
|---|---|
| lesson | lesson search + Claude Haiku |
| explain | alert JSON → text explanation |
| advice | polite refusal (education only, no trade calls) |
| setup | slot filling → save alert settings |
| pine | Pine Script writer (Claude Sonnet) |
| account | tariffs / limits / access reply |
| other | short off-topic reply |

## Results (held-out test: 138 messages from 42 unseen frames)

| system | val macro-F1 | test acc | test macro-F1 [95% CI] | challenge macro-F1 (70 free-form) |
|---|---|---|---|---|
| B0 current routing (all → lesson) | 0.034 | 0.167 | 0.041 [0.015, 0.065] | 0.036 |
| B1 TF-IDF char 2–5 + LR | 0.800 | 0.746 | 0.742 [0.578, 0.846] | 0.707 |
| B2 frozen MiniLM + LR | 0.948 | 0.848 | 0.841 [0.727, 0.914] | 0.728 |
| **fine-tuned MiniLM, seed 7 (chosen on val)** | 0.970 | 0.920 | **0.922 [0.823, 0.985]** | 0.814 |
| fine-tuned MiniLM, 3 seeds mean ± sd | 0.961 ± 0.010 | 0.918 ± 0.018 | 0.917 ± 0.018 | 0.842 ± 0.032 |

- Paired bootstrap over frames, fine-tuned − TF-IDF macro-F1: test +0.18 [+0.06, +0.34]; challenge +0.11 [−0.02, +0.25].
- Advice recall (the safety class): 0.77 on test, 0.90 on challenge. Our target was 0.90 on test: **not met**.
- October alert-setup sentences routed to setup: 65 of 68.
- Latency on a 2-core CPU, one message with tokenization: 12.9 ms mean, 15.8 ms p95.
- Everything is in `results/metrics.json`; errors in `results/errors.md`; plots in `results/*.png`.

## Data
See [DATASET_CARD.md](DATASET_CARD.md). In short: 280 frames written for this project (not real user logs),
filled into 950 messages, split 70/15/15 **by frame** so near-duplicates never cross splits; plus a 70-message
free-form challenge set and the 68 October setup sentences, used only for final scoring.

## Model
`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (Apache-2.0): 12 Transformer layers, hidden 384,
12 heads, SentencePiece vocabulary of 250k. Masked mean pooling → dropout 0.1 → linear 384 → 7 → softmax,
cross-entropy loss. The word-embedding matrix (96.0M parameters) is frozen; 21.6M of 117.7M parameters train.

Training (`configs/minilm.json`): AdamW (weight decay 0.01), encoder LR 1e-4 (chosen on val from
2e-5 / 5e-5 / 1e-4), head LR 1e-3, 10% linear warm-up then linear decay, batch 16, up to 12 epochs, early
stopping with patience 3 on val macro-F1, gradient clipping 1.0, max length 64 (no message is truncated).
Seeds 13, 42, 7; the reported checkpoint is the seed with the best validation macro-F1.

## Reproduce (Python 3.13, CPU; about 25 minutes on 2 cores)

```bash
cd nlp/intent
pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
python build_dataset.py                          # data/*.jsonl, data/stats.json
python train_minilm.py --sweep-lr 2e-5 5e-5 1e-4 # validation-only LR search -> results/sweep
python train_minilm.py                           # 3 seeds -> results/runs, checkpoints/
python baselines.py                              # B0, B1, B2 -> results/runs
python evaluate.py                               # results/metrics.json, errors.md, plots
python predict.py "Алтынға свип 60 минут, мсс 3 минут, тек лонг"   # demo; no argument = interactive
```

The base model downloads from Hugging Face on first use. To use a local copy, set `MINILM_DIR=/path/to/model`.
Checkpoints (`checkpoints/minilm_seed*.pt`, 87 MB each, fine-tuned weights only) are not in git;
`train_minilm.py` rebuilds them. Logs of the reported runs are in `results/logs/`.

## Files

| file | what it does |
|---|---|
| `frames.py`, `challenge.py` | message frames per intent, free-form challenge set |
| `build_dataset.py` | fills frames, adds noise, splits by frame, checks leakage |
| `common.py` | normalization, metrics, frame-level bootstrap |
| `model.py` | MiniLM + mean pooling + linear head; checkpoint loading |
| `train_minilm.py` | LR search and training with early stopping, latency measurement |
| `baselines.py` | current routing, TF-IDF + LR, frozen MiniLM + LR |
| `evaluate.py` | scores every system on val/test/challenge/October sets, plots, error list |
| `predict.py` | live demo: tokens, ids, mask, probabilities, route |
| `../eval_components.py` | re-runs the slot-filling and alert-to-text checks |

## Limitations
Written data, one annotator, small test set (wide intervals), lower scores on free-form text, advice recall
below target, confident errors. Next: consented real messages, advice counter-examples that mention a signal,
calibration with a clarifying question below a threshold, and a labeled set for lesson retrieval.
