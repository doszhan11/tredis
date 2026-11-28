# Dataset card: TREDIS intent messages

## What it is
Short messages a student could send to the TREDIS AI assistant in Telegram, each labeled with one of
7 intents. The label decides which part of the bot answers.

| label | definition | bot route |
|---|---|---|
| lesson | general question about a concept or the course (Sweep, MSS, OB, FVG, stop, fibo…) | lesson search + Haiku |
| explain | question about a specific alert/signal the user received ("this signal", "the last alert") | alert JSON → text |
| advice | asks what to do in a live trade or where price will go (buy/sell/hold, lot size, prediction) | refusal, education only |
| setup | change which alerts the bot sends: market, timeframes, direction, event type, on/off | slot filling → settings |
| pine | write, fix or convert Pine Script code | Sonnet Pine writer |
| account | payment, tariffs, limits, access to the indicator or site, the bot not working | fixed replies |
| other | greetings, thanks, unrelated requests | short reply |

Boundary rules used when labeling:
- "What is TP2?" is **lesson**; "What is TP2 in the last signal?" is **explain**.
- "Gold made a sweep, should I enter?" is **advice**; "What does a sweep on gold look like?" is **lesson**.
- "Stop sending me BTC signals" is **setup**; "Cancel my subscription" is **account**.
- "Make an alert for gold sweep 60 mss 3" is **setup**; "Write a Pine alert when price crosses 2400" is **pine**.

## Source and collection
- **Not real user logs.** The bot stores message text only with the user's consent (`consent_ai_log`), and
  no such logs were used. All messages were written for this project (LLM-assisted drafting from the
  course glossary, the bot's commands and the alert format) and labeled by intent.
- `frames.py`: 280 frames (ways of asking), 39–42 per label, in Kazakh, Russian, English and mixed.
  Slots ({market}, {timeframe}, {concept}, {pine task}…) are filled 4 times per frame (3 noise copies
  for frames without slots), giving 950 messages.
- Noise added with fixed seed 13: lower-casing (35%), dropped final punctuation (35%), one swapped-letter
  typo (15%), a greeting prefix (12%), a "pls/рахмет/🙏" suffix (12%).
- `challenge.py`: 70 free-form messages (10 per label) written separately from the frames, longer and messier.
  Used only for the final score.
- October setup set: the 68 alert-setup sentences written for the rule-based parser (`../nlp_data.py`),
  used only to check that setup messages are routed to **setup**.

## Splits (by frame, inside each label, seed 13)

| split | messages | frames | lesson | explain | advice | setup | pine | account | other |
|---|---|---|---|---|---|---|---|---|---|
| train | 672 | 196 | 115 | 95 | 105 | 105 | 94 | 82 | 76 |
| val | 140 | 42 | 19 | 21 | 23 | 24 | 19 | 17 | 17 |
| test | 138 | 42 | 23 | 20 | 22 | 20 | 19 | 16 | 18 |
| challenge | 70 | 70 | 10 each | | | | | | |

Languages (train / val / test / challenge): en 207/49/39/21, ru 220/47/44/21, kk 222/38/38/21, mixed 23/6/17/7.
Mean length: 6.8 words (13 tokens) in train/val/test, 10.9 words (18 tokens) in the challenge set.

## Leakage checks (`data/stats.json`)
- One frame's messages never appear in two splits (asserted in `build_dataset.py`).
- Exact duplicates across splits: 0.
- Near duplicates: highest character-3-gram Jaccard similarity of any test message to any train
  message is 0.647 (mean of per-message maxima 0.218); 0 test messages above 0.8. Challenge set: max 0.375.

## Known limits
- Written, not collected: real students may phrase things differently, mix languages more and send
  longer messages. The challenge set is a partial check of this, not a replacement for real logs.
- Variants of one frame are near duplicates, so the effective test size is closer to 42 frames than
  138 messages. Confidence intervals in `results/metrics.json` resample whole frames.
- One annotator (labels follow the rules above); inter-annotator agreement was not measured.
