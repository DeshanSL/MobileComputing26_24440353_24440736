#!/usr/bin/env python3
"""Generate the E2 trace asset: 40 forwardable messages from the labelled dataset with Poisson arrival offsets
(mean gap 20 s, seed 26, first message at 5 s). Output: mobile_app/app/src/exp/assets/trace.jsonl (bundled in the
debug and profile builds only). Re-run only if the trace design changes: the asset must stay identical across variants."""
import json, random
from pathlib import Path
root = Path(__file__).resolve().parents[2]
rows = [json.loads(l) for l in (root / "experiments/data/sms_synthetic.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
pool = [r for r in rows if not r["ambiguous"] and r["labels"]["should_reach_server"]]
rng = random.Random(26); pick = rng.sample(pool, 40); t = 5.0; out = []
for r in pick:
    out.append({"offset_s": round(t, 1), "sender": r["sender"], "body": r["body"], "id": r["id"]}); t += rng.expovariate(1 / 20)
dest = root / "mobile_app/app/src/exp/assets/trace.jsonl"; dest.parent.mkdir(parents=True, exist_ok=True)
dest.write_text("\n".join(json.dumps(o) for o in out) + "\n", encoding="utf-8", newline="\n"); print("wrote", dest)
