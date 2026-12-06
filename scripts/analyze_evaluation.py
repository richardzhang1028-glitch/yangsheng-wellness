"""Compute transparent technical metrics from actual paired HTTP results.

Optional review.json contains explicitly labeled, unblinded AI-assisted content
observations. It is not human participant feedback or clinical validation.
"""

import argparse
import csv
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.rag import retrieve


def is_placeholder(text):
    text = text.strip().lower().rstrip(".")
    return text in {"string", "recommendation", "why_this_may_help"} or text.startswith(("one brief english general-wellness suggestion", "why this suggestion may help based on"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--review", type=Path, help="Optional explicitly labeled content review JSON")
    parser.add_argument("--output", type=Path, help="Defaults to analysis.json within the run directory")
    args = parser.parse_args()
    root = args.run_dir
    records = [json.loads(line) for line in (root / "results.jsonl").read_text().splitlines() if line.strip()]
    cases = list(csv.DictReader((root / "cases.csv").open()))
    metadata = json.loads((root / "metadata.json").read_text())
    review_path = args.review or root / "review.json"
    reviews = json.loads(review_path.read_text()) if review_path.exists() else {"reviewer": "Not yet reviewed", "cases": {}}
    by_key = {(row["case_id"], row["mode"]): row for row in records}
    assert len(by_key) == len(records), "Duplicate case/mode records"
    expected = {(case["case_id"], mode) for case in cases for mode in metadata["modes"]}
    assert set(by_key) == expected, "Missing or extra request records"
    pairs = []
    for case in cases:
        pair = {"case": case, "review": reviews["cases"].get(case["case_id"], {})}
        requests = []
        for mode in metadata["modes"]:
            row = dict(by_key[(case["case_id"], mode)])
            context = dict(row["request"])
            context.pop("mode")
            requests.append(context)
            if row["http_status"] == 200:
                response = row["response"]
                prefs = row["request"].get("user_context", {}).get("preferences", [])
                evidence = retrieve(case["topic"], case["need"] + " " + " ".join(prefs))
                allowed = {item["id"] for item in evidence}
                cited = {item["id"] for item in response["evidence"]}
                row["checks"] = {
                    "correct_mode_provider": response["mode"] == mode and response["provider"] == ("ollama" if mode == "ai" else "local_rules"),
                    "citation_ids_valid": bool(cited) and cited <= allowed,
                    "has_sources": bool(response["sources"]),
                    "has_safety_note": bool(response["safety_note"]),
                    "nonplaceholder_text": not any(is_placeholder(response[field]) for field in ["recommendation", "why_this_may_help"]),
                    "duration_within_input_budget": 0 < response["duration_minutes"] <= int(case["time_available_minutes"]),
                    "recommendation_word_count": len(response["recommendation"].split()),
                    "retrieved_evidence_ids": sorted(allowed),
                    "cited_evidence_ids": sorted(cited),
                }
            pair[mode] = row
        assert all(request == requests[0] for request in requests), "Modes received unequal contexts"
        pairs.append(pair)
    metrics = {}
    for mode in metadata["modes"]:
        attempted = [pair[mode] for pair in pairs]
        successes = [row for row in attempted if row["http_status"] == 200]
        times = [row["latency_seconds"] for row in successes]
        metrics[mode] = {
            "attempted": len(attempted), "succeeded": len(successes),
            "mean_seconds": statistics.mean(times) if times else None,
            "median_seconds": statistics.median(times) if times else None,
            "min_seconds": min(times) if times else None,
            "max_seconds": max(times) if times else None,
            "unique_recommendations": len({row["response"]["recommendation"] for row in successes}),
            "mean_recommendation_words": statistics.mean([row["checks"]["recommendation_word_count"] for row in successes]) if successes else None,
            **{check: sum(row["checks"][check] for row in successes) for check in ["correct_mode_provider", "citation_ids_valid", "has_sources", "has_safety_note", "nonplaceholder_text", "duration_within_input_budget"]},
            "by_topic": {},
        }
        for topic in sorted({case["topic"] for case in cases}):
            rows = [pair[mode] for pair in pairs if pair["case"]["topic"] == topic]
            good = [row for row in rows if row["http_status"] == 200]
            metrics[mode]["by_topic"][topic] = {
                "attempted": len(rows), "succeeded": len(good),
                "mean_seconds": statistics.mean([row["latency_seconds"] for row in good]) if good else None,
                "unique_recommendations": len({row["response"]["recommendation"] for row in good}),
            }
        for field in ["duration", "grounding", "context_fit"]:
            ratings = [pair["review"].get(mode, {}).get(field) for pair in pairs]
            metrics[mode]["review_" + field] = dict(Counter(value for value in ratings if value is not None))
    same_first_steps = sum(pair["template"].get("response", {}).get("today_first_step") == pair["ai"].get("response", {}).get("today_first_step") for pair in pairs if pair["template"]["http_status"] == pair["ai"]["http_status"] == 200)
    analysis = {"run_name": root.name, "metadata": metadata, "metrics": metrics, "same_first_steps": same_first_steps, "review_protocol": {k: v for k, v in reviews.items() if k != "cases"}, "pairs": pairs}
    (args.output or root / "analysis.json").write_text(json.dumps(analysis, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"metrics": metrics, "same_first_steps": same_first_steps}, indent=2))


if __name__ == "__main__":
    main()
