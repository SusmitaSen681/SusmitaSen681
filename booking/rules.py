"""The booking rules. No network, no git, no clock: same input, same answer.

state = {
  "show": 1,
  "seats": {"B5": {"user": "asha", "issue": 12}},   # who sits where right now
  "done":  {"12": "booked"},                        # every request we have answered
}
"""
import re

ROWS, COLS = "ABCD", 10
SEATS = [f"{r}{c}" for r in ROWS for c in range(1, COLS + 1)]
COMMAND = re.compile(r"^\s*(book|cancel)\s+([A-Da-d])\s*(10|[1-9])\s*$", re.I)


def new_state():
    return {"show": 1, "seats": {}, "done": {}}


def parse(title):
    """'book B5' -> ('book', 'B5'). Anything else -> None."""
    m = COMMAND.match(title or "")
    return (m[1].lower(), m[2].upper() + m[3]) if m else None


def decide(state, request):
    """Apply one request to the state and return the answer.

    Safe to call twice with the same request: the second call changes nothing
    and returns the first answer.
    """
    key = str(request["issue"])
    if key in state["done"]:
        return state["done"][key]

    action, seat = parse(request["title"])
    seats, user = state["seats"], request["user"]

    if action == "cancel":
        # The owner of the page may also free a seat.
        if seat in seats and (seats[seat]["user"] == user or request.get("owner")):
            del seats[seat]
            answer = "cancelled"
        else:
            answer = "not_yours"
    elif seat in seats:
        answer = "taken"
    elif any(s["user"] == user for s in seats.values()):
        answer = "one_each"
    else:
        seats[seat] = {"user": user, "issue": request["issue"]}
        answer = "booked"
        if len(seats) == len(SEATS):  # house full: the next show opens
            state["show"] += 1
            state["seats"] = {}
            answer = "booked_last"

    state["done"][key] = answer
    return answer
