# Local Ollama evaluation — 2026-12-06

This directory contains actual recorded requests and responses from the local Docker/Ollama prototype. All 24 input cases are fictional. No human participant ratings or clinical outcomes were collected.

## Final configuration and results

The final configuration uses `qwen3:4b` with constrained citation IDs, output truncation detection, placeholder rejection, and action-duration validation. It was tested through the real FastAPI HTTP endpoint in Docker, with Ollama running on the host.

| Metric | Rules | Local AI |
|---|---:|---:|
| HTTP 200 responses | 24/24 | 23/24 |
| Mean latency among successful requests | 0.006 s | 2.309 s |
| Median latency among successful requests | 0.005 s | 2.350 s |
| Exact distinct recommendation texts | 7 | 18 |
| Outputs with excerpt-unsupported claims/directives, Codex-assisted review | 3/24 | 16/23 |
| Recommendation text consistent with assigned action duration, Codex-assisted review | 24/24 | 20/23 |

**The final paired run is `run-03/`.** W24 returned HTTP 502 and remains in the original log. No failed AI request was silently replaced with a template. No batch retries were combined with the success rate. HTTP 200 and valid citation IDs do not establish factual support or medical accuracy.

Content labels come from one unblinded Codex-assisted reviewer, with definitions and case-specific observations in `run-03/review.json`. They are not independent human ratings or a medical truth assessment. These 24 cases were used during development and prompt tuning, so this is a development-set evaluation, not a held-out benchmark. Timing was measured after model warmup, sequentially, on one machine.

## Read the results

- [Chinese evaluation report (HTML)](Yangsheng_Evaluation_Report.html) — download and open locally; includes all 24 paired outputs and evidence excerpts.
- [Comparison workbook](Yangsheng_Rules_vs_Ollama.xlsx) — summary and case-level technical metrics and content observations.
- [Structured analysis](analysis.json) — final metrics and combined case records.
- [Final raw requests/responses](run-03/results.jsonl).
- [Final environment, code/data hashes, and protocol](run-03/metadata.json).
- [Actual Docker runtime versions and core-file hashes](run-03/container-environment.json).
- [Final content review](run-03/review.json).
- [Browser demo screenshot](Local_AI_Demo.jpg).

The `tested-source/` snapshots preserve code used in the recorded runs. Main application code may evolve later; use each run's hashes to identify exactly what was tested.

## Earlier runs and diagnostics

- `run-01/`: original DeepSeek R1 7B paired run, AI 22/24 HTTP successes.
- `recovery-01/`: separate DeepSeek W16/W19 retest after enum constraints, 1/2 successes. Excluded from paired-run rates.
- `run-02/`: intermediate Qwen run, HTTP 24/24 but 9 responses contained placeholder text. This is not treated as 24 valid recommendations.
- `diagnostic-*.json`, `pilot-qwen.json`: separate debugging/warmup calls, excluded from final results.

Earlier failures and intermediate results are retained rather than overwritten or merged into the final success rate.

## Reproduce

From the repository root, start the app using the README's local Ollama instructions, then run:

```bash
python3 scripts/run_evaluation.py http://127.0.0.1:8002 \
  --model qwen3:4b --output-dir data/evaluation_runs/new-run
python3 scripts/analyze_evaluation.py data/evaluation_runs/new-run
python3 -m unittest discover -s tests -v
```

Choose a new output directory for every run. Model sampling may produce different outputs and success rates. Both modes receive identical contexts except `mode`; the original CSV goal is passed to `check_in`. Cases contain no personal baselines and do not test the survey endpoint.
