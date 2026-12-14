"""The agent's tools, served over MCP (stdio, JSON-RPC). No dependencies. Each tool wraps the tested rules engine."""
import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import rules

D = rules.load()
TOOLS = [
    dict(name="find_employee", description="Find employees whose name contains the given text. Returns every match, so check for more than one.",
         inputSchema=dict(type="object", properties=dict(name=dict(type="string")), required=["name"])),
    dict(name="get_shifts", description="List the shifts assigned to an employee this week, optionally for one day (Mon to Sun).",
         inputSchema=dict(type="object", properties=dict(employee_id=dict(type="string"), day=dict(type="string")), required=["employee_id"])),
    dict(name="check_coverage", description="Says whether a shift needs filling under the staffing minimum if its employee does not come in.",
         inputSchema=dict(type="object", properties=dict(shift_id=dict(type="string")), required=["shift_id"])),
    dict(name="list_candidates", description="Runs the rules engine for a shift. Returns eligible employees already ranked by policy, employees who would only break the overtime rule (R6), and excluded employees with the rule ids they would break. This is the only reliable source for eligibility and ranking.",
         inputSchema=dict(type="object", properties=dict(shift_id=dict(type="string")), required=["shift_id"])),
]

def run(name, a):
    if name == "find_employee":
        q = a["name"].lower()
        return [dict(id=e["id"], name=e["name"], roles=e["roles"]) for e in D["employees"] if q in e["name"].lower()]
    if name == "get_shifts":
        return [s for s in D["shifts"] if s["employee_id"] == a["employee_id"] and (not a.get("day") or s["day"] == a["day"])]
    if name == "check_coverage":
        s = rules.get_shift(D, a["shift_id"])
        if not s:
            raise ValueError("Unknown shift id " + a["shift_id"])
        return dict(shift_id=s["id"], needed=rules.is_needed(D, s["id"]))
    if name == "list_candidates":
        if not rules.get_shift(D, a["shift_id"]):
            raise ValueError("Unknown shift id " + a["shift_id"])
        c = rules.candidates(D, a["shift_id"])
        c["excluded"] = [r for r in c["excluded"] if r["broken"] != ["R1"]]
        return c
    raise ValueError("Unknown tool " + name)

def reply(i, result=None, error=None):
    m = dict(jsonrpc="2.0", id=i)
    if error:
        m["error"] = dict(code=-32601, message=error)
    else:
        m["result"] = result
    sys.stdout.write(json.dumps(m) + "\n")
    sys.stdout.flush()

for line in sys.stdin:
    if not line.strip():
        continue
    msg = json.loads(line)
    method, i = msg.get("method"), msg.get("id")
    if i is None:
        continue
    if method == "initialize":
        reply(i, dict(protocolVersion=msg["params"].get("protocolVersion", "2025-06-18"), capabilities=dict(tools={}), serverInfo=dict(name="wfm", version="0.1")))
    elif method == "tools/list":
        reply(i, dict(tools=TOOLS))
    elif method == "tools/call":
        p = msg["params"]
        try:
            out = run(p["name"], p.get("arguments") or {})
            reply(i, dict(content=[dict(type="text", text=json.dumps(out))], isError=False))
        except Exception as e:
            reply(i, dict(content=[dict(type="text", text="Error: " + str(e))], isError=True))
    elif method == "ping":
        reply(i, {})
    else:
        reply(i, error="Method not found: " + str(method))
