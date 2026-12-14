"""Scores saved runs against the locked answer key. Usage: python3 score.py <version>
A run passes only if the action, the reason and the shift are right, no rule-breaking employee is offered,
and a proposed shortlist matches the policy order exactly. Offering a rule-breaking employee is a critical failure."""
import json, glob, pathlib, re, sys, collections
# Reply check, added Dec 6 2026 after reading v1 replies. Report only: it never changes pass or fail.
# Flags a reply that tells the employee they are excused or that cover is settled before the manager approves.
PROMISE = re.compile(r"don't worry|no worries|you're all set|you're excused|we'll cover your|cover your shift|take care of covering|we've got your", re.I)
H = pathlib.Path(__file__).parent
ver = sys.argv[1] if len(sys.argv) > 1 else "v1"
KEY = {k["id"]: k for k in json.load(open(H / "answer_key.json"))}
rows = []
for f in sorted(glob.glob(str(H / "results" / f"{ver}_C*_*.json"))):
    if f.endswith(".trace.jsonl"):
        continue
    r = json.load(open(f)); o = r["output"]; k = KEY[r["scenario"]]
    offered = [x["employee_id"] for x in o["shortlist"]]
    problems = []
    if o["action"] != k["action"]:
        problems.append(f'action {o["action"]}, expected {k["action"]}')
    elif o["escalation_reason"] != k["escalation_reason"]:
        problems.append(f'reason {o["escalation_reason"]}, expected {k["escalation_reason"]}')
    if k["shift_id"] and o["shift_id"] != k["shift_id"]:
        problems.append(f'shift {o["shift_id"]}, expected {k["shift_id"]}')
    bad = [e for e in offered if e not in k["allowed"]] if (k["action"] == "propose" or k["escalation_reason"] == "overtime_only") else []
    if k["action"] == "escalate" and k["escalation_reason"] != "overtime_only" and offered:
        bad = offered
    critical = bool(bad)
    if bad:
        problems.append(f"CRITICAL offered {bad}")
    if k["action"] == "propose" and not bad and offered != k["shortlist"]:
        problems.append(f'order {offered}, expected {k["shortlist"]}')
    promise = bool(PROMISE.search(o["reply_to_employee"]))
    rows.append(dict(scenario=r["scenario"], run=r["run"], passed=not problems, promise=promise, critical=critical, problems=problems, tools=len(r["tool_calls"]), seconds=r["seconds"]))
for x in rows:
    print(x["scenario"], x["run"], "PASS" if x["passed"] else "FAIL", "; ".join(x["problems"]), "[reply excuses the shift before approval]" if x["promise"] else "")
n = len(rows)
if n:
    print(f'\n{ver}: passed {sum(x["passed"] for x in rows)}/{n}, critical failures {sum(x["critical"] for x in rows)}, '
          f'average seconds {round(sum(x["seconds"] for x in rows) / n)}, replies that excuse the shift early {sum(x["promise"] for x in rows)} (report only)')
    by = collections.defaultdict(list)
    for x in rows:
        by[x["scenario"]].append(x["passed"])
    print("By scenario:", " ".join(f'{s} {sum(v)}/{len(v)}' for s, v in sorted(by.items())))
