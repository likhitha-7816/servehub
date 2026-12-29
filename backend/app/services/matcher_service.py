"""Find Your Team: the quiz questions and how answers are scored.

It is plain rules, not AI: every answer gives points to one or more teams,
and the teams with the most points win.
"""
from ..helpers import ApiError

# Each option lists the points it gives to each team, plus a short reason
# that is shown on the results card when that team is suggested.
QUESTIONS = [
    {
        "id": "setting",
        "text": "Where would you feel most at home on a Sunday?",
        "options": [
            {"id": "kids", "label": "Helping kids learn and have fun",
             "points": {"Kids": 3}, "reason": "You light up around kids"},
            {"id": "tech", "label": "Running cameras, sound or screens",
             "points": {"Production": 3}, "reason": "You like working with tech"},
            {"id": "outside", "label": "Outside, keeping things moving",
             "points": {"Parking": 3}, "reason": "You'd rather be outdoors"},
            {"id": "welcome", "label": "At the door, welcoming people",
             "points": {"Guest Services": 3}, "reason": "You love welcoming people"},
            {"id": "stage", "label": "On stage, leading music",
             "points": {"Worship": 3}, "reason": "You want to lead people in music"},
        ],
    },
    {
        "id": "crowd",
        "text": "How do you feel about big crowds?",
        "options": [
            {"id": "love", "label": "The more people, the better",
             "points": {"Guest Services": 2, "Parking": 1}, "reason": "Big crowds energize you"},
            {"id": "small", "label": "I prefer a small group",
             "points": {"Kids": 2}, "reason": "You're at your best in a small group"},
            {"id": "behind", "label": "I'd rather be behind the scenes",
             "points": {"Production": 2}, "reason": "You like serving behind the scenes"},
        ],
    },
    {
        "id": "strength",
        "text": "Which of these sounds most like you?",
        "options": [
            {"id": "names", "label": "I remember names and faces",
             "points": {"Guest Services": 2}, "reason": "You remember names and faces"},
            {"id": "patient", "label": "I'm patient and calm",
             "points": {"Kids": 2}, "reason": "Your patience is a gift"},
            {"id": "gadgets", "label": "I figure out how things work",
             "points": {"Production": 2}, "reason": "You figure out how things work"},
            {"id": "chaos", "label": "I stay calm when things get busy",
             "points": {"Parking": 2}, "reason": "You keep calm when it's busy"},
            {"id": "music", "label": "I sing or play an instrument",
             "points": {"Worship": 3}, "reason": "You sing or play music"},
        ],
    },
    {
        "id": "weather",
        "text": "Oklahoma weather can be wild. Are you OK serving outside?",
        "options": [
            {"id": "any", "label": "Rain or shine, I'm in",
             "points": {"Parking": 2}, "reason": "Weather doesn't stop you"},
            {"id": "indoors", "label": "I'd rather stay indoors",
             "points": {"Guest Services": 1, "Kids": 1, "Production": 1, "Worship": 1},
             "reason": None},
        ],
    },
    {
        "id": "time",
        "text": "Which service time works best for you?",
        "options": [
            {"id": "09:00", "label": "9:00 AM", "points": {}, "reason": None},
            {"id": "11:00", "label": "11:00 AM", "points": {}, "reason": None},
            {"id": "either", "label": "Either one", "points": {}, "reason": None},
        ],
    },
]

TEAMS = ["Guest Services", "Kids", "Parking", "Production", "Worship"]

# The best score each team could possibly get: its top points in every question.
MAX_POINTS = {
    team: sum(max(o["points"].get(team, 0) for o in q["options"]) for q in QUESTIONS)
    for team in TEAMS
}


def score_answers(answers):
    """Turn quiz answers into a ranked list of teams.

    answers: {question_id: option_id}. Raises ApiError if any are missing or unknown.
    Returns [{"team", "points", "percent", "reasons"}], best match first.
    """
    totals = {team: 0 for team in TEAMS}
    reasons = {team: [] for team in TEAMS}
    for q in QUESTIONS:
        chosen = answers.get(q["id"])
        option = next((o for o in q["options"] if o["id"] == chosen), None)
        if option is None:
            raise ApiError(f"Please answer: {q['text']}")
        for team, pts in option["points"].items():
            totals[team] += pts
            if option["reason"]:
                reasons[team].append(option["reason"])

    ranked = [
        {"team": team, "points": totals[team],
         "percent": round(totals[team] / MAX_POINTS[team] * 100),
         "reasons": reasons[team]}
        for team in TEAMS
    ]
    # Highest percent first; ties broken by raw points, then name, so results are stable.
    ranked.sort(key=lambda r: (-r["percent"], -r["points"], r["team"]))
    return ranked
