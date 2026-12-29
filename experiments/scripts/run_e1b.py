#!/usr/bin/env python3
"""E1 part 2: retries with jitter + Retry-After, single-flight (duplicate race), circuit breaker.

Every variant starts from V2 (LLM_TIMEOUT_MS=10000 STRICT_PARSE=1) and changes ONE thing:
  storm  (provider rate limit 10 req/s, offered load ~6 req/s open loop, clients send once)
     S0 no server retries | S1 LLM_RETRIES=3, no jitter | S2 LLM_RETRIES=3, full jitter
  storm_hard: same, but rejected (429) calls also count toward the provider's limit
  burst: 20 clients start at the same instant against a 10 req/s limit (synchronised retries)
  race   (no faults; every SMS is sent twice at the same instant)
     D0 baseline | D1 SINGLE_FLIGHT=1
  outage (LLM calls hang from t=5 s to t=20 s; 5 req/s open loop; clients send once)
     B0 no breaker | B1 breaker, first version (stale failures re-open it; CB_STALE_GUARD=0) | B2 breaker with stale-result guard
Usage: python run_e1b.py [--repeats 3] [--out ../results/e1b] [--only storm,race,outage]; then aggregate_e1b.py
"""
import argparse, json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAT = "--latency-median-ms 900 --latency-sigma 0.35"
V2 = ["LLM_TIMEOUT_MS=10000", "STRICT_PARSE=1", "LLM_RETRY_BASE_MS=200"]
EXPS = {
    "storm": {"mock": LAT + " --rate-limit-per-s 10 --retry-after-s 1", "replay": "--rate 6 --timeout 60",
              "variants": {"S0": V2, "S1": V2 + ["LLM_RETRIES=3", "LLM_RETRY_JITTER=0"], "S2": V2 + ["LLM_RETRIES=3"]}},
    "storm_hard": {"mock": LAT + " --rate-limit-per-s 10 --retry-after-s 1 --rate-limit-counts-rejected 1", "replay": "--rate 6 --timeout 60",
              "variants": {"S0": V2, "S1": V2 + ["LLM_RETRIES=3", "LLM_RETRY_JITTER=0"], "S2": V2 + ["LLM_RETRIES=3"]}},
    "burst": {"mock": LAT + " --rate-limit-per-s 10 --retry-after-s 1", "replay": "--concurrency 20 --timeout 60",
              "variants": {"S0": V2, "S1": V2 + ["LLM_RETRIES=3", "LLM_RETRY_JITTER=0"], "S2": V2 + ["LLM_RETRIES=3"]}},
    "race":  {"mock": LAT, "replay": "--concurrency 4 --dup 2 --timeout 60",
              "variants": {"D0": V2, "D1": V2 + ["SINGLE_FLIGHT=1"]}},
    "outage": {"mock": LAT + " --hang-ms 45000", "replay": "--rate 5 --timeout 60 --mock-schedule 5:timeout_rate=1;20:timeout_rate=0",
               "variants": {"B0": V2, "B1": V2 + ["CB_FAILURES=5", "CB_OPEN_MS=5000", "CB_STALE_GUARD=0"],
                            "B2": V2 + ["CB_FAILURES=5", "CB_OPEN_MS=5000"]}},
}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--out", default=str(HERE.parent / "results" / "e1b"))
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    subprocess.run("npx tsc", cwd=HERE.parents[1] / "backend", shell=True, check=True)
    (out / "design.json").write_text(json.dumps(EXPS, indent=2))
    for name, e in EXPS.items():
        if a.only and name not in a.only.split(","): continue
        for v, env in e["variants"].items():
            for rep in range(a.repeats):
                tag = f"{name}__{v}_r{rep+1}"; base = out / tag
                print("===", tag, flush=True)
                for f in (Path(str(base) + ".mock.jsonl"), Path(str(base) + ".server.jsonl")): f.unlink(missing_ok=True)
                replay = e["replay"].split(" --mock-schedule ")
                extra = ["--mock-schedule", replay[1]] if len(replay) > 1 else []
                cmd = [sys.executable, "-I", str(HERE / "with_stack.py"), "--skip-build",
                       "--mock-args", f"{e['mock']} --seed {26+rep} --log {base.as_posix()}.mock.jsonl",
                       "--backend-env", f"METRICS_LOG={base}.server.jsonl", *env,
                       "--log-dir", str(out / "_stack_logs"), "--",
                       sys.executable, "-I", str(HERE / "replay_dataset.py"), "--out", f"{base}.replay.jsonl",
                       *replay[0].split(), *extra]
                if subprocess.run(cmd, stdout=subprocess.DEVNULL).returncode: print("FAILED", tag); return 1
    print("done", out)

if __name__ == "__main__":
    sys.exit(main())
