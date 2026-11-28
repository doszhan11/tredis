# Defense Q&A: short answers every team member should know

**What is the task? How are inputs and targets represented?**
Single-label classification of one Telegram message into 7 intents. Input: the message text, normalized, then
SentencePiece token IDs plus an attention mask. Target: an integer 0–6 (lesson, explain, advice, setup, pine,
account, other); the loss compares the 7 logits with it through cross-entropy.

**How was the dataset collected, labeled, cleaned, split?**
Written for the project (LLM-assisted drafting, not real logs) as 280 frames, each filled 4 times with markets,
timeframes, concepts plus noise (lower case, typos, greetings): 950 messages. Labels follow the boundary rules in
DATASET_CARD.md. Split 70/15/15 by frame inside each label: 672 / 140 / 138 messages, 196 / 42 / 42 frames.

**How did you prevent leakage?**
Fills of one frame are near copies, so whole frames go to one split (asserted in code). 0 exact duplicates
across splits; the most similar test message to any training message has char-3-gram Jaccard 0.647, none above
0.8. Model and hyper-parameters were chosen on validation; test, challenge and October sets were scored once.

**What does the tokenizer do? Token IDs, padding, truncation, attention mask?**
SentencePiece (XLM-R vocabulary, 250,002 pieces), case-sensitive; splits words into subwords (алсам → ▁ал + сам),
adds `<s>` and `</s>`. Each piece maps to an ID. A batch is padded to its longest message with the pad ID; the
attention mask is 1 for real tokens and 0 for padding, so attention and mean pooling ignore padding. Max length
64 truncates nothing: the longest message is 29 tokens.

**Explain the architecture.**
Embeddings (word, frozen; position; LayerNorm) → 12 Transformer layers (12-head self-attention, feed-forward
384→1536→384, GELU, residual + LayerNorm) → mean of token vectors where mask = 1 → dropout 0.1 → linear 384→7 →
softmax. 117.7M parameters, 21.6M trainable.

**Why this architecture instead of a simpler baseline?**
TF-IDF works on surface strings, so it fails on paraphrases and other languages (English test accuracy 0.56).
A pretrained multilingual encoder already maps similar meanings close together; fine-tuning adapts it to our 7
intents. We measured both: 0.742 vs 0.922 test macro-F1, paired difference +0.18 [+0.06, +0.34].

**Which loss and optimizer, and why?**
Cross-entropy: the standard loss for single-label classification, it is the negative log-probability of the
correct intent. AdamW: adaptive per-parameter steps with decoupled weight decay, the usual choice for fine-tuning
Transformers. LR 1e-4 for the encoder (chosen on val), 1e-3 for the new head, warm-up then linear decay.

**What do the learning curves show? How do you spot over/underfitting?**
Train loss falls to near 0 by epoch 3 and train F1 reaches 1.0, so no underfitting. Validation loss stops
improving at 0.09–0.26 while train loss keeps falling: mild overfitting. Early stopping (patience 3 on val
macro-F1) keeps epoch 4–6. Underfitting would show as both losses staying high.

**Precision vs recall vs F1?**
Precision: of messages predicted as a class, how many are right. Recall: of messages truly in a class, how many
were found. F1: their harmonic mean. For advice, recall matters most: a missed advice message is answered
instead of refused. Our advice precision is 1.00 and recall 0.77.

**Why macro/micro/weighted F1? What does the confusion matrix reveal?**
Macro-F1 averages classes equally, so a weak class is visible; micro-F1 equals accuracy for single-label tasks;
weighted F1 weights by class size. The confusion matrix shows 9 of 11 test errors in two cells:
advice → explain (5) and explain → setup (4).

**Which checkpoint was selected, and how was the test set kept out?**
For each seed, the epoch with the best validation macro-F1 (ties: lower val loss); across seeds, the seed with the
best validation macro-F1: seed 7, epoch 4, file `checkpoints/minilm_seed7.pt`. The test set is predicted only
after training ends and never feeds back into a choice; seed 42 scores higher on test, and we still report seed 7.

**Training time, hardware, inference latency?**
2-core Xeon CPU, no GPU, PyTorch 2.7.1. About 19 s per epoch (42 steps of 16); 130 s for the selected run with
per-epoch evaluation. Inference 12.9 ms mean, 15.8 ms p95 per message including tokenization. Peak RAM about 1.5 GB.

**Where are the training config, evaluation code and checkpoint defined?**
`configs/minilm.json`; training loop and early stopping in `train_minilm.py`; metrics and bootstrap in
`common.py`; scoring of every split in `evaluate.py` → `results/metrics.json`; checkpoints in `checkpoints/`.

**Give a model failure and how you would investigate it.**
"ертең KBTU-да сабақ бола ма" (will there be class tomorrow?) → advice with confidence 1.00. In training, 11 of
15 messages with "бола ма" and 4 of 5 with "ертең" are advice, so the model learned the phrase, not the intent.
Investigation: find similar phrases per label in train, add counter-examples in other intents, retrain, check
on validation, then rescore once.

**What do your metrics not measure?**
How the bot answers after routing; real student phrasing (data is written); fluency of generated texts; retrieval
quality of lesson search (not measured).
