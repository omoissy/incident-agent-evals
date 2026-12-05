# Synthetic incidents

Every incident in this directory is **synthetic**. The reports, service names, deploy versions, on-call handles, and metrics were written for this suite. They are not customer data, not a record of a real outage, and not safe to treat as one.

| Path | Split | Role |
| --- | --- | --- |
| `synthetic/incidents.json` | eval | The 20 scored cases. The baseline and CI gate use only this file. |
| `dev/incidents.json` | dev | A held-out handful for prompt iteration. The gate does not load it. |

The dataset name is `synthetic-incident-triage` and the seed is `20260312`. The seed is an identity stamp. Runs do not redraw the cases.

Labels (`expected`) are grader input. The agent receives `id`, `title`, `body`, `service`, `opened_at`, and `synthetic` only. Tool results come from `src/incident_agent/world.py`, which is simulated environment state, not a copy of the labels.
