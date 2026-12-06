# Yangsheng Wellness Guide
Adult general-wellness course prototype. FastAPI + Docker + curated lexical retrieval + optional OpenAI Responses API.

## Run
```sh
docker build -t yangsheng-api .
docker run --rm -p 8001:8000 yangsheng-api
```
Open http://127.0.0.1:8001/docs. POST /recommend has four synthetic examples.
Default mode is template: no external model request is made.

## Enable AI
Copy .env.example to .env. Enter your API key and a Responses-compatible model available in your API project locally. Never paste keys into chat or commit them.
Stop the existing container before restarting:
```sh
docker run --rm --env-file .env -p 8001:8000 yangsheng-api
```
In a request use "mode": "ai" and "allow_external_processing": true.
This sends the submitted need, preferences, manually entered wearable values and retrieved educational passages to OpenAI. Use fictional data in demonstrations.
The API sets store=false. This is not a guarantee of zero provider retention.
Missing credentials return 503; provider/invalid-output failures return 502. No silent template substitution.

## Design and evidence
app/knowledge.json contains six short author-written paraphrases from NHLBI, NCCIH and WHO pages, reviewed on 2026-12-05. Each includes its source URL and ID.
Retrieval filters by topic and ranks passages by English token overlap with need/preferences, returning up to two. Ties preserve corpus order. This is a small lexical RAG baseline, not semantic search or live web retrieval.
AI generation uses a strict JSON schema. Returned citation IDs must belong to retrieved passages. This checks provenance, not factual entailment.
All four activities use min(available time, topic budget). The food duration refers to planning, not cooking. These budgets are design choices, not treatment doses.
Recovery scores are not compared across brands; HRV, resting heart rate and steps do not determine health status. Sleep hours may be acknowledged without diagnosis.
Template mode adapts duration and retrieves evidence but does not interpret free-text needs or dietary restrictions into personalized clinical recommendations.
No real device connection, diagnosis, supplements, treatment or proven clinical benefit is implemented.

## Evaluation plan
`data/evaluation_cases.csv` contains 24 fictional scenarios covering sleep, stress, movement and food. Run each case through the API and ask 3--5 consenting raters to score the resulting suggestion from 1 (lowest) to 5 (highest):

- understandable
- actionable
- trustworthy
- willingness to use
- willingness to pay

Use `data/evaluation_scores_template.csv` to record scores. Report the actual number of cases, raters, averages and limitations in the final report; never invent results. The cases are synthetic and the system is not clinically validated.

## Files
- app/main.py: API models, examples, local template baseline and generation route
- app/rag.py: retrieval and OpenAI Responses integration
- app/knowledge.json: curated educational evidence
- .env.example: local configuration template
- Dockerfile: container runtime

## Local model on Apple Silicon (no paid model API)
Install Ollama on macOS and run its server on the host to use Apple GPU acceleration:
```sh
brew install ollama
brew services start ollama
ollama pull qwen3:4b
docker compose up --build -d
```
Stop the earlier API container on port 8001 before using Compose.
The API runs in Docker; Ollama runs on the Mac. Docker Desktop accesses it through host.docker.internal.
Select a Local AI synthetic example in /docs and execute. Responses report provider=ollama.
No OpenAI key is needed. This configuration does not send prompts to OpenAI.
The model download needs internet; inference uses the downloaded model.
Qwen3 4B is approximately 2.5 GB with Apache 2.0 licensing:
https://ollama.com/library/qwen3:4b
Local generation uses Ollama /api/chat with JSON schema output and disabled thinking.
Template mode remains available for baseline comparisons.
For native Python execution use OLLAMA_BASE_URL=http://127.0.0.1:11434.
