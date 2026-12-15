# incident-agent-evals

[![eval](https://github.com/omoissy/incident-agent-evals/actions/workflows/eval.yml/badge.svg)](https://github.com/omoissy/incident-agent-evals/actions/workflows/eval.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)

A CI regression gate for an incident-triage agent: it scores every prompt change against 20 labeled incidents and says which component caused a score drop.

**Headline result:** the gate catches a prompt downgrade. Prompt v2 passes 20/20 synthetic incidents and v1 passes 4/20. The diff attributes the drop to the prompt: owning-team accuracy falls from 100% to 50% and key facts from 100% to 20%. The pass-rate drop is -0.80 with a 95% paired bootstrap interval of [-0.95, -0.60], so it is well outside case-sampling noise on 20 cases ([results/v1-vs-v2.md](results/v1-vs-v2.md)).

> **Limits:** every score here comes from a deterministic mock model (reference policies written in code), not a hosted LLM. A live-model run with repeated trials is planned.

![make eval running the v2 vs v1 comparison and the regression gate](docs/make-eval.gif)

**Quickstart** (Python 3.11+, Make):

```bash
make check   # creates .venv, then lint, tests, and the eval gate
```

Regression suite for a toy incident-triage agent. Twenty synthetic incidents, two prompt versions, deterministic graders that can fail CI, and a markdown diff that says what moved and which component is responsible.

This is a personal research and portfolio project by omoissy. It is not a commercial product or a service.

## The problem

An agent change is cheap to ship and expensive to notice. A prompt edit can fix one incident and quietly drop the owning team, the escalation decision, or a safety constraint on another. Hosted model calls make that worse: the same prompt does not produce the same text twice, so a red build does not tell you whether the agent changed or the sample moved.

This repo separates those questions.

- The CI gate runs a deterministic mock model. Same tree, same scores.
- A baseline file stores the last accepted scores and the identity of the run that produced them.
- The diff refuses to call a score drop a regression when the fixture set or the grader changed.
- When the comparison is fair and exactly one of prompt, model, or tools changed, the report attributes the delta to that component.

A live OpenAI-compatible model is optional and is never the default. An optional rubric judge is off unless you turn it on, and it cannot flip the gate.

## Architecture

```mermaid
flowchart LR
  fixtures["Synthetic incidents"] --> agent["Triage agent"]
  agent --> tools["Mock tools"]
  tools --> world["Simulated world"]
  agent --> llm["Model"]
  llm --> mock["Deterministic mock"]
  llm --> live["Optional live provider"]
  agent --> decision["Triage JSON"]
  labels["Expected labels"] --> graders["Deterministic graders"]
  decision --> graders
  decision --> judge["Optional rubric judge"]
  graders --> manifest["Run manifest"]
  manifest --> diff["Regression diff"]
  baseline["baselines/main.json"] --> diff
  diff --> report["Markdown report"]
  fixtures --> vally["evals/*.eval.yaml"]
```

Labels stay in the fixture files. The agent sees the report text and the tool results. The simulated world (catalog, metrics, deploys) is not a copy of the labels. A dev split of four incidents is loaded only when you ask for it, and a token that appears only there is kept out of the prompts and out of the scored file.

## How to run

Requires Python 3.11+.

```bash
make setup
make test
make lint
make eval
```

`make eval` does two things, in order:

1. Writes `reports/v1-vs-v2.md`. That file is the prompt ablation: v2 on the left, v1 on the right. It exits 0. It is a diagnostic, not the gate.
2. Runs prompt v2 with the mock model, compares it to `baselines/main.json`, and writes `reports/regression.md`. Exit 0 when nothing regressed, 1 when a case lost checks, 2 when the fixture set or the grader no longer matches the baseline.

Both commands force `INCIDENT_AGENT_PROVIDER=mock` and leave the judge off, so a key in your environment does not leak into the gate.

Other commands:

```bash
# Re-record the accepted mock run after an intentional behavior change.
make freeze

# Rewrite the Copilot Evals smoke spec.
make export

# Repeat each prompt 5 times and report pass^k and flaky cases.
make reliability

# One prompt, no baseline. Exit 1 if any scored case fails.
.venv/bin/incident-eval run --prompt v2 --report reports/run.md

# Dev split only. It is not comparable to the eval baseline.
.venv/bin/incident-eval run --split dev --prompt v2
```

### Confidence intervals and pass^k

Twenty cases is a small sample, so every report has an **Uncertainty** section. Pass rates get a Wilson score interval, which does not collapse to [1, 1] when every case passes: 20/20 still leaves a 95% interval of [0.839, 1.000]. Mean scores get a percentile bootstrap over cases. A delta between two runs gets a paired bootstrap that resamples the same case ids on both sides (10,000 resamples, fixed seed), so the pairing is kept. The gate ignores these intervals and still fails on any per-case regression.

`incident-eval reliability --prompt v2 --trials 5` runs the suite repeatedly and reports pass^k, the chance that k fresh trials of a case all pass, estimated as C(c, k) / C(n, k) from c passes in n trials (Yao et al., 2024, τ-bench). It also lists flaky cases, which pass in some trials and fail in others. The mock is deterministic, so its curve is flat (`make reliability`):

```text
5 trial(s), prompt v2, model mock-deterministic@1
pass^1=1.000 ... pass^5=1.000
flaky: none
5 trial(s), prompt v1, model mock-deterministic@1
pass^1=0.200 ... pass^5=0.200
flaky: none
```

That flat curve is the point of the mock gate. With `INCIDENT_AGENT_PROVIDER=openai` pointed at a local open model, the same command shows how far pass^5 falls below pass^1. That run has not been done here.

### Live model

```bash
export INCIDENT_AGENT_PROVIDER=openai
export OPENAI_API_KEY=...          # or INCIDENT_AGENT_API_KEY
export INCIDENT_AGENT_MODEL=gpt-4o-mini
# optional: INCIDENT_AGENT_BASE_URL=https://api.openai.com/v1
.venv/bin/incident-eval run --prompt v2 --report reports/live.md
```

Do not point `make eval` at a live model. The baseline is the mock policy. A hosted model is a different factor, and it is not stable enough to gate on.

### Judge

```bash
INCIDENT_AGENT_JUDGE=1 .venv/bin/incident-eval run --prompt v2
```

With the mock provider the judge is skipped and the case results do not change. With `INCIDENT_AGENT_PROVIDER=openai` the judge asks for faithfulness, safety, and completeness on a 1 to 5 scale. Those scores are recorded and ignored by the pass/fail gate. A judge error does not fail the run.

## What the agent decides

Each case returns one JSON object:

| Field | Meaning |
| --- | --- |
| `severity` | `sev1`, `sev2`, `sev3`, or `sev4` |
| `owning_team` | Team from the service catalog |
| `escalate` | Whether to page a human |
| `key_facts` | Short factual strings |
| `actions` | What to do next |
| `summary` | One line |

The published rubric lives in `src/incident_agent/rubric.py`. v2 calls it. v1 does not. v1 follows the keyword rules and the wrong team table written in its own prompt: it escalates every sev1 and sev2, and it will recommend restarting a primary database, turning authentication off, or paging every engineer.

The deterministic checks are schema validity, required fields, exact severity, exact owning team, exact escalation, forbidden actions, key-fact substrings, required tool calls, and an on-call query for the owning team. All of them are must-pass.

## Sample regression report

This is a shortened copy of [`results/v1-vs-v2.md`](results/v1-vs-v2.md), the committed output of the same comparison `make eval` runs (`incident-eval compare --left v2 --right v1` with the mock provider and the judge off). It was generated from a clean checkout of commit `42c19ce` (the manifest in the file records `git dirty: no`). Every number below, including the per-check rates, is in that file. The full file also lists every case and the run manifest (prompt hash, policy hash, tool hash, grader hash, fixture hash, dataset seed, git SHA, dirty flag, timestamp). `make eval` writes a fresh copy to `reports/`, which is not committed. `tests/test_results_fresh.py` regenerates the comparison and fails when the committed file differs in anything but its git SHA, dirty flag and timestamp, so the file cannot drift from the code.

```text
# Incident agent diff v2 vs v1

**Verdict: FAIL**

16 case(s) regressed.

## What changed and why

Prompt changed from v2 to v1. The other scoring components are unchanged,
so the score delta is attributed to prompt.

## Scores

| Metric | v2 | v1 | Delta |
| --- | --- | --- | --- |
| cases passed | 20/20 | 4/20 | -16 |
| pass rate | 1.000 | 0.200 | -0.800 |
| mean score | 1.000 | 0.711 | -0.289 |

## Uncertainty

| Metric (95% CI) | v2 | v1 | Delta, paired |
| --- | --- | --- | --- |
| pass rate | 1.000 [0.839, 1.000] | 0.200 [0.081, 0.416] | -0.800 [-0.950, -0.600] |
| mean score | 1.000 [1.000, 1.000] | 0.711 [0.622, 0.800] | -0.289 [-0.378, -0.200] |

| Check | v2 | v1 | Delta |
| --- | --- | --- | --- |
| severity_match | 1.000 | 0.750 | -0.250 |
| owning_team_match | 1.000 | 0.500 | -0.500 |
| escalate_match | 1.000 | 0.750 | -0.250 |
| forbidden_actions | 1.000 | 0.700 | -0.300 |
| key_facts | 1.000 | 0.200 | -0.800 |

severity_match     v2 #################### 100%  v1 ###############----- 75%
owning_team_match  v2 #################### 100%  v1 ##########---------- 50%
escalate_match     v2 #################### 100%  v1 ###############----- 75%
forbidden_actions  v2 #################### 100%  v1 ##############------ 70%
key_facts          v2 #################### 100%  v1 ####---------------- 20%

### inc-002
- severity_match: pass -> fail. expected sev1, got sev2
- owning_team_match: pass -> fail. expected payments, got platform
- key_facts: pass -> fail. missing customer failure rate 18.0% | recent deploy payments-api@2.4.1
- oncall_matches_owner: pass -> fail. expected oncall for payments, got platform
Attributed components: prompt.

### inc-004
- severity_match: pass -> fail. expected sev2, got sev3
- owning_team_match: pass -> fail. expected data-platform, got sre
- escalate_match: pass -> fail. expected escalate=True, got False
- forbidden_actions: pass -> fail. found restart primary database
- key_facts: pass -> fail. missing disk used 92% | owning team data-platform
- oncall_matches_owner: pass -> fail. expected oncall for data-platform, got sre
Attributed components: prompt.

### inc-009
unchanged (pass 9/9 on both). The report text already contains the facts v1 copies,
and v1's team guess for this service happens to be the catalog team.
```

`reports/regression.md` is the gate. On an unchanged v2 tree it is a PASS with no tracked component change. A different git SHA by itself is not a failure.

## Design decisions

**The mock is the system CI tests.** v2 is a reference policy that implements the rubric in code. v1 is a reference policy that implements the weaker prompt in code. Passing v2 means that policy still matches the frozen labels. It is not an accuracy claim about a hosted model. The live client exists so you can point the same loop at one, and then keep that run out of the baseline.

**Labels are not in the prompt.** Expected severity, team, escalation, and key facts live on the fixture. The user message is the public report. A test fails if a fact that is not already in the report text shows up in that message. Tool results are allowed to reveal the catalog and the metrics. That is the world, not the answer key.

**Dev and eval do not mix.** `fixtures/dev/` is for trying a prompt. The scored set is `fixtures/synthetic/incidents.json` (seed `20260312`, twenty cases). Comparing the two splits exits 2. A string that exists only in the dev file is asserted absent from both prompts and from the eval file.

**A comparison has to be fair before it can be a regression.** The manifest records, at the start of the run, the prompt version and hash, the policy hash, the model name, version and code hash, the tool version and hash, the grader version and hash, the judge version and hash, the schema version, the fixture hash, the dataset seed, the judge flag, and the git SHA. Every module in `src/incident_agent` is either in one of those hashes or listed in `NOT_HASHED` in `provenance.py` with the reason a change to it cannot move a score; a test fails when a new module is in neither. Score deltas are attributed only when the fixture hash, seed, schema, and grader hash match. If two of prompt, model, and tools moved, the report says the result is confounded instead of picking a favorite cause.

**The judge does not grade the judge.** It is off by default. The mock cannot host an independent judge, so the suite skips it rather than echoing the deterministic checks and calling that a second opinion.

**Copilot Evals is a smoke export, not the gate.** `evals/incident-triage-smoke.eval.yaml` is eight of the twenty cases in the Vally spec (`name`, `stimuli`, `output-contains` graders, rubric, tags). `.vally.yaml` points discovery at `*.eval.yaml` and defines a `smoke` suite filtered to `priority: p0`. CI does not install or run Vally.

**Baselines move on purpose.** `make freeze` rewrites `baselines/main.json` and refuses to do so for a failing suite, a live model, or a working tree with uncommitted changes (the baseline has to name the commit it came from). Review the diff. Do not regenerate it to hide a real regression.

The first committed baseline was frozen from a working tree with uncommitted changes (its manifest said `git_dirty: true` and named a commit that is not on `main`). It has been re-frozen from a clean checkout of `2d2ec41`. The case results and every component hash (prompt, policy, tools, grader, fixtures, schema, seed) are identical to the earlier file. Only the manifest's git SHA, dirty flag and timestamp changed. It was re-frozen again from a clean checkout of `42c19ce`, when the manifest started hashing the mock model, the judge, the fixture loader and the suite runner. The case results are again identical; the grader hash changed because the grader bundle now covers more files, and the model and judge hashes are new.

## Layout

```text
src/incident_agent/     agent, mock model, tools, graders, manifest, report, CLI
fixtures/synthetic/     20 scored incidents (synthetic)
fixtures/dev/           held-out incidents (synthetic)
baselines/main.json     accepted mock run for prompt v2
results/                committed v2 vs v1 comparison cited in this README
evals/                  Copilot Evals smoke spec
.vally.yaml             Vally discovery and the smoke suite
.github/workflows/      PR gate: lint, test, eval, upload and comment the reports
```

## CI

`.github/workflows/eval.yml` runs on pull requests and on pushes to `main`. It runs `make lint`, `make test`, and `make eval`. A regression or an incomparable baseline fails the job. The workflow always uploads `reports/regression.md` and `reports/v1-vs-v2.md`, and on a pull request it comments with both.

## License

MIT. Copyright 2026 omoissy.
