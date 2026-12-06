"""Run the synthetic evaluation cases against a local Yangsheng API."""
import csv, json, sys, urllib.request
from pathlib import Path

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8001"
root = Path(__file__).resolve().parents[1]
cases = root / "data" / "evaluation_cases.csv"
out = root / "data" / "evaluation_outputs.jsonl"

rows = []
with cases.open() as f:
    for row in csv.DictReader(f):
        body = {
            "mode": row["mode"], "topic": row["topic"], "need": row["need"],
            "time_available_minutes": int(row["time_available_minutes"]),
            "wearable_data": {
                "sleep_hours": float(row["sleep_hours"]), "steps": int(row["steps"]),
                "recovery_score": int(row["recovery_score"]),
            },
            "check_in": {"stress_level": int(row["stress_level"]), "energy_level": int(row["energy_level"])},
        }
        request = urllib.request.Request(BASE + "/recommend", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=20) as response:
            rows.append({"case_id": row["case_id"], "response": json.load(response)})
with out.open("w") as f:
    for row in rows:
        f.write(json.dumps(row) + "\n")
print(f"Saved {len(rows)} outputs to {out}")
