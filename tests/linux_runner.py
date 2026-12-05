"""Runs programs built for Linux, inside Linux, for tests/test_linux.py when the tests run on Windows: WSL's Ubuntu
starts this with its own python3 (only the standard library), once for many programs.

    python3 linux_runner.py jobs.json results.json

jobs.json: a list of {"program", "folder", "typed" (text), "words" (list), "environment" (dict), "seconds"}, with
Linux paths. results.json: for each, {"code", "out", "err"} (out and err as text; code -1 if it took too long).
"""

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor


def run(job: dict) -> dict:
    os.makedirs(job["folder"], exist_ok=True)
    try:
        done = subprocess.run([job["program"], *job.get("words", [])], input=job.get("typed", "").encode("utf-8"),
                              capture_output=True, cwd=job["folder"], timeout=job.get("seconds", 60),
                              env={**os.environ, **job.get("environment", {})})
        return {"code": done.returncode, "out": done.stdout.decode("utf-8", "replace"),
                "err": done.stderr.decode("utf-8", "replace")}
    except subprocess.TimeoutExpired:
        return {"code": -1, "out": "", "err": "(it took too long)"}


def main() -> None:
    jobs_file, results_file = sys.argv[1:3]
    with open(jobs_file, encoding="utf-8") as f:
        jobs = json.load(f)
    with ThreadPoolExecutor(8) as pool:  # (each in its own folder, so they can run side by side)
        results = list(pool.map(run, jobs))
    with open(results_file, "w", encoding="utf-8") as f:
        json.dump(results, f)


if __name__ == "__main__":
    main()
