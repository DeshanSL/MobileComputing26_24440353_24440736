#!/usr/bin/env python3
"""E1 resilience experiment: server variants x fault conditions x phone-retry mode, 3 repeats each.

Variants (one change at a time, all from the same code, switched by env vars):
  V0 baseline      LLM_TIMEOUT_MS=0  STRICT_PARSE=0
  V1 +timeout      LLM_TIMEOUT_MS=10000
  V2 +strict parse LLM_TIMEOUT_MS=10000 STRICT_PARSE=1   (failed/unusable LLM answer -> retryable 503 + Retry-After)
Modes: noretry = client sends once (as the baseline); retry3 = MODELLED phone retry: on 5xx/timeout retry up to
3 more times, backoff 1 s x 2^k (the app uses WorkManager 30 s exponential, scaled down so runs stay short).
Usage: python run_e1.py [--repeats 3] [--out ../results/e1] [--variants V0,V1,V2] [--conditions ...]
Then:  python aggregate_e1.py ../results/e1
"""
import argparse, json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAT = "--latency-median-ms 900 --latency-sigma 0.35"
VARIANTS = {"V0": [], "V1": ["LLM_TIMEOUT_MS=10000"], "V2": ["LLM_TIMEOUT_MS=10000", "STRICT_PARSE=1"]}
CONDITIONS = {
    "clean":   LAT,
    "error10": LAT + " --error-rate 0.10 --error-status 503",
    "badjson": LAT + " --bad-body-rate 0.05 --bad-args-rate 0.05",
    "hang":    LAT + " --timeout-rate 0.05 --hang-ms 45000",
}
MODES = {"noretry": "", "retry3": "--retries 3 --backoff-ms 1000"}
# noretry only where it adds information (the failure conditions); clean/error10 run retry3 only
SKIP = {("clean", "noretry"), ("error10", "noretry")}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--out", default=str(HERE.parent / "results" / "e1"))
    ap.add_argument("--variants", default=",".join(VARIANTS))
    ap.add_argument("--conditions", default=",".join(CONDITIONS))
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    subprocess.run("npx tsc", cwd=HERE.parents[1] / "backend", shell=True, check=True)
    (out / "design.json").write_text(json.dumps({"variants": VARIANTS, "conditions": CONDITIONS, "modes": MODES}, indent=2))
    for v in a.variants.split(","):
        for c in a.conditions.split(","):
            for m in MODES:
                if (c, m) in SKIP: continue
                for rep in range(a.repeats):
                    tag = f"{v}__{c}__{m}_r{rep+1}"
                    print("===", tag, flush=True)
                    base = out / tag
                    for f in (Path(str(base) + ".mock.jsonl"), Path(str(base) + ".server.jsonl")): f.unlink(missing_ok=True)
                    cmd = [sys.executable, "-I", str(HERE / "with_stack.py"), "--skip-build",
                           "--mock-args", f"{CONDITIONS[c]} --seed {26+rep} --log {base.as_posix()}.mock.jsonl",
                           "--backend-env", f"METRICS_LOG={base}.server.jsonl", *VARIANTS[v],
                           "--log-dir", str(out / "_stack_logs"), "--",
                           sys.executable, "-I", str(HERE / "replay_dataset.py"), "--out", f"{base}.replay.jsonl",
                           "--concurrency", "4" if c != "hang" else "8", "--timeout", "30", *MODES[m].split()]
                    r = subprocess.run(cmd, stdout=subprocess.DEVNULL)
                    if r.returncode: print("FAILED", tag); return 1
    print("done", out)

if __name__ == "__main__":
    sys.exit(main())
