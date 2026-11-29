"""Supported role presets and question budgets for short practice sessions."""

DURATION_OPTIONS = [10, 15, 30]

# Presets use the existing question catalog. A topic narrows the spoken interview.
ROLE_PRESETS = [
    {"id": "frontend", "label": "Frontend / React developer", "domain": "Frontend", "topic": "react"},
    {"id": "backend", "label": "Backend / API developer", "domain": "Backend", "topic": "rest-apis"},
    {"id": "full-stack", "label": "Full-stack developer", "domain": "Software Engineering"},
    {"id": "data-analyst", "label": "Data analyst", "domain": "Data Science", "topic": "sql"},
    {"id": "data-scientist", "label": "Data scientist", "domain": "Data Science"},
    {"id": "ml-engineer", "label": "Machine learning engineer", "domain": "ML Engineering", "topic": "machine-learning"},
    {"id": "qa", "label": "QA / test automation engineer", "domain": "QA", "topic": "unit-testing"},
    {"id": "devops", "label": "DevOps / cloud engineer", "domain": "DevOps", "topic": "ci-cd"},
    {"id": "security", "label": "Application security engineer", "domain": "Security", "topic": "application-security"},
    {"id": "mobile", "label": "Mobile developer", "domain": "Mobile"},
    {"id": "product", "label": "Product manager", "domain": "Product Management"},
]


def questions_for_duration(questions, minutes, coding_only=False):
    """Keep a useful mix of rounds while reducing the work to a practice budget.

    Duration is a pacing target, so unfinished work is never discarded on a clock.
    Return the original ordering and identifiers for all selected questions.
    """
    if minutes is None:
        return questions
    exercises = [question for question in questions if question.get("hands_on")]
    coding_limit = {10: 1, 15: 2, 30: 3}[minutes]
    if coding_only:
        return exercises[:coding_limit]

    spoken = [question for question in questions if not question.get("hands_on")]
    if exercises:
        coding_limit = 2 if minutes == 30 else 1
        spoken_budget = {10: 3, 15: 4, 30: 8}[minutes]
    else:
        spoken_budget = {10: 4, 15: 6, 30: 10}[minutes]
    if len(spoken) <= spoken_budget:
        selected = {question["id"] for question in spoken}
    else:
        # Prioritize content and a closing reflection before optional introductions.
        groups = [
            ("expertise", [question for question in spoken if question["round"] in {"technical", "calibration", "coding"}]),
            ("behavioral", [question for question in spoken if question["round"] == "behavioral"]),
            ("reflection", [question for question in spoken if question["round"] == "final"]),
            ("experience", [question for question in spoken if question["round"] == "hr"]),
            ("introduction", [question for question in spoken if question["round"] == "screening"]),
        ]
        selected = set()
        # One question from each relevant round, then fill with technical/HR depth.
        for _, group in groups:
            if group and len(selected) < spoken_budget:
                selected.add(group[0]["id"])
        for _, group in groups:
            for question in group[1:]:
                if len(selected) < spoken_budget:
                    selected.add(question["id"])
    selected.update(question["id"] for question in exercises[:coding_limit])
    return [question for question in questions if question["id"] in selected]
