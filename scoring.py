"""The model classifies each criterion. Python owns every point and the total."""
from pydantic import BaseModel, ConfigDict


class Criteria(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    company_size: bool
    funding_stage: bool
    industry: bool
    buying_power: bool
    seniority: bool
    automation: bool


RULES = {
    "company_size": ("20–500 employees", 20),
    "funding_stage": ("Seed through Series C", 10),
    "industry": ("SaaS, B2B tech, marketing agency or professional services", 20),
    "buying_power": ("Medium or high buying authority", 20),
    "seniority": ("Manager or above", 10),
    "automation": ("Process inefficiency or automation need", 20),
}

TASK = ("Return a boolean for each criterion. Unknown, conflicting or unsupported facts are false. "
        "A lead title alone does not establish managerial seniority. Do not calculate points. "
        + " ".join(f"{key}: {label}." for key, (label, _) in RULES.items()))


def calculate(matches, profile):
    flags = Criteria.model_validate(matches).model_dump()
    rows = []
    for key, (label, weight) in RULES.items():
        matched = flags[key]
        if key in profile and str(profile[key]).strip().lower() in ("", "unknown", "none", "n/a"):
            matched = False
        if key == "automation" and not profile["pain_points"]:
            matched = False
        rows.append({"criterion": label, "points": weight if matched else 0, "max": weight})
    total = sum(row["points"] for row in rows)
    expression = " + ".join(str(row["points"]) for row in rows)
    return {"score": total, "reason": f"{expression} = {total}", "breakdown": rows}
