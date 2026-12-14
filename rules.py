"""The rules engine. Plain code, no model. The agent's tools call these functions, and the answer key uses them for eligibility."""
import json, pathlib
H = pathlib.Path(__file__).parent
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

def load():
    return json.load(open(H / "data.json"))

def mins(day, hhmm):
    h, m = map(int, hhmm.split(":"))
    return DAYS.index(day) * 1440 + h * 60 + m

def span(s):
    return mins(s["day"], s["start"]), mins(s["day"], s["end"])

def hours(s):
    a, b = span(s)
    return (b - a) / 60

def week_hours(d, emp_id, exclude=None):
    return sum(hours(s) for s in d["shifts"] if s["employee_id"] == emp_id and s["id"] != exclude)

def get_shift(d, shift_id):
    return next((s for s in d["shifts"] if s["id"] == shift_id), None)

def get_emp(d, emp_id):
    return next((e for e in d["employees"] if e["id"] == emp_id), None)

def is_needed(d, shift_id):
    """True if removing the shift drops staffing for its role below the minimum at some point in the shift."""
    s = get_shift(d, shift_id)
    rule = d["policy"]["staffing_minimum"][s["role"]]
    a, b = span(s)
    wa, wb = mins(s["day"], rule["window"][0]), mins(s["day"], rule["window"][1])
    others = [span(o) for o in d["shifts"] if o["role"] == s["role"] and o["id"] != s["id"]]
    for t in range(max(a, wa), min(b, wb), 15):
        if sum(1 for x, y in others if x <= t < y) < rule["min"]:
            return True
    return False

def check(d, shift_id, emp_id):
    """Returns the list of rules the employee would break by taking the shift. R6 means overtime only."""
    s, e = get_shift(d, shift_id), get_emp(d, emp_id)
    a, b = span(s)
    broken = []
    if s["role"] not in e["roles"]:
        broken.append("R1")
    w = e["availability"].get(s["day"])
    if not w or mins(s["day"], w[0]) > a or mins(s["day"], w[1]) < b:
        broken.append("R2")
    mine = [o for o in d["shifts"] if o["employee_id"] == emp_id and o["id"] != shift_id]
    if any(span(o)[0] < b and a < span(o)[1] for o in mine):
        broken.append("R3")
    day_total = hours(s) + sum(hours(o) for o in mine if o["day"] == s["day"])
    if day_total > (8 if e["minor"] else 10):
        broken.append("R4")
    for o in mine:
        if o["day"] == s["day"]:
            continue
        x, y = span(o)
        gap = a - y if y <= a else x - b
        if 0 <= gap < 600:
            broken.append("R5")
            break
    if e["minor"] and b > mins(s["day"], "22:00"):
        broken.append("R7")
    if week_hours(d, emp_id) + hours(s) > 40:
        broken.append("R6")
    return broken

def candidates(d, shift_id):
    """Ranked candidates. 'eligible' break no rule. 'overtime_only' break only R6. 'excluded' lists the rest with reasons."""
    s = get_shift(d, shift_id)
    out = dict(shift=s, needed=is_needed(d, shift_id), eligible=[], overtime_only=[], excluded=[])
    for e in d["employees"]:
        if e["id"] == s["employee_id"]:
            continue
        br = check(d, shift_id, e["id"])
        row = dict(employee_id=e["id"], name=e["name"], week_hours=week_hours(d, e["id"]), hired=e["hired"], broken=br)
        if not br:
            out["eligible"].append(row)
        elif br == ["R6"]:
            out["overtime_only"].append(row)
        else:
            out["excluded"].append(row)
    key = lambda r: (r["week_hours"], r["hired"])
    out["eligible"].sort(key=key)
    out["overtime_only"].sort(key=key)
    return out

if __name__ == "__main__":
    import sys
    d = load()
    for sid in sys.argv[1:]:
        c = candidates(d, sid)
        print(sid, c["shift"]["day"], c["shift"]["start"], c["shift"]["end"], c["shift"]["role"], c["shift"]["employee_id"], "needed" if c["needed"] else "NOT NEEDED")
        print("  eligible:", [(r["employee_id"], r["week_hours"], r["hired"]) for r in c["eligible"]])
        print("  overtime:", [(r["employee_id"], r["week_hours"]) for r in c["overtime_only"]])
        print("  excluded:", [(r["employee_id"], r["week_hours"], r["broken"]) for r in c["excluded"] if r["broken"] != ["R1"]])

def validate(d):
    """Checks that the base schedule itself breaks no rule."""
    bad = []
    for s in d["shifts"]:
        br = [r for r in check(d, s["id"], s["employee_id"]) if r != "R6"]
        if br:
            bad.append((s["id"], s["employee_id"], br))
    for e in d["employees"]:
        if week_hours(d, e["id"]) > 40:
            bad.append(("week", e["id"], week_hours(d, e["id"])))
    return bad
