"""Run paired synthetic-case evaluations; preserve failures and actual timings.

Requires only Python's standard library. Failed AI calls are never replaced by
templates. Quality judgments are recorded separately from these raw API results.
"""

import argparse
import csv
import hashlib
import json
import platform
import statistics
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def case_request(row, mode):
    return {
        "mode": mode,
        "topic": row["topic"],
        "need": row["need"],
        "time_available_minutes": int(row["time_available_minutes"]),
        "wearable_data": {
            "sleep_hours": float(row["sleep_hours"]),
            "steps": int(row["steps"]),
            "recovery_score": int(row["recovery_score"]),
        },
        "check_in": {
            "stress_level": int(row["stress_level"]),
            "energy_level": int(row["energy_level"]),
            "goal": row["goal"],
        },
    }


def call_api(url, body=None, timeout=240):
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            result = {"http_status": response.status, "response": json.load(response)}
    except urllib.error.HTTPError as exc:
        text = exc.read().decode(errors="replace")
        try:
            error = json.loads(text)
        except json.JSONDecodeError:
            error = text
        result = {"http_status": exc.code, "error": error}
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        result = {"http_status": None, "error": f"{type(exc).__name__}: {exc}"}
    result["latency_seconds"] = round(time.perf_counter() - started, 6)
    return result


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summarize(records):
    summary = {}
    for mode in dict.fromkeys(row["mode"] for row in records):
        attempted = [row for row in records if row["mode"] == mode]
        successful = [row for row in attempted if row["http_status"] == 200]
        latencies = [row["latency_seconds"] for row in successful]
        summary[mode] = {
            "attempted": len(attempted),
            "succeeded": len(successful),
            "failed": len(attempted) - len(successful),
            "success_rate": len(successful) / len(attempted),
            "mean_latency_seconds_successes": statistics.mean(latencies) if latencies else None,
            "median_latency_seconds_successes": statistics.median(latencies) if latencies else None,
            "min_latency_seconds_successes": min(latencies) if latencies else None,
            "max_latency_seconds_successes": max(latencies) if latencies else None,
            "unique_recommendations_successes": len({row["response"]["recommendation"] for row in successful}),
            "nonempty_sources_successes": sum(bool(row["response"].get("sources")) for row in successful),
        }
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url", nargs="?", default="http://127.0.0.1:8002")
    parser.add_argument("--modes", nargs="+", choices=["template", "ai"], default=["template", "ai"])
    parser.add_argument("--cases", type=Path, default=ROOT / "data/evaluation_cases.csv")
    parser.add_argument("--case-ids", nargs="+")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--timeout", type=float, default=240)
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--model", help="Model used by the API; logged without changing server configuration.")
    args = parser.parse_args()
    args.base_url = args.base_url.rstrip("/")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = args.output_dir or ROOT / "data/evaluation_runs" / stamp
    out.mkdir(parents=True, exist_ok=True)
    if (out / "results.jsonl").exists():
        parser.error("Output directory already contains results.jsonl; choose a new directory to preserve earlier attempts.")
    with args.cases.open(newline="") as handle:
        cases = list(csv.DictReader(handle))
    if args.case_ids:
        requested = set(args.case_ids)
        cases = [row for row in cases if row["case_id"] in requested]
        if {row["case_id"] for row in cases} != requested:
            parser.error("Unknown case ID")
    if not cases or len({row["case_id"] for row in cases}) != len(cases):
        parser.error("Cases must be nonempty and have unique IDs")
    args.modes = list(dict.fromkeys(args.modes))
    metadata = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "base_url": args.base_url,
        "model": args.model,
        "modes": args.modes,
        "case_count": len(cases),
        "case_ids": [row["case_id"] for row in cases],
        "dataset_sha256": sha256(args.cases),
        "source_sha256": {str(path.relative_to(ROOT)): sha256(path) for path in [ROOT / "app/main.py", ROOT / "app/rag.py", ROOT / "app/rules.py", ROOT / "app/knowledge.json", Path(__file__)]},
        "git_commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
        "git_status": subprocess.run(["git", "status", "--short"], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
        "client_platform": platform.platform(),
        "timeout_seconds": args.timeout,
        "protocol": "One request per mode per case, sequential, alternating mode order between cases; no retries or template fallback. Separate pilots excluded. Inputs identical except mode. Original CSV goal included in check_in. No personal baselines or survey cases are present in this dataset.",
        "health": call_api(args.base_url + "/health", timeout=10),
        "ollama_version": call_api(args.ollama_url.rstrip("/") + "/api/version", timeout=10),
        "ollama_models": call_api(args.ollama_url.rstrip("/") + "/api/tags", timeout=10),
    }
    (out / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    with (out / "cases.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(cases[0]))
        writer.writeheader()
        writer.writerows(cases)
    records = []
    with (out / "results.jsonl").open("w") as handle:
        for index, case in enumerate(cases):
            modes = args.modes if index % 2 == 0 else args.modes[::-1]
            for mode in modes:
                body = case_request(case, mode)
                record = {"case_id": case["case_id"], "mode": mode, "requested_at_utc": datetime.now(timezone.utc).isoformat(), "request": body}
                record.update(call_api(args.base_url + "/recommend", body, args.timeout))
                records.append(record)
                handle.write(json.dumps(record) + "\n")
                handle.flush()
                print(f'{case["case_id"]} {mode}: HTTP {record["http_status"]}, {record["latency_seconds"]:.3f}s', flush=True)
                if "error" in record:
                    print(json.dumps(record["error"]), flush=True)
    summary = {"completed_at_utc": datetime.now(timezone.utc).isoformat(), "metrics": summarize(records)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2), flush=True)
    print(f"Saved {len(records)} actual request records to {out}", flush=True)


if __name__ == "__main__":
    main()
