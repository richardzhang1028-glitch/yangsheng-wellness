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
docker run -d --name yangsheng-api -p 8001:8000 yangsheng-api
```

Open the product homepage at http://127.0.0.1:8001/ and the interactive API documentation at http://127.0.0.1:8001/docs.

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

### Feedback example

```json
{"recommendation_id":"demo-sleep-10","helpful":true,"rating":5,"comment":"The recommendation was clear and practical."}
```

The current feedback store is an in-memory prototype store; feedback is cleared when the container restarts.

## Design and safety

- The default provider is `local_rules`; no external model request is needed.
- Wearable values are manually entered or synthetic in this prototype. There is no live Apple Watch, WHOOP, Oura, or Fitbit connection.
- Personal baselines are used for context, not for clinical interpretation.
- HRV, resting heart rate, recovery scores, and step counts do not establish a diagnosis.
- Advice is general wellness education, not medical advice, diagnosis, or treatment.
- Users should stop an activity if they feel unwell and consult a qualified professional for concerning symptoms.

## Optional local AI mode

The repository retains an optional Ollama integration for experimentation. It is not required for the core demo. With Ollama installed locally, configure `AI_PROVIDER=ollama` and `OLLAMA_MODEL=qwen3:4b` in a local `.env`; never commit `.env` or API keys. Template/rule mode remains the reproducible baseline.

## Evaluation materials

The `data/` directory contains 24 fictional evaluation cases and a scoring template. `scripts/run_evaluation.py` can run the cases against a local API and save JSONL outputs. Any simulated or informal ratings must be clearly labeled as exploratory and must not be presented as clinical validation or representative user research.

## Repository structure

```text
app/main.py                  FastAPI routes, schemas, and recommendation logic
app/rules.py                 Explainable local rules and baseline reasoning
app/rag.py                   Curated evidence retrieval and optional model mode
app/knowledge.json           Author-written evidence paraphrases and source URLs
app/static/index.html        Minimal green web interface
data/evaluation_cases.csv    Fictional cases for a pilot evaluation
scripts/run_evaluation.py    Batch evaluation runner
Dockerfile                   Container image definition
compose.yaml                 Optional Docker Compose configuration
```
