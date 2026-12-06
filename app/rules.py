"""Deterministic, explainable wellness rules for the MVP."""


def assess(data, topic):
    """Return a status and evidence-based reasons without making a diagnosis."""
    reasons = []
    if data is None:
        return "unknown", ["No wearable values were supplied; the suggestion uses general guidance."]
    if topic == "sleep" and data.sleep_hours is not None:
        if data.sleep_hours < 6:
            reasons.append(f"Sleep duration ({data.sleep_hours:g} hours) is below the demo target of 6 hours.")
        elif data.sleep_hours >= 7:
            reasons.append(f"Sleep duration ({data.sleep_hours:g} hours) meets the demo target of 7 hours.")
    if topic == "movement" and data.steps is not None:
        if data.steps < 5000:
            reasons.append(f"Step count ({data.steps:,}) is relatively low for this demo.")
        else:
            reasons.append(f"Step count ({data.steps:,}) indicates some activity today.")
    if topic in {"sleep", "stress"} and data.recovery_score is not None:
        if data.recovery_score < 60:
            reasons.append(f"Recovery score ({data.recovery_score}) is below the demo threshold of 60.")
    if topic == "stress" and data.resting_heart_rate_bpm is not None:
        if data.resting_heart_rate_bpm >= 80:
            reasons.append("Resting heart rate is elevated relative to this demo threshold; it is not interpreted clinically.")
    if not reasons:
        reasons.append("The supplied values do not trigger a specific demo rule.")
    status = "yellow" if any("below" in r or "low" in r or "elevated" in r for r in reasons) else "green"
    return status, reasons
