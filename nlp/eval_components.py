# -*- coding: utf-8 -*-
"""Re-run the checks for the two rule-based components next to the intent model.

    python eval_components.py   -> prints both results, writes intent/results/components.json

1. Slot filling (text -> alert settings): baseline vs improved parser on the 50 held-out sentences.
2. Data-to-text (alert JSON -> text): 200 random valid alerts x 3 languages = 600 texts;
   a text fails if it contains any number that is not in the alert.
"""
import json
import random
from pathlib import Path

import nlp_data as D
from tredis_nlp import SAMPLE, evaluate, explain, faithful, parse_baseline, parse_improved, validate_alert

MARKETS = {"XAUUSD": 2650.0, "XAUEUR": 2450.0, "BTCUSD": 84000.0, "XAGUSD": 31.2, "GBPUSD": 1.27,
           "EURUSD": 1.085, "GER40": 18500.0, "AUDUSD": 0.66, "USDJPY": 157.2, "CADJPY": 110.4}
FIB = (1.618, 2.618, 3.618, 4.618)


def random_alert(rnd):
    sym = rnd.choice(list(MARKETS))
    px = MARKETS[sym] * rnd.uniform(0.95, 1.05)
    dec = 2 if px > 50 else 5
    long_ = rnd.random() < 0.5
    risk = px * rnd.uniform(0.0005, 0.004)
    stop = round(px - risk if long_ else px + risk, dec)
    entry = round(px, dec)
    sgn = 1 if long_ else -1
    a = dict(SAMPLE, symbol=sym, dir="LONG" if long_ else "SHORT", kind=rnd.choice(["Sweep", "Raid"]),
             sweep_tf=rnd.choice(["15", "30", "60", "240"]), mss_tf=rnd.choice(["1", "3", "5", "15"]),
             level=round(stop + sgn * risk * 0.1, dec), stop=stop, entry=entry,
             mss_level=round(entry - sgn * risk * 0.3, dec))
    for k, f in zip(("tp1", "tp2", "tp3", "tp4"), FIB):
        a[k] = round(stop + f * (entry - stop), dec)
    return a


def main():
    out = {}
    for name, p in (("baseline", parse_baseline), ("improved", parse_improved)):
        r, fails = evaluate(p, D.TEST)
        out[f"slot_{name}"] = r
    rnd = random.Random(13)
    alerts = [random_alert(rnd) for _ in range(200)]
    assert all(validate_alert(a) for a in alerts)
    bad = [(a["symbol"], lang) for a in alerts for lang in ("kk", "ru", "en") if not faithful(a, explain(a, lang))]
    out["nlg"] = {"texts": len(alerts) * 3, "unfaithful": len(bad), "examples": bad[:5]}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    dst = Path(__file__).parent / "intent" / "results" / "components.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
