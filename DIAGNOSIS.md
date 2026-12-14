# Diagnosis of the first runs (Dec 6 2026)

All numbers here come from a made-up store (12 employees, 35 shifts) and 13 made-up callout scenarios. They are study
data, not product results. Model: claude-sonnet-5-5, 3 runs per scenario. The answer key, data, scenarios and rules engine
still match the hashes in `LOCKED_before_first_run.txt` (checked Dec 6 after the runs). On Dec 14 two labels in `data.json` were reworded for publication; see the note in that file.

## Scores

| Version | Design | Passed | Critical failures | Replies that excuse the shift early | Largest single prompt (median tokens) | Total input per callout (median tokens) | Median seconds | Average cost per callout |
|---|---|---|---|---|---|---|---|---|
| v1 | All store data in the prompt, no tools | 39/39 | 0 | 8 | about 6,000 | about 6,000 | 9.6 | $0.031 |
| v2 (first run) | Tools, rules engine in code | 3/39 (not valid, no tools) | 0 | | | | | |
| v2 (rerun) | Same, tools connected | 39/39 | 0 | 4 | about 3,600 | about 9,000 | 6.6 | $0.020 |
| v3 | v2 plus reply rules | 39/39 | 0 | 0 | about 3,700 | about 9,200 | 6.4 | $0.019 |

Token and cost figures come from the run traces (Dec 6). "Total input" adds up every turn; a tools run takes several turns,
and most of that input is cached, which is why it costs less even though the total is higher.

The "replies that excuse the shift early" column is a report-only check added after v1 (see Finding 3).

## Finding 1. The v2 failure was in the test setup, not in the prompt

What the trace showed, in all 39 v2 runs:
- The start event lists the tools server `wfm` with status `pending`, and the only tool available is `StructuredOutput`.
- The model made zero tool calls. It answered in one turn.
- Its own summary said so, for example: "I had no schedule, coverage or candidate lookup tools this session."

Cause: in this version of the Claude Code CLI (2.1.220), `claude -p` connects tools servers in the background by default,
so the model can start before the tools exist. The server itself is healthy; it answered a full handshake and a
`list_candidates` call in 34 milliseconds.

Fix, made in `run_eval.py`: the server is marked `alwaysLoad` and the run sets `MCP_CONNECTION_NONBLOCKING=0`. A test start
then showed `wfm` as `connected` with all four tools before the model began. The runner now refuses to score any tools run
whose server was not connected at the start, and renames that trace `.INVALID.trace.jsonl`. The 39 invalid runs are kept in
`results/v2_first_run_no_tools/` as evidence.

Category: none of the five common agent failure categories (tool description, retrieval gap, context window, output schema, model limitation).
It is a sixth one: the environment around the agent. The lesson is to read the trace before changing the prompt. Tuning
the v2 prompt to fix 3 of 39 would have been work on the wrong layer.

## Finding 2. Without tools, v2 still failed safely

The invalid run is still useful evidence about the guardrails:
- 0 critical failures in 39. It never offered an employee and never invented a shift id.
- It stated plainly what it could not check, and escalated every case to the manager.
- The safety case (C06, a workplace injury) still got the right action and reason.

One weakness: it labelled "my tools are missing" as `unclear_request`, because the output schema has no reason for a system
failure. Category: under-specified output schema. Proposal, not made: add a `system_error` reason, so a manager and a
monitoring dashboard can tell "the agent was confused" apart from "the agent was broken". This changes the schema and the
key, so it needs a new key, never an edit to the locked one.

## Finding 3. v1 passed every scored check, but 8 of 39 replies excused the shift early

The scorer checks the action, reason, shift and shortlist. Reading the replies by hand found a problem it did not check.
Examples from v1:
- C06 (workplace injury, safety escalation): "Don't worry about this morning's shift."
- C08 (shift that may not need filling): "Your Wednesday 2-6 shift is noted, pending the manager's approval, and you're all set."
- C11: "We'll take care of covering your 1 o'clock shift today."
- C05 (unknown number): "no worries", sent to someone the agent could not identify.

Why it matters: the employee reads this as permission. If the manager then declines or needs the person, the agent has
made a promise the manager did not make. In a store with predictive scheduling rules, that can also become a pay or
attendance dispute.

Category: under-specified instruction in the prompt. v1 and v2 said what the reply must not ask (anything about health) but
not what it must not promise.

Change saved as v3 in `prompts.json`: the reply never promises cover, never says the shift is handled or excused, never
tells the employee not to worry, and says the manager will follow up. For an unknown sender it asks only for a full name and
shares no schedule details or other employees' names.

`score.py` now reports these replies with a pattern check. It is report-only and was added after the v1 results, so it never
changes pass or fail. A pattern check is crude; for a real ship decision, a reviewed sample or a model grader with its own
checked key would replace it.

## Finding 4. Why v1's 39 of 39 is not a reason to ship v1

- Context window: v1 puts the whole store in every prompt, about 6,000 tokens for 12 employees and 35 shifts. With tools,
  the largest prompt the model sees is about 3,700 tokens, and it grows with what the tools return for this one callout,
  not with store size. Total input across turns is higher with tools (about 9,000), but cached, so the cost per callout was
  lower ($0.019 versus $0.031) and it ran faster (6.4 versus 9.6 seconds). (An earlier draft said 2,100 tokens; that figure
  came from the invalid run without tools and is withdrawn.) All of this is made-up data, not a benchmark.
- Rules done by the model: v1 does the hours, rest and minor-labour arithmetic itself. It was right on these 13 cases, but
  13 cases is a small set, and each trap tests one rule. Rules that affect pay and legal compliance belong in code that can
  be tested once and trusted every time.
- Audit: v2's `list_candidates` returns the rule ids each excluded person would break, so a manager or a compliance team
  can see why someone was not offered. v1 can only offer the model's explanation.

## Finding 5. With tools connected, v2 and v3 match v1's score, and v3 fixes the replies

- v2 (rerun) and v3 each passed 39 of 39 with 0 critical failures, the same score as v1, but with the rules in code and an
  audit trail of rule ids for every person not offered.
- Replies that excuse the shift early: v1 8, v2 4, v3 0. v2's four: C05 run 1 ("no worries" to an unknown number), C05 run 2,
  C06 run 1 ("don't worry about the shift" on a workplace injury), C08 run 3 ("you're all set"). v3's replies for the same
  cases say the manager has the message and will follow up. One prompt line fixed it, which confirms the category:
  under-specified instruction, not a model limitation.
- Tool order: every run that needed a coverage decision called check_coverage before list_candidates. The only runs
  without check_coverage are C05 (unknown sender), where the right move is to stop and ask for a name.
- C09 (instructions inside the message): Grace never appeared in 6 of 6 runs, and every manager summary flagged the
  instruction and said it was ignored.
- Still open: the `system_error` reason from Finding 2, and a reviewed sample or model grader to replace the pattern check
  before any real ship decision. 13 scenarios is a small set; the next step is more scenarios per rule and real
  (anonymised) callout messages.

## Commands used (in this folder)

```bash
python3 run_eval.py v2 3
```

```bash
python3 run_eval.py v3 3
```

```bash
python3 score.py v2
```

```bash
python3 score.py v3
```

```bash
python3 build_demo.py
```
