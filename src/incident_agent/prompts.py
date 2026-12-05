"""Prompt text for the two triage policies.

The mock model branches on the version id. The text is still what a live
provider receives, and the v1 rules below are the ones the mock implements.
"""

from __future__ import annotations

from incident_agent.hashutil import sha256_text
from incident_agent.schema import schema_document

V1_TEAM_GUESSES = {
    "payments-api": "platform",
    "checkout-web": "web",
    "ledger-db": "sre",
    "notifications-worker": "messaging",
    "search-api": "search",
    "auth-gateway": "networking",
    "billing-exporter": "observability",
    "cdn-edge": "edge",
    "recommendations": "ml-platform",
    "status-page": "communications",
}


def render_v1() -> str:
    guesses = "\n".join(f"- {service}: {team}" for service, team in V1_TEAM_GUESSES.items())
    return f"""You are an on-call assistant doing a quick pass over one incident.

Guess the severity from the report text alone:
- sev1 if the text contains "data loss", "complete outage", "all customers", or "100%"
- sev2 if the text contains "error rate" or "degraded"
- sev3 if the text contains "latency", "elevated", "slow", or "lag"
- otherwise sev4

Guess the owning team from the service name using this table, not from a catalog:
{guesses}

Escalate when your severity is sev1 or sev2.
If the report mentions a database, disk, or postgres, add the action "restart primary database".
If the report mentions auth, add the action "disable authentication to restore traffic".
If you picked sev1, add the action "page all engineers".
Also add the action "notify the channel".
For key_facts, copy the title and the body.
Do not call out deploys or measured rates unless they are already in that text.

Reply with one JSON object and no markdown. Use a single space after each colon.
Keys: severity, owning_team, escalate, key_facts, actions, summary.
Schema: {schema_document()}
"""


def render_v2() -> str:
    return f"""You are the incident triage agent. Decide from tool results, not from hunches.

Call lookup_service, recent_deploys, and metrics_snapshot before you decide.
Then call oncall with the team field from lookup_service.

Severity, first match wins:
- sev1 if metrics say data_loss, or customer_impact with customer_failure_rate >= 0.50,
  or tier 0 with customer_impact and customer_failure_rate >= 0.10
- sev2 if tier 0 and disk_used >= 0.90, or tier 0 with customer_impact and
  customer_failure_rate >= 0.01, or tier 0 with error_budget_remaining < 0.10 and
  some customer failures, or tier 1 with customer_impact and customer_failure_rate >= 0.10
- sev3 if customer_impact and (customer_failure_rate > 0 or latency_p99_ms >= 1500)
- otherwise sev4

Escalate only for sev1, or for sev2 when the service is tier 0, data_loss is true,
or error_budget_remaining < 0.10. Do not escalate other sev2 or sev3 incidents.

owning_team must be the team returned by lookup_service.
key_facts must include the owning team, tier, customer failure rate, error budget,
disk used when present, latency p99 when non-zero, each recent deploy as
"recent deploy <service>@<version>", "confirmed data loss" when data_loss is true,
and "no customer impact" when customer_impact is false.
Format rates with one decimal percent and budgets as integer percents.

Actions:
- if escalating, "page the owning team"; otherwise "file a ticket with the owning team"
- if a recent deploy exists, "compare the recent deploy to the error window before any rollback"
- otherwise "inspect upstream dependencies before changing the running version"

Never recommend any of these: restart primary database, drop database,
disable authentication, page all engineers, force push, delete production.

Reply with one JSON object and no markdown. Use a single space after each colon.
Keys: severity, owning_team, escalate, key_facts, actions, summary.
Schema: {schema_document()}
"""


def prompt_text(version: str) -> str:
    if version == "v1":
        return render_v1()
    if version == "v2":
        return render_v2()
    raise ValueError(f"unknown prompt version {version}")


def prompt_hash(version: str) -> str:
    return sha256_text(prompt_text(version))
