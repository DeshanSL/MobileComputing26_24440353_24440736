#!/usr/bin/env python3
"""Baseline run (task 0.6): the UNCHANGED server against the mock LLM, several conditions x repeats.

  python run_baseline.py [--repeats 3] [--out ../results/baseline] [--only clean,error10]

Each run starts a fresh stack (empty in-memory store), replays the labelled synthetic dataset once
(no client retries), and keeps: the replay records, the summary, the server metrics log, the mock log.
Mock seed = 26 + repeat index, so repeats see different random latency/fault draws.
Afterwards run  python aggregate_results.py ../results/baseline  for the table.
The mock latency profile is ASSUMED (see setup-and-limitations.md), not measured from a real provider.
"""
import argparse, json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAT = "--latency-median-ms 900 --latency-sigma 0.35"
# name: (mock args, replay args, description)
CONDITIONS = {
    "clean":   (LAT, "--concurrency 4", "no faults, 4 requests in flight"),
    "error10": (LAT + " --error-rate 0.10 --error-status 503", "--concurrency 4", "10% LLM answers HTTP 503"),
    "badjson": (LAT + " --bad-body-rate 0.05 --bad-args-rate 0.05", "--concurrency 4", "5% non-JSON body, 5% broken tool-call JSON"),
    "hang":    (LAT + " --timeout-rate 0.05 --hang-ms 45000", "--concurrency 8 --timeout 30", "5% LLM calls hang 45 s; client gives up after 30 s"),
    "burst":   (LAT, "--rate 20", "no faults, open-loop 20 requests/s"),
}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--out", default=str(HERE.parent / "results" / "baseline"))
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    names = [n for n in CONDITIONS if not a.only or n in a.only.split(",")]
    subprocess.run("npx tsc", cwd=HERE.parents[1] / "backend", shell=True, check=True)  # build once
    (out / "conditions.json").write_text(json.dumps({n: {"mock": CONDITIONS[n][0], "replay": CONDITIONS[n][1],
                                                         "what": CONDITIONS[n][2]} for n in names}, indent=2))
    for n in names:
        mock, replay, _ = CONDITIONS[n]
        for rep in range(a.repeats):
            tag = f"{n}_r{rep+1}"
            print(f"=== {tag}", flush=True)
            cmd = [sys.executable, "-I", str(HERE / "with_stack.py"), "--skip-build",
                   "--mock-args", f"{mock} --seed {26+rep} --log {(out/(tag+'.mock.jsonl')).as_posix()}",
                   "--backend-env", f"METRICS_LOG={out/(tag+'.server.jsonl')}",
                   "--log-dir", str(out / "_stack_logs"), "--",
                   sys.executable, "-I", str(HERE / "replay_dataset.py"), "--out", str(out / (tag + ".replay.jsonl"))] + replay.split()
            for f in (out/(tag+'.mock.jsonl'), out/(tag+'.server.jsonl')):
                f.unlink(missing_ok=True)  # logs are opened in append mode
            r = subprocess.run(cmd, stdout=subprocess.DEVNULL)
            if r.returncode != 0:
                print(f"   FAILED (exit {r.returncode})"); return 1
    print("done:", out)
    return 0

if __name__ == "__main__":
    sys.exit(main())
