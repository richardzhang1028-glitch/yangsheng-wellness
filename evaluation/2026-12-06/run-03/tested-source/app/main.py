import os
import csv
import io
import sqlite3
from pathlib import Path
from typing import Literal

from fastapi import Body, FastAPI, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from app.rag import retrieve, generate
from app.rules import assess
from pydantic import BaseModel, Field

app = FastAPI(
    title="Yangsheng Wellness Guide",
    description=(
        "A source-grounded prototype that turns wearable-inspired daily context "
        "into practical, general wellness suggestions."
    ),
    version="0.3.0",
)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(Path(__file__).parent / "static" / "index.html")

Topic = Literal["sleep", "stress", "movement", "food"]


class UserContext(BaseModel):
    experience_level: Literal["beginner", "intermediate", "advanced"] = "beginner"
    preferences: list[str] = Field(default_factory=list, max_length=10)


class WearableData(BaseModel):
    """Optional daily summary fields; absent data is left unknown, never guessed."""

    device: Literal["apple_watch", "whoop", "oura", "fitbit", "other", "unknown"] = "unknown"
    sleep_hours: float | None = Field(default=None, ge=0, le=24)
    steps: int | None = Field(default=None, ge=0, le=100_000)
    resting_heart_rate_bpm: int | None = Field(default=None, ge=25, le=240)
    hrv_ms: float | None = Field(default=None, ge=0, le=500)
    recovery_score: int | None = Field(default=None, ge=0, le=100)


class PersonalBaseline(BaseModel):
    avg_sleep_hours: float | None = Field(default=None, ge=0, le=24)
    avg_steps: int | None = Field(default=None, ge=0, le=100_000)
    avg_recovery_score: int | None = Field(default=None, ge=0, le=100)


class CheckIn(BaseModel):
    """Optional self-reported context; not a medical assessment."""
    energy_level: int | None = Field(default=None, ge=1, le=10)
    stress_level: int | None = Field(default=None, ge=1, le=10)
    sleep_quality: int | None = Field(default=None, ge=1, le=10)
    goal: str | None = Field(default=None, max_length=200)


class RecommendationRequest(BaseModel):
    mode: Literal["template", "ai"] = "template"
    allow_external_processing: bool = False
    topic: Topic
    need: str = Field(min_length=3, max_length=1000)
    time_available_minutes: int = Field(ge=1, le=180)
    user_context: UserContext = Field(default_factory=UserContext)
    wearable_data: WearableData | None = None
    personal_baseline: PersonalBaseline | None = None
    check_in: CheckIn | None = None


class Source(BaseModel):
    title: str
    organization: str
    url: str


class RecommendationResponse(BaseModel):
    topic: str
    recommendation: str
    why_this_may_help: str
    duration_minutes: int
    sources: list[Source]
    safety_note: str
    mode: str
    provider: str
    evidence: list[dict]
    limitations: list[str]
    status: Literal["green", "yellow", "unknown"]
    reasoning: list[str]
    data_quality: Literal["none", "partial", "good"]
    confidence: Literal["low", "medium", "high"]
    recommendation_id: str
    profile: dict
    priority: Literal["low", "medium", "high"]
    today_first_step: str


class FeedbackRequest(BaseModel):
    recommendation_id: str = Field(min_length=1, max_length=100)
    helpful: bool
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=500)


class SurveyRequest(BaseModel):
    main_goal: Literal["sleep", "stress", "energy", "movement", "nutrition", "general"]
    sleep_quality: int = Field(ge=1, le=5)
    stress_level: int = Field(ge=1, le=10)
    energy_level: int = Field(ge=1, le=10)
    time_available_minutes: int = Field(ge=5, le=60)
    preferences: list[str] = Field(default_factory=list, max_length=6)
    dietary_preferences: list[str] = Field(default_factory=list, max_length=6)


DB_PATH = Path(os.getenv("YANGSHENG_DB", "/app/data/feedback.db"))


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as db:
        db.execute("CREATE TABLE IF NOT EXISTS feedback (recommendation_id TEXT, helpful INTEGER, rating INTEGER, comment TEXT)")


init_db()


SAFETY_NOTE = (
    "General wellness education only. This is not medical advice, diagnosis, or treatment. "
    "Wearable measurements are estimates; if you have concerning symptoms or a health "
    "condition, consult a qualified healthcare professional."
)

@app.get("/health")
def health():
    return {"status": "ok", "service": "yangsheng", "version": app.version}


@app.get("/topics")
def topics():
    return {
        "topics": [
            {"id": "sleep", "label": "Sleep"},
            {"id": "stress", "label": "Stress"},
            {"id": "movement", "label": "Gentle movement"},
            {"id": "food", "label": "Food and meal ideas"},
        ]
    }


# Synthetic demo inputs appear in Swagger's Examples dropdown.
DEMO_EXAMPLES = {
    topic: {
        "summary": label + " (synthetic demo)",
        "description": "Fictional manually entered data, not connected device readings.",
        "value": {
            "topic": topic,
            "need": need,
            "time_available_minutes": minutes,
            "user_context": {"experience_level": "beginner", "preferences": []},
            "personal_baseline": {
                "avg_sleep_hours": 7.2, "avg_steps": 6800, "avg_recovery_score": 72,
            },
            "check_in": {
                "energy_level": 3, "stress_level": 8, "sleep_quality": 4,
                "goal": "feel better today",
            },
            "wearable_data": {
                "sleep_hours": 5.5, "steps": 4200,
                "resting_heart_rate_bpm": 62, "hrv_ms": 38,
                "recovery_score": 35,
            },
        },
    }
    for topic, label, need, minutes in [
        ("sleep", "Sleep", "I want a calmer bedtime after a busy day", 10),
        ("stress", "Stress", "I want a short relaxation break", 2),
        ("movement", "Movement", "I want a gentle movement break", 3),
        ("food", "Food", "I want to plan a simple meal", 5),
    ]
}


for name, example in list(DEMO_EXAMPLES.items()):
    import copy
    local_example = copy.deepcopy(example)
    local_example["summary"] = name.title() + " - Local AI (synthetic demo)"
    local_example["value"]["mode"] = "ai"
    DEMO_EXAMPLES[name + "_local_ai"] = local_example


@app.post("/recommend", response_model=RecommendationResponse)
def recommend(
    request: RecommendationRequest = Body(..., openapi_examples=DEMO_EXAMPLES),
):
    """Retrieve curated evidence; choose local templates or explicit opt-in AI generation."""
    duration = min(request.time_available_minutes, {
        "sleep": 10, "stress": 2, "movement": 5, "food": 5,
    }[request.topic])
    evidence = retrieve(request.topic, request.need + " " + " ".join(request.user_context.preferences))
    limitations = [
        "Small English-language curated corpus; lexical retrieval, not clinical validation.",
        "Duration is a practical time budget, not an evidence-based treatment dose.",
        "Device scores, HRV and resting heart rate are not clinically interpreted.",
    ]
    recommendation = {
        "sleep": f"Spend {duration} minutes preparing a quiet, dimly lit bedtime environment.",
        "stress": f"Try {duration} minutes of comfortable, slow breathing. Stop if uncomfortable.",
        "movement": f"If comfortable, take an easy {duration}-minute walk. Stop if unwell.",
        "food": f"Spend {duration} minutes planning a meal using familiar vegetables, whole grains or pulses that fit your dietary needs.",
    }[request.topic]
    status, reasoning = assess(request.wearable_data, request.topic)
    quality_inputs = [request.wearable_data, request.personal_baseline, request.check_in]
    filled = sum(value is not None for value in quality_inputs)
    data_quality = "none" if filled == 0 else "partial" if filled == 1 else "good"
    confidence = "low" if filled == 0 else "medium" if filled == 1 else "high"
    if request.personal_baseline and request.wearable_data:
        baseline = request.personal_baseline
        current = request.wearable_data
        if request.topic == "sleep" and current.sleep_hours is not None and baseline.avg_sleep_hours is not None:
            delta = current.sleep_hours - baseline.avg_sleep_hours
            reasoning.append(f"Sleep is {abs(delta):g} hours {'below' if delta < 0 else 'above'} your personal average.")
        if request.topic == "movement" and current.steps is not None and baseline.avg_steps is not None:
            delta = current.steps - baseline.avg_steps
            reasoning.append(f"Steps are {abs(delta):,} {'below' if delta < 0 else 'above'} your personal average.")
        if request.topic in {"sleep", "stress"} and current.recovery_score is not None and baseline.avg_recovery_score is not None:
            delta = current.recovery_score - baseline.avg_recovery_score
            reasoning.append(f"Recovery is {abs(delta):g} points {'below' if delta < 0 else 'above'} your personal average.")
    if request.check_in:
        if request.check_in.stress_level is not None and request.check_in.stress_level >= 8:
            reasoning.append("Your self-reported stress level is high; the suggestion stays gentle and optional.")
        if request.check_in.energy_level is not None and request.check_in.energy_level <= 3:
            reasoning.append("Your self-reported energy is low; consider a lighter activity today.")
    profile = {
        "goal": request.check_in.goal if request.check_in and request.check_in.goal else request.topic,
        "data_available": [name for name, value in {"wearable": request.wearable_data, "baseline": request.personal_baseline, "check_in": request.check_in}.items() if value is not None],
    }
    priority = "high" if status == "yellow" else "medium" if request.wearable_data else "low"
    today_first_step = {
        "sleep": f"Start a {duration}-minute wind-down routine tonight.",
        "stress": "Take a two-minute comfortable breathing reset.",
        "movement": "Take an easy five-minute walk if you feel well.",
        "food": "Plan one balanced next meal using familiar foods.",
    }[request.topic]
    if request.wearable_data and request.topic == "sleep" and request.wearable_data.sleep_hours is not None and request.wearable_data.sleep_hours < 6:
        recommendation = f"Spend {duration} minutes winding down tonight, dimming lights and choosing a quiet activity. Consider avoiding intense exercise late in the day."
    elif request.wearable_data and request.topic == "movement" and request.wearable_data.steps is not None and request.wearable_data.steps < 5000:
        recommendation = f"If you feel well, take an easy {duration}-minute walk or do gentle mobility near a stable support."
    why = evidence[0]["text"]
    if request.wearable_data:
        limitations.append("Wearable values are manually supplied estimates; no live device connection.")
        if request.wearable_data.sleep_hours is not None and request.topic == "sleep":
            why += f" You entered {request.wearable_data.sleep_hours:g} hours of sleep; one measurement does not establish sleep quality."
    if request.mode == "ai":
        if os.getenv("AI_PROVIDER", "ollama") == "openai" and not request.allow_external_processing:
            raise HTTPException(422, "AI mode sends the request to OpenAI. Set allow_external_processing=true only if you agree; use synthetic data for demos.")
        try:
            answer = generate(request.model_dump(exclude={"allow_external_processing"}), evidence, duration)
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from None
        except Exception:
            raise HTTPException(502, "AI generation failed or returned invalid evidence. No template was substituted.") from None
        recommendation, why = answer["recommendation"], answer["why_this_may_help"]
        evidence = [e for e in evidence if e["id"] in answer["source_ids"]]
        limitations.append("Citation IDs are checked; factual support still requires human evaluation.")
    else:
        limitations.append("Local template mode: free-text need ranks evidence but does not generate personalized advice.")
    sources = {e["url"]: Source(title=e["title"], organization=e["organization"], url=e["url"]) for e in evidence}
    return RecommendationResponse(
        topic=request.topic, recommendation=recommendation, why_this_may_help=why,
        duration_minutes=duration, sources=list(sources.values()), safety_note=SAFETY_NOTE,
        mode=request.mode, provider=os.getenv("AI_PROVIDER", "ollama") if request.mode == "ai" else "local_rules", evidence=evidence, limitations=limitations,
        status=status, reasoning=reasoning,
        data_quality=data_quality, confidence=confidence,
        recommendation_id=f"demo-{request.topic}-{duration}", profile=profile,
        priority=priority, today_first_step=today_first_step,
    )


@app.post("/feedback")
def submit_feedback(feedback: FeedbackRequest):
    """Persist lightweight prototype feedback in SQLite."""
    with sqlite3.connect(DB_PATH) as db:
        db.execute("INSERT INTO feedback VALUES (?, ?, ?, ?)", (feedback.recommendation_id, int(feedback.helpful), feedback.rating, feedback.comment))
        count = db.execute("SELECT COUNT(*) FROM feedback").fetchone()[0]
    return {"status": "recorded", "feedback_count": count}


@app.get("/feedback/summary")
def feedback_summary():
    with sqlite3.connect(DB_PATH) as db:
        row = db.execute("SELECT COUNT(*), AVG(helpful), AVG(rating) FROM feedback").fetchone()
    if not row[0]:
        return {"feedback_count": 0, "helpful_rate": None, "average_rating": None}
    return {
        "feedback_count": row[0], "helpful_rate": round(row[1], 2), "average_rating": round(row[2], 2),
    }


@app.post("/wearable/upload")
async def upload_wearable(file: UploadFile = File(...)):
    """Parse a CSV export with date and wearable summary columns."""
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(400, "Upload a CSV file")
    content = (await file.read()).decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(content)))
    if not rows:
        raise HTTPException(400, "CSV has no data rows")
    required = {"date", "sleep_hours", "steps", "recovery_score"}
    missing = required - set(rows[0])
    if missing:
        raise HTTPException(422, f"Missing CSV columns: {', '.join(sorted(missing))}")
    return {"status": "parsed", "rows": len(rows), "latest": rows[-1], "columns": list(rows[0])}


@app.post("/survey/recommend")
def survey_recommend(request: SurveyRequest):
    """Return a transparent, general-wellness plan from a short self-report survey."""
    goal_text = {
        "sleep": "better sleep", "stress": "stress relief", "energy": "more energy",
        "movement": "more movement", "nutrition": "healthier eating", "general": "general wellness",
    }[request.main_goal]
    routine = "Set aside 10 quiet minutes today: reduce notifications, relax your shoulders, and choose one small action you can repeat tomorrow."
    if request.sleep_quality <= 2:
        routine = "Use a gentle evening routine: dim lights, put screens away before bed, and do a quiet activity for 10 minutes."
    relaxation = "Try two minutes of comfortable breathing with a slightly longer exhale; stop if it feels uncomfortable."
    if request.stress_level >= 8:
        relaxation = "Take a short reset: sit comfortably, relax your shoulders, and breathe at a normal, comfortable pace for two minutes."
    movement = "If you feel well, take an easy five-minute walk or do gentle standing mobility near a stable support."
    food = "For your next meal, add one familiar fruit or vegetable and a protein source that fits your budget and dietary needs."
    if "vegetarian" in [item.lower() for item in request.dietary_preferences]:
        food = "For your next meal, try a vegetable, whole grain, and familiar vegetarian protein such as beans, lentils, tofu, or yogurt."
    return {
        "profile_summary": f"Your main goal is {goal_text}; your self-reported stress is {request.stress_level}/10 and energy is {request.energy_level}/10.",
        "profile": {"main_goal": goal_text, "stress_level": request.stress_level, "energy_level": request.energy_level, "sleep_quality": request.sleep_quality, "dietary_preferences": request.dietary_preferences},
        "priority": "high" if request.stress_level >= 8 or request.energy_level <= 3 else "medium",
        "today_first_step": relaxation if request.stress_level >= 8 else routine,
        "recommendations": {"food": food, "routine": routine, "relaxation": relaxation, "movement": movement},
        "time_available_minutes": request.time_available_minutes,
        "data_quality": "survey_only",
        "confidence": "medium",
        "safety_note": SAFETY_NOTE,
        "limitations": ["This is a self-report prototype, not a medical assessment.", "Recommendations are general and should be adapted to individual needs and comfort."],
    }
