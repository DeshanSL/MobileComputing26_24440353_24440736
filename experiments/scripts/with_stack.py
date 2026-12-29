#!/usr/bin/env python3
"""Start the mock LLM and the backend (memory store), run a command, then always shut both down.

Usage:
  python with_stack.py [--mock-args "..."] [--backend-env KEY=VAL ...] -- <command> [args...]
Example:
  python with_stack.py --mock-args "--latency-median-ms 20 --latency-sigma 0" -- python smoke_test_mock_stack.py

Requires: `npm ci` done in backend/ (rebuilt with tsc on every start).
The backend runs with STORE_BACKEND=memory, API_TOKEN=test on port 3000; the mock on 8089.
Ports can be changed with --backend-port / --mock-port.
"""
import argparse
import os
import shlex
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"


def wait_http(url, secs=30):
    end = time.time() + secs
    while time.time() < end:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.3)
    return False


def main():
    argv = sys.argv[1:]
    cmd = []
    if "--" in argv:
        i = argv.index("--")
        argv, cmd = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock-args", default="")
    ap.add_argument("--mock-port", type=int, default=8089)
    ap.add_argument("--backend-port", type=int, default=3000)
    ap.add_argument("--backend-env", nargs="*", default=[])
    ap.add_argument("--skip-build", action="store_true", help="do not rebuild backend/dist (batch runs build once)")
    ap.add_argument("--serve", action="store_true", help="keep the stack running until Ctrl+C (e.g. for the phone)")
    ap.add_argument("--log-dir", default=str(ROOT / "experiments" / "results" / "_logs"))
    a = ap.parse_args(argv)

    # always rebuild: a stale dist/ would silently run old code
    if not a.skip_build:
        print("building backend...", flush=True)
        subprocess.run("npx tsc", cwd=BACKEND, shell=True, check=True)

    logs = Path(a.log_dir)
    logs.mkdir(parents=True, exist_ok=True)
    mock_log = open(logs / "mock.out", "w")
    be_log = open(logs / "backend.out", "w")

    # Rate limits are OFF in experiment stacks (replays run at 20 req/s); the E5 probes switch them on with --backend-env
    env = dict(os.environ, STORE_BACKEND="memory", API_TOKEN="test", PORT=str(a.backend_port),
               RATE_LIMIT_PER_MIN="0", RATE_LIMIT_SMS_PER_MIN="0",
               OPENROUTER_BASE_URL=f"http://127.0.0.1:{a.mock_port}/api/v1")
    for kv in a.backend_env:
        k, v = kv.split("=", 1)
        env[k] = v

    procs = []
    try:
        procs.append(subprocess.Popen(
            [sys.executable, "-I", str(SCRIPTS / "mock_llm_server.py"), "--port", str(a.mock_port)] + shlex.split(a.mock_args),
            stdout=mock_log, stderr=subprocess.STDOUT))
        procs.append(subprocess.Popen(["node", "dist/index.js"], cwd=BACKEND, env=env,
                                      stdout=be_log, stderr=subprocess.STDOUT))
        if not wait_http(f"http://127.0.0.1:{a.mock_port}/__health") or \
           not wait_http(f"http://127.0.0.1:{a.backend_port}/health"):
            print("servers did not become healthy; see", logs, file=sys.stderr)
            return 2
        print(f"stack up: backend :{a.backend_port}, mock LLM :{a.mock_port}", flush=True)
        if a.serve and not cmd:
            print("serving; Ctrl+C to stop", flush=True)
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                return 0
        return subprocess.run(cmd).returncode if cmd else 0
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
        mock_log.close()
        be_log.close()
        print("stack stopped", flush=True)


if __name__ == "__main__":
    sys.exit(main())
