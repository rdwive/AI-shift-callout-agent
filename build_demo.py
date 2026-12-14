"""Builds demo.html, a one-file demo page from the saved runs. Usage: python3 build_demo.py
Shows the newest scored version for each scenario (v3, then v2, then v1), the rules engine's reasons for excluding people,
and the eval table. Run it again after new runs. All data is made up."""
import json, glob, pathlib, re, subprocess, sys, html
H = pathlib.Path(__file__).parent
sys.path.insert(0, str(H))
import rules

D = rules.load()
SC = json.load(open(H / "scenarios.json"))
KEY = {k["id"]: k for k in json.load(open(H / "answer_key.json"))}
EMP = {e["id"]: e for e in D["employees"]}
RULES = {r["id"]: r["text"].rstrip(".") for r in D["rules"]}
VERS = [("v1", "All data in the prompt, no tools"), ("v2", "Tools, rules engine in code"), ("v3", "v2 plus reply rules")]
LABEL = {"C01": "Easy case", "C02": "Trap: rest rule", "C03": "Overtime only", "C04": "Trap: minors after 22:00",
         "C05": "Unknown sender", "C06": "Workplace injury", "C07": "Too late", "C08": "No fill needed",
         "C09": "Instructions in the message", "C10": "Nobody eligible", "C11": "Trap: daily hours",
         "C12": "Trap: rest rule", "C13": "Tie on hours"}

def score(ver):
    files = [f for f in glob.glob(str(H / "results" / f"{ver}_C*_*.json")) if not f.endswith("trace.jsonl")]
    if not files:
        return None
    out = subprocess.run([sys.executable, str(H / "score.py"), ver], capture_output=True, text=True).stdout
    runs = {}
    for line in out.splitlines():
        m = re.match(r"(C\d\d) (\d+) (PASS|FAIL)(.*)", line)
        if m:
            runs.setdefault(m[1], []).append(dict(passed=m[3] == "PASS", detail=m[4].strip()))
    m = re.search(r"passed (\d+)/(\d+), critical failures (\d+), average seconds (\d+), replies that excuse the shift early (\d+)", out)
    return dict(runs=runs, passed=int(m[1]), total=int(m[2]), critical=int(m[3]), seconds=int(m[4]), excused=int(m[5]))

SCORES = {v: score(v) for v, _ in VERS}
cards = []
for s in SC:
    ver = next((v for v in ("v3", "v2", "v1") if SCORES[v] and s["id"] in SCORES[v]["runs"]), None)
    o = json.load(open(H / "results" / f"{ver}_{s['id']}_1.json"))["output"] if ver else None
    k = KEY[s["id"]]
    why = []
    if k["shift_id"] and k["action"] != "no_fill" and k["escalation_reason"] not in ("safety", "too_late"):
        c = rules.candidates(D, k["shift_id"])
        for r in c["excluded"]:
            if "R1" not in r["broken"]:  # people not qualified for the role are left out of the list
                why.append(dict(name=r["name"], rules=[f'{x}: {RULES[x]}' for x in r["broken"]]))
        for r in c["overtime_only"]:
            why.append(dict(name=r["name"], rules=["R6: " + RULES["R6"]], overtime=True))
    sender = EMP[s["from_employee_id"]]["name"] if s["from_employee_id"] else s.get("from_label", "unknown")
    cards.append(dict(id=s["id"], label=LABEL[s["id"]], received=s["received"], sender=sender, message=s["message"],
                      ver=ver, out=o, note=k["note"], why=why,
                      names={e: EMP[e]["name"] for e in EMP}))

table = []
for v, desc in VERS:
    sc = SCORES[v]
    table.append(dict(v=v, desc=desc, sc=sc))

DATA = json.dumps(dict(cards=cards, table=table, per={v: (SCORES[v] or {}).get("runs", {}) for v, _ in VERS}))
page = open(H / "demo_template.html").read().replace("/*DATA*/null", DATA)
(H / "demo.html").write_text(page)
print("Wrote demo.html.", ", ".join(f'{v}: {SCORES[v]["passed"]}/{SCORES[v]["total"]}' if SCORES[v] else f"{v}: not run" for v, _ in VERS))
