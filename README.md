# Yangsheng Wellness Guide

Yangsheng is a lightweight wellness prototype that turns wearable-inspired data or a short self-report survey into clear, practical daily guidance. It is designed for people who want an actionable next step, not a medical diagnosis.

## What the user can do

Yangsheng has two complementary experiences:

1. **Wearable insights** — enter daily sleep, steps, recovery, heart-rate, and personal-baseline values. The system compares today with the baseline and explains the recommendation.
2. **Wellness survey** — answer a short survey without owning a wearable. The system returns suggestions for food, routine, relaxation, and movement.

Both experiences use deterministic local rules by default. This makes the prototype reproducible, privacy-friendly, and free of per-request model/API charges.

## Run with Docker

From the project directory:

```bash
docker build -t yangsheng-api .
docker run -d --name yangsheng-api -p 127.0.0.1:8002:8000 yangsheng-api
```

Open the product homepage at http://127.0.0.1:8002/ and the interactive API documentation at http://127.0.0.1:8002/docs. This command runs rule mode without requiring Ollama; use the Compose setup below for local AI.

To stop the background container:

```bash
docker stop yangsheng-api
docker rm yangsheng-api
```

## API endpoints

| Endpoint | Purpose |
|---|---|
| `GET /health` | Check that the service is running |
| `GET /topics` | List supported recommendation topics |
| `POST /recommend` | Generate a recommendation from wearable-style data |
| `POST /survey/recommend` | Generate a four-part plan from the wellness survey |
| `POST /wearable/upload` | Parse a CSV file; does not automatically feed its rows into recommendations |
| `POST /feedback` | Record whether a recommendation was useful |
| `GET /feedback/summary` | Return prototype feedback statistics |

### Wearable request example

```json
{
  "mode": "template",
  "topic": "sleep",
  "need": "I want better sleep",
  "time_available_minutes": 10,
  "wearable_data": {"sleep_hours": 5.5, "steps": 4200, "recovery_score": 35},
  "personal_baseline": {"avg_sleep_hours": 7.2, "avg_steps": 6800, "avg_recovery_score": 72},
  "check_in": {"energy_level": 3, "stress_level": 8, "sleep_quality": 4, "goal": "sleep better"}
}
```

The response includes a recommendation, evidence sources, `status`, `reasoning`, `data_quality`, `confidence`, limitations, and a safety note.

### Survey request example

```json
{
  "main_goal": "sleep",
  "sleep_quality": 2,
  "stress_level": 8,
  "energy_level": 4,
  "time_available_minutes": 10,
  "preferences": ["breathing"],
  "dietary_preferences": ["vegetarian"]
}
```

The survey response contains a profile summary plus four recommendation fields: `food`, `routine`, `relaxation`, and `movement`.

### CSV upload example

After starting the API on port 8002, send a one-row sample:

```bash
printf 'date,sleep_hours,steps,recovery_score\n2026-12-06,5.5,4200,35\n' |
  curl -sS -i http://127.0.0.1:8002/wearable/upload \
    -F 'file=@-;filename=demo.csv;type=text/csv'
```

The expected response is HTTP 200 with `"status":"parsed"` and `"rows":1`.

### Feedback example

```json
{"recommendation_id":"demo-sleep-10","helpful":true,"rating":5,"comment":"The recommendation was clear and practical."}
```

Feedback, preferences, check-ins, routine history, and WHOOP connection tokens are stored in SQLite at `/app/data/feedback.db`. This runtime database is excluded from Git because it can contain private user data and credentials. Docker Compose mounts a named volume so it survives container replacement. A standalone `docker run` needs a `/app/data` volume mount to keep this data after the container is removed.

## Design and safety

- Rule-based recommendations remain available without a model. The Yangsheng Guide chat uses the locally configured Ollama model through `/guide`.
- WHOOP OAuth can supply live recovery, sleep, strain, and workout data when credentials are configured. Users without WHOOP can use the wellness check-in instead. Other wearable integrations are not implemented.
- Personal baselines are used for context, not for clinical interpretation.
- HRV, resting heart rate, recovery scores, and step counts do not establish a diagnosis.
- Advice is general wellness education, not medical advice, diagnosis, or treatment.
- Users should stop an activity if they feel unwell and consult a qualified professional for concerning symptoms.

## Optional local AI mode

Ollama runs on the host computer, while FastAPI runs in Docker. No OpenAI account or paid API is required. The survey endpoint remains rule-based; AI mode is available for `/recommend` and the wearable form.

1. Install and start Ollama. Run `ollama list` to see installed models. If necessary, download a model with `ollama pull qwen3:4b`.
2. Copy `.env.example` to `.env`. Set `OLLAMA_MODEL` to an installed model. The final paired evaluation on this computer used `qwen3:4b`; an earlier diagnostic run used `deepseek-r1:7b`.
3. Set `OLLAMA_BASE_URL=http://host.docker.internal:11434` for Docker Desktop. On this macOS/Colima installation, the tested address is `http://host.lima.internal:11434`.
4. Run `docker compose -p yangsheng-eval up -d --build`. Compose reads `.env`; the plain `docker run` command above does not. Stop any earlier container using port 8002 first.
5. Open the homepage and select **Local AI (Ollama)** in the wearable form, or send the following request:

```bash
curl --fail-with-body http://127.0.0.1:8002/recommend \
  -H 'Content-Type: application/json' \
  -d '{"mode":"ai","topic":"sleep","need":"I want a calmer bedtime","time_available_minutes":10,"wearable_data":{"sleep_hours":5.4,"steps":4200,"recovery_score":42},"check_in":{"stress_level":7,"energy_level":4,"goal":"better sleep"}}'
```

A successful local AI response reports `mode: "ai"` and `provider: "ollama"`. AI failures return an error; the server does not silently replace failed model output with a template. `mode: "template"` continues to provide deterministic local rules. Citation IDs are validated, but this does not guarantee that every generated claim is supported by the cited text.

To stop this Compose project, run `docker compose -p yangsheng-eval down`. Do not add `-v` if you want to retain its feedback volume. Never commit `.env` or API keys.

## Deployment verification on Docker Desktop for macOS

We verified the app from a fresh clone on macOS with Docker Desktop. The standalone API container and the Compose deployment with host-based Ollama both responded to API requests.

| Check | Observed result |
| --- | --- |
| \`GET /health\` | HTTP 200 with status \`ok\`. |
| \`POST /recommend\` in template mode | HTTP 200. The sample reported sleep 1.7 hours below the supplied personal baseline. |
| \`POST /survey/recommend\` | HTTP 200 with food, routine, relaxation, and movement recommendations. |
| \`POST /wearable/upload\` | HTTP 200 with one parsed CSV row. |
| Feedback submission and summary | The submission was recorded and the summary count increased from zero to one. |
| \`POST /recommend\` in AI mode | HTTP 200 with \`mode: ai\`, \`provider: ollama\`, a generated recommendation, and source references. |

To repeat the check, follow the Docker instructions above and open \`/docs\` to try the sample requests. For AI mode, start Ollama on the Mac and install \`qwen3:4b\` before starting Compose. The API container connects to Ollama at \`http://host.docker.internal:11434\`.

## Evaluation materials

The `data/` directory contains 24 fictional wearable/check-in cases (six per topic) and an empty human-feedback scoring template. These cases contain no personal baselines or survey requests. Run the same inputs in both modes:

```bash
python3 scripts/run_evaluation.py http://127.0.0.1:8002 \
  --model qwen3:4b --output-dir data/evaluation_runs/local-paired
python3 scripts/analyze_evaluation.py data/evaluation_runs/local-paired
```

The runner sends 48 sequential real HTTP requests, alternates mode order between cases, allows 240 seconds per request, logs failures without retries, and saves each result immediately. Both modes receive identical inputs except `mode`. The CSV `goal` is included in `check_in`; the earlier runner omitted it. A fresh output directory is required to avoid overwriting earlier attempts.

Outputs include `results.jsonl`, `metadata.json`, `cases.csv`, and `summary.json`. Metadata includes code/data hashes, Git revision, Ollama version and model digest. `analyze_evaluation.py` checks paired inputs, reports success/latency/source-ID metrics, and optionally incorporates a separately labeled `review.json` within the run directory. Output variety is descriptive and is not a quality score. The existing `evaluation_outputs.jsonl` is a historical rules-only run and is not overwritten.

Any AI-assisted content review must be labeled as such and must not be represented as human ratings, user willingness to pay, clinical validation, or representative user research. The API's `confidence` field is a heuristic based on input object presence, not a calibrated estimate of correctness.

## Local verification and observed limits (2026-12-06)

The final local Docker/Ollama configuration used `qwen3:4b`. One complete paired run on the 24 development cases produced 24/24 successful rule responses and 23/24 successful AI responses. Mean latency among successful calls was 0.006 seconds for rules and 2.309 seconds for AI after model warmup. One AI request (W24) failed validation and is retained in the raw results. No template fallback or batch retries were used.

Six unit checks cover retrieved-ID constraints, invalid/empty references, output truncation, placeholders and missing action duration. The final UI was also used to generate an actual local AI meal-planning response.

HTTP success is not a quality score. A single unblinded Codex-assisted review flagged claims or directives beyond the provided excerpts in 3/24 rule outputs and 16/23 successful AI outputs. Three AI breathing outputs also gave repetition counts inconsistent with their stated two-minute duration. These cases were used during prompt development, so they are not an independent held-out test. The [committed evaluation results](evaluation/2026-12-06/README.md) preserve earlier DeepSeek and intermediate Qwen runs, raw records, source hashes and explicit review notes. No human ratings or willingness-to-pay results were fabricated.

## Repository structure

```text
app/main.py                  FastAPI routes, schemas, and recommendation logic
app/rules.py                 Explainable local rules and baseline reasoning
app/rag.py                   Curated evidence retrieval and optional model mode
app/knowledge.json           Author-written evidence paraphrases and source URLs
app/static/index.html        Minimal green web interface
data/evaluation_cases.csv    Fictional cases for a pilot evaluation
scripts/run_evaluation.py    Batch evaluation runner
scripts/analyze_evaluation.py Paired input checks and technical metrics
Dockerfile                   Container image definition
compose.yaml                 Optional Docker Compose configuration
```
