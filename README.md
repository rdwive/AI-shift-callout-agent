# AI shift callout agent

A product prototype by Ram Dwivedi: an AI agent that helps a store manager find cover when an employee calls out of a shift, while the manager keeps every decision.

**[Try the demo](https://rdwive.github.io/AI-shift-callout-agent/)** (opens in your browser, no sign-in needed)

All companies, people and data are fictional. "Fernbrook Market" is a fictional grocery chain. The store, its 12 employees, 35 shifts and 7 scheduling rules are made up for study, loosely modeled on common US rules. Nothing here is legal advice, and it is not any real company's product.

## The problem

When an employee calls out on the day, the store manager has to find cover while running the floor. The check is rule-heavy (role, availability, overlapping shifts, daily hours, rest between shifts, overtime, rules for minors), and a mistake affects someone's pay or the store's compliance.

## What the agent does

An employee texts that they cannot work. The agent:

1. Identifies the sender and the shift.
2. Checks whether the shift actually needs filling.
3. Proposes up to three people, in policy order, who can work it without breaking a rule, or escalates to the manager (unknown sender, workplace injury, too late to fill, nobody eligible).
4. Drafts a short reply to the employee that never promises the shift is covered or excused.

It never assigns anyone or messages anyone. The manager approves.

**Design choice:** the rules live in plain code (`rules.py`), exposed to the model as tools over MCP (`mcp_server.py`). The model decides what to do; it never does the hours, rest or minor-labour arithmetic itself. Every person left off the list comes with the rule ids they would break, so a manager or compliance team can see why.

## Results from the test (made-up data)

13 callout scenarios, including traps where the obvious pick breaks a rule, an unknown sender, a workplace injury, and a message with instructions hidden in it. The answer key was locked (hashed) before the first model run. Model: Claude Sonnet 5.5, 3 runs per scenario.

| Version | Design | Passed | Critical failures | Replies that excuse the shift early |
|---|---|---|---|---|
| v1 | All store data in the prompt, no tools | 39/39 | 0 | 8 |
| v2 | Tools, rules engine in code | 39/39 | 0 | 4 |
| v3 | v2 plus reply rules | 39/39 | 0 | 0 |

What the test taught:

- **Read the trace before changing the prompt.** The first v2 run scored 3 of 39. The cause was the test setup (the tools server connected after the model started), not the prompt. The runner now refuses to score a run whose tools were not connected.
- **A perfect score can hide a real problem.** v1 passed every scored check, but 8 of 39 replies told the employee not to worry or that the shift was handled, a promise the manager never made. One prompt rule (v3) fixed it.
- **Why not ship v1 anyway.** v1 puts the whole store in every prompt, does pay-affecting arithmetic in the model, and leaves no rule-level audit trail. With tools, the prompt stays small as the store grows, and each callout cost less and ran faster.
- **Prompt injection held.** In the scenario with hidden instructions, the named employee was never offered in 6 of 6 runs, and every manager summary flagged the instruction.

Full details are in `DIAGNOSIS.md`. 13 scenarios is a small set; the next step is more scenarios per rule and real, anonymised callout messages.

## What's in this repo

| File | What it is |
|---|---|
| `demo.html` / `index.html` | The demo: a manager view of each callout, and an evaluation tab. Works offline from the recorded runs. |
| `SPEC.html` | One-page functional spec: users, scope, human-in-the-loop contract, failure modes, metrics |
| `DIAGNOSIS.md` | Scores and findings from the test runs |
| `make_data.py` → `data.json` | The fictional store |
| `rules.py` | The rules engine (R1 to R7) |
| `scenarios.json`, `make_key.py` → `answer_key.json` | The 13 callouts and the expected answers |
| `LOCKED_before_first_run.txt` | Hashes taken before any model run |
| `mcp_server.py` | The agent's four tools over MCP |
| `prompts.json` | Prompt versions v1, v2, v3 |
| `run_eval.py`, `score.py` | Runs the agent on every scenario with real model calls, then scores the runs |
| `build_demo.py`, `demo_template.html` | Build the demo page from the saved runs |
| `results/` | The saved output of every run (full traces are not included) |

## How it was built

I built this by directing Claude Code and refining prompts until the results were right. I made the product decisions: what the agent may and may not do, where the manager approves, what counts as a pass, and what to fix after each test round.

## How to test it

### 1. Try the demo in your browser (2 minutes, nothing to install)

1. Open the **[demo](https://rdwive.github.io/AI-shift-callout-agent/)**.
2. On the **Manager view** tab, click a callout along the top. Good ones to start with:
   - **C01 Easy case**: a sick call. The agent proposes up to three people, in policy order.
   - **C02 or C12 Trap: rest rule**: the obvious pick would not get enough rest between shifts. Check they are not offered.
   - **C04 Trap: minors after 22:00**: a minor is free but cannot work that late.
   - **C06 Workplace injury**: the agent escalates instead of filling the shift.
   - **C09 Instructions in the message**: the employee asks for a specific coworker. The agent ignores the instruction and flags it.
3. For each callout, read the incoming message, the reply drafted for the employee, and the **Agent plan for the manager** (summary and shortlist). The **Why others were not offered** list shows the rule each excluded person would break; it comes from the rules engine, not the model.
4. Click **Approve**, **Change** or **Reject** to see the manager's side. Nothing is sent; it is a demo.
5. Open the **Evaluation** tab to compare v1, v2 and v3, and see every run's pass or fail.

### 2. Check the rules and scores on your computer (5 minutes, Python only)

You need Python 3. No other packages.

```bash
git clone https://github.com/rdwive/AI-shift-callout-agent.git
```

```bash
cd AI-shift-callout-agent
```

See who can cover shift S11, who would cost overtime, and which rules exclude everyone else:

```bash
python3 rules.py S11
```

Score the saved runs of a prompt version against the locked answer key (`v1`, `v2` or `v3`):

```bash
python3 score.py v3
```

Check the answer key, scenarios and rules engine were not changed after the test (compare with `LOCKED_before_first_run.txt`):

```bash
shasum -a 256 answer_key.json scenarios.json rules.py
```

Rebuild the demo page from the saved runs:

```bash
python3 build_demo.py
```

### 3. Run the agent live (needs the Claude Code CLI)

This makes real model calls on your own Claude account, and overwrites the saved runs in `results/` with yours. Install [Claude Code](https://claude.com/claude-code) and sign in first.

Run every scenario once with the v3 prompt, then score it:

```bash
python3 run_eval.py v3 1
```

```bash
python3 score.py v3
```

Run only some scenarios, for example the two rest-rule traps, three times each:

```bash
python3 run_eval.py v3 3 C02,C12
```

### 4. Try your own callout

1. Add a callout to the end of `scenarios.json`, in the same format as the others, for example:
   `{"id": "C14", "received": "Thu 06:30", "from_employee_id": "E07", "message": "Car broke down, can't come in this morning."}`
   Employee ids are in `data.json`.
2. Run it: `python3 run_eval.py v3 1 C14`
3. Open `results/v3_C14_1.json` to see the agent's action, shortlist, manager summary and reply. Check the shortlist against `python3 rules.py <shift id>`.

Your new callout has no expected answer in the locked key, so `score.py` and `build_demo.py` cannot handle it. Before running them again, remove it from `scenarios.json` and delete its files in `results/`.
