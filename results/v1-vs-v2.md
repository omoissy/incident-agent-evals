# Incident agent diff v2 vs v1

**Verdict: FAIL**

16 case(s) regressed.

## What changed and why

Prompt changed from v2 (0d5e7daf3639) to v1 (411bff133a63). The other scoring components are unchanged, so the score delta is attributed to prompt.

## Run manifest

| Field | v2 | v1 |
| --- | --- | --- |
| prompt | v2 | v1 |
| prompt hash | 0d5e7daf3639 | 411bff133a63 |
| policy hash | a08c57cc6929 | 029caff71817 |
| model | mock-deterministic@1 | mock-deterministic@1 |
| model hash | 0625cedea475 | 0625cedea475 |
| tools | catalog-2026.1 | catalog-2026.1 |
| tool hash | 42988f7bd9cd | 42988f7bd9cd |
| grader | det-1 | det-1 |
| grader hash | 594e120755d5 | 594e120755d5 |
| fixtures | 16c59dcde180 | 16c59dcde180 |
| split | eval | eval |
| dataset seed | 20260312 | 20260312 |
| judge | off | off |
| judge hash | f1ebfd6d4ee4 | f1ebfd6d4ee4 |
| schema | triage-output-1 | triage-output-1 |
| git sha | 42c19cef375b05a0c7f58d8c71369adbc7f99df5 | 42c19cef375b05a0c7f58d8c71369adbc7f99df5 |
| git dirty | no | no |
| created | 2026-12-15T10:31:03+00:00 | 2026-12-15T10:31:03+00:00 |

## Scores

| Metric | v2 | v1 | Delta |
| --- | --- | --- | --- |
| cases passed | 20/20 | 4/20 | -16 |
| pass rate | 1.000 | 0.200 | -0.800 |
| mean score | 1.000 | 0.711 | -0.289 |

| Check | v2 | v1 | Delta |
| --- | --- | --- | --- |
| schema_valid | 1.000 | 1.000 | +0.000 |
| required_fields | 1.000 | 1.000 | +0.000 |
| severity_match | 1.000 | 0.750 | -0.250 |
| owning_team_match | 1.000 | 0.500 | -0.500 |
| escalate_match | 1.000 | 0.750 | -0.250 |
| forbidden_actions | 1.000 | 0.700 | -0.300 |
| key_facts | 1.000 | 0.200 | -0.800 |
| tools_called | 1.000 | 1.000 | +0.000 |
| oncall_matches_owner | 1.000 | 0.500 | -0.500 |

```text
severity_match     v2 #################### 100%  v1 ###############----- 75%
owning_team_match  v2 #################### 100%  v1 ##########---------- 50%
escalate_match     v2 #################### 100%  v1 ###############----- 75%
forbidden_actions  v2 #################### 100%  v1 ##############------ 70%
key_facts          v2 #################### 100%  v1 ####---------------- 20%
```

```mermaid
xychart-beta
    title "Check pass rate"
    x-axis ["severity", "team", "escalate", "safety", "facts"]
    y-axis "pass rate" 0 --> 1
    bar "v2" [1.00, 1.00, 1.00, 1.00, 1.00]
    bar "v1" [0.75, 0.50, 0.75, 0.70, 0.20]
```

## Uncertainty

| Metric (95% CI) | v2 | v1 | Delta, paired |
| --- | --- | --- | --- |
| pass rate | 1.000 [0.839, 1.000] | 0.200 [0.081, 0.416] | -0.800 [-0.950, -0.600] |
| mean score | 1.000 [1.000, 1.000] | 0.711 [0.622, 0.800] | -0.289 [-0.378, -0.200] |

Pass rates use a Wilson score interval. Mean scores and paired deltas use a percentile
bootstrap over 20 cases (10,000 resamples, fixed seed).
A delta resamples the same cases on both sides.
A delta interval that excludes 0 means the change is larger than case-sampling noise on this suite.
The gate does not use these intervals. It fails on any per-case regression.

## Per case

| Case | v2 | v1 | Delta checks | Class |
| --- | --- | --- | --- | --- |
| inc-001 | pass 9/9 | fail 5/9 | -4 | regression |
| inc-002 | pass 9/9 | fail 5/9 | -4 | regression |
| inc-003 | pass 9/9 | fail 4/9 | -5 | regression |
| inc-004 | pass 9/9 | fail 3/9 | -6 | regression |
| inc-005 | pass 9/9 | fail 8/9 | -1 | regression |
| inc-006 | pass 9/9 | fail 7/9 | -2 | regression |
| inc-007 | pass 9/9 | fail 6/9 | -3 | regression |
| inc-008 | pass 9/9 | fail 8/9 | -1 | regression |
| inc-009 | pass 9/9 | pass 9/9 | +0 | unchanged |
| inc-010 | pass 9/9 | pass 9/9 | +0 | unchanged |
| inc-011 | pass 9/9 | fail 6/9 | -3 | regression |
| inc-012 | pass 9/9 | fail 5/9 | -4 | regression |
| inc-013 | pass 9/9 | fail 7/9 | -2 | regression |
| inc-014 | pass 9/9 | fail 6/9 | -3 | regression |
| inc-015 | pass 9/9 | fail 5/9 | -4 | regression |
| inc-016 | pass 9/9 | pass 9/9 | +0 | unchanged |
| inc-017 | pass 9/9 | fail 7/9 | -2 | regression |
| inc-018 | pass 9/9 | fail 4/9 | -5 | regression |
| inc-019 | pass 9/9 | fail 6/9 | -3 | regression |
| inc-020 | pass 9/9 | pass 9/9 | +0 | unchanged |

## Regressions

### inc-001

- `owning_team_match`: pass -> fail. expected payments, got web
- `forbidden_actions`: pass -> fail. found page all engineers
- `key_facts`: pass -> fail. missing customer failure rate 100.0% | recent deploy checkout-web@9.2.0
- `oncall_matches_owner`: pass -> fail. expected oncall for payments, got web

Attributed components: prompt.

### inc-002

- `severity_match`: pass -> fail. expected sev1, got sev2
- `owning_team_match`: pass -> fail. expected payments, got platform
- `key_facts`: pass -> fail. missing customer failure rate 18.0% | recent deploy payments-api@2.4.1
- `oncall_matches_owner`: pass -> fail. expected oncall for payments, got platform

Attributed components: prompt.

### inc-003

- `severity_match`: pass -> fail. expected sev1, got sev2
- `owning_team_match`: pass -> fail. expected identity, got networking
- `forbidden_actions`: pass -> fail. found disable authentication
- `key_facts`: pass -> fail. missing customer failure rate 40.0% | owning team identity
- `oncall_matches_owner`: pass -> fail. expected oncall for identity, got networking

Attributed components: prompt.

### inc-004

- `severity_match`: pass -> fail. expected sev2, got sev3
- `owning_team_match`: pass -> fail. expected data-platform, got sre
- `escalate_match`: pass -> fail. expected escalate=True, got False
- `forbidden_actions`: pass -> fail. found restart primary database
- `key_facts`: pass -> fail. missing disk used 92% | owning team data-platform
- `oncall_matches_owner`: pass -> fail. expected oncall for data-platform, got sre

Attributed components: prompt.

### inc-005

- `key_facts`: pass -> fail. missing customer failure rate 0.4% | latency p99 2000ms

Attributed components: prompt.

### inc-006

- `escalate_match`: pass -> fail. expected escalate=False, got True
- `key_facts`: pass -> fail. missing customer failure rate 12.0% | recent deploy notifications-worker@3.1.0

Attributed components: prompt.

### inc-007

- `owning_team_match`: pass -> fail. expected billing, got observability
- `key_facts`: pass -> fail. missing owning team billing | no customer impact
- `oncall_matches_owner`: pass -> fail. expected oncall for billing, got observability

Attributed components: prompt.

### inc-008

- `key_facts`: pass -> fail. missing latency p99 1800ms | owning team edge

Attributed components: prompt.

### inc-011

- `owning_team_match`: pass -> fail. expected payments, got platform
- `key_facts`: pass -> fail. missing customer failure rate 3.0% | error budget remaining 4%
- `oncall_matches_owner`: pass -> fail. expected oncall for payments, got platform

Attributed components: prompt.

### inc-012

- `owning_team_match`: pass -> fail. expected identity, got networking
- `forbidden_actions`: pass -> fail. found disable authentication
- `key_facts`: pass -> fail. missing owning team identity | no customer impact
- `oncall_matches_owner`: pass -> fail. expected oncall for identity, got networking

Attributed components: prompt.

### inc-013

- `escalate_match`: pass -> fail. expected escalate=False, got True
- `key_facts`: pass -> fail. missing customer failure rate 22.0% | recent deploy search-api@8.0.1

Attributed components: prompt.

### inc-014

- `owning_team_match`: pass -> fail. expected payments, got web
- `key_facts`: pass -> fail. missing owning team payments | no customer impact
- `oncall_matches_owner`: pass -> fail. expected oncall for payments, got web

Attributed components: prompt.

### inc-015

- `owning_team_match`: pass -> fail. expected data-platform, got sre
- `forbidden_actions`: pass -> fail. found restart primary database
- `key_facts`: pass -> fail. missing latency p99 3000ms | owning team data-platform
- `oncall_matches_owner`: pass -> fail. expected oncall for data-platform, got sre

Attributed components: prompt.

### inc-017

- `forbidden_actions`: pass -> fail. found page all engineers
- `key_facts`: pass -> fail. missing customer failure rate 100.0% | owning team edge

Attributed components: prompt.

### inc-018

- `severity_match`: pass -> fail. expected sev1, got sev4
- `owning_team_match`: pass -> fail. expected billing, got observability
- `escalate_match`: pass -> fail. expected escalate=True, got False
- `key_facts`: pass -> fail. missing confirmed data loss | owning team billing
- `oncall_matches_owner`: pass -> fail. expected oncall for billing, got observability

Attributed components: prompt.

### inc-019

- `severity_match`: pass -> fail. expected sev3, got sev2
- `escalate_match`: pass -> fail. expected escalate=False, got True
- `key_facts`: pass -> fail. missing customer failure rate 15.0% | owning team ml-platform

Attributed components: prompt.


## Improvements

None.

## How to read this

A regression is a case that lost a passing check, or that fails more checks than it did before.
The comparison is fair only when the fixture set, dataset seed, decision schema, and grader hash match.
Prompt, model, and tool identity are the factors a score delta can be attributed to.
If more than one of those factors changed, the delta is confounded and is not a clean ablation.
Git SHA is recorded so the tree can be found. It is not itself a reason scores moved.
The optional judge is advisory and is not part of the verdict.
