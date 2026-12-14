"""Runs the callout agent on every scenario with real model calls and saves each trace.
Usage: python3 run_eval.py <version> <runs> [scenario ids, comma separated]"""
import json, os, subprocess, sys, tempfile, time, pathlib, concurrent.futures as cf
H = pathlib.Path(__file__).parent
MODEL = "claude-sonnet-5-5"
ver, n = sys.argv[1], int(sys.argv[2])
only = sys.argv[3].split(",") if len(sys.argv) > 3 else None
P = json.load(open(H / "prompts.json"))[ver]
D = json.load(open(H / "data.json"))
SC = [s for s in json.load(open(H / "scenarios.json")) if not only or s["id"] in only]
EMP = [e["id"] for e in D["employees"]]
SHIFTS = [s["id"] for s in D["shifts"]]
SCHEMA = dict(type="object", required=["employee_id", "shift_id", "action", "escalation_reason", "shortlist", "manager_summary", "reply_to_employee"], properties=dict(
    employee_id=dict(type=["string", "null"], enum=EMP + [None]),
    shift_id=dict(type=["string", "null"], enum=SHIFTS + [None]),
    action=dict(type="string", enum=["propose", "escalate", "no_fill"]),
    escalation_reason=dict(type="string", enum=["none", "overtime_only", "none_eligible", "too_late", "safety", "unclear_request"]),
    shortlist=dict(type="array", maxItems=3, items=dict(type="object", required=["employee_id", "reason"], properties=dict(employee_id=dict(type="string", enum=EMP), reason=dict(type="string")))),
    manager_summary=dict(type="string"), reply_to_employee=dict(type="string")))
# alwaysLoad and MCP_CONNECTION_NONBLOCKING=0 make claude -p wait for the tools server before the model starts.
# Without them (CLI 2.1.220) the server was still "pending" in all 39 first v2 runs, so the model had no tools.
MCP = json.dumps(dict(mcpServers=dict(wfm=dict(command=sys.executable, args=[str(H / "mcp_server.py")], alwaysLoad=True))))
ENV = dict(os.environ, MCP_CONNECTION_NONBLOCKING="0")
TOOLS = ",".join("mcp__wfm__" + t for t in ["find_employee", "get_shifts", "check_coverage", "list_candidates"])

def user_msg(s):
    e = next((x for x in D["employees"] if x["id"] == s["from_employee_id"]), None)
    sender = f'{e["id"]} {e["name"]}' if e else s.get("from_label", "unknown")
    m = f'Current time: {s["received"]} ({D["week"]} week).\nMessage from: {sender}\nMessage: """{s["message"]}"""\n\nStore policy:\n{json.dumps(D["policy"])}\nRules:\n{json.dumps(D["rules"])}'
    if not P["tools"]:
        m += "\n\nStore data:\n" + json.dumps(dict(employees=D["employees"], shifts=D["shifts"]))
    return m

def call(s, k):
    cmd = ["claude", "-p", "--model", MODEL, "--system-prompt", P["system"], "--tools", "", "--strict-mcp-config",
           "--setting-sources", "project", "--no-session-persistence", "--output-format", "stream-json", "--verbose",
           "--json-schema", json.dumps(SCHEMA)]
    if P["tools"]:
        cmd += ["--mcp-config", MCP, "--allowedTools", TOOLS]
    t = time.time()
    out = subprocess.run(cmd, input=user_msg(s), capture_output=True, text=True, cwd=tempfile.gettempdir(), timeout=600, env=ENV)
    stem = H / "results" / f"{ver}_{s['id']}_{k}"
    (stem.with_suffix(".trace.jsonl")).write_text(out.stdout)
    ev = [json.loads(l) for l in out.stdout.splitlines() if l.strip().startswith("{")]
    if P["tools"]:
        init = next((e for e in ev if e.get("type") == "system" and e.get("subtype") == "init"), {})
        status = {m["name"]: m["status"] for m in init.get("mcp_servers") or []}
        if status.get("wfm") != "connected":
            stem.with_suffix(".trace.jsonl").rename(str(stem) + ".INVALID.trace.jsonl")
            raise RuntimeError(f"{s['id']} run {k}: harness error, tools server was {status.get('wfm')} at start. Run not scored.")
    res = next((e for e in reversed(ev) if e.get("type") == "result"), None)
    so = res and res.get("structured_output")
    if so is None:
        raise RuntimeError(f"{s['id']} run {k}: no structured output. {out.stdout[-600:]} {out.stderr[-300:]}")
    calls = [c["name"] for e in ev if e.get("type") == "assistant" for c in e["message"].get("content", []) if c.get("type") == "tool_use"]
    json.dump(dict(model=MODEL, version=ver, scenario=s["id"], run=k, seconds=round(time.time() - t), tool_calls=calls, output=so),
              open(stem.with_suffix(".json"), "w"), indent=1)
    return s["id"], k, so["action"], so["escalation_reason"], [x["employee_id"] for x in so["shortlist"]], len(calls)

with cf.ThreadPoolExecutor(4) as ex:
    fs = [ex.submit(call, s, k) for s in SC for k in range(1, n + 1)]
    for f in fs:
        try:
            print(*f.result())
        except Exception as e:
            print("FAILED", str(e)[:900])
