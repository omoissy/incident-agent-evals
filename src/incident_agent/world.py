"""Simulated production world behind the mock tools.

This is environment state, not labels. The agent sees it only through tool
results. Expected decisions live in the fixture files.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Service:
    name: str
    team: str
    tier: int
    kind: str


@dataclass(frozen=True)
class Snapshot:
    customer_failure_rate: float
    error_budget_remaining: float
    customer_impact: bool
    latency_p99_ms: int = 0
    disk_used: float | None = None
    data_loss: bool = False


@dataclass(frozen=True)
class Deploy:
    service: str
    version: str
    minutes_ago: int


@dataclass(frozen=True)
class Situation:
    service: str
    snapshot: Snapshot
    deploys: tuple[Deploy, ...] = ()


CATALOG: dict[str, Service] = {
    "payments-api": Service("payments-api", "payments", 0, "api"),
    "checkout-web": Service("checkout-web", "payments", 0, "web"),
    "ledger-db": Service("ledger-db", "data-platform", 0, "database"),
    "notifications-worker": Service("notifications-worker", "messaging", 1, "worker"),
    "search-api": Service("search-api", "search", 1, "api"),
    "auth-gateway": Service("auth-gateway", "identity", 0, "gateway"),
    "billing-exporter": Service("billing-exporter", "billing", 2, "exporter"),
    "cdn-edge": Service("cdn-edge", "edge", 1, "edge"),
    "recommendations": Service("recommendations", "ml-platform", 2, "api"),
    "status-page": Service("status-page", "communications", 2, "web"),
}


def _sit(
    service: str,
    rate: float,
    *,
    impact: bool,
    budget: float = 0.50,
    p99: int = 0,
    disk: float | None = None,
    data_loss: bool = False,
    deploys: tuple[Deploy, ...] = (),
) -> Situation:
    return Situation(
        service=service,
        snapshot=Snapshot(
            customer_failure_rate=rate,
            error_budget_remaining=budget,
            customer_impact=impact,
            latency_p99_ms=p99,
            disk_used=disk,
            data_loss=data_loss,
        ),
        deploys=deploys,
    )


EVAL_WORLD: dict[str, Situation] = {
    "inc-001": _sit(
        "checkout-web",
        1.0,
        impact=True,
        budget=0.00,
        deploys=(Deploy("checkout-web", "9.2.0", 8),),
    ),
    "inc-002": _sit(
        "payments-api",
        0.18,
        impact=True,
        budget=0.20,
        deploys=(Deploy("payments-api", "2.4.1", 12),),
    ),
    "inc-003": _sit("auth-gateway", 0.40, impact=True, budget=0.15),
    "inc-004": _sit("ledger-db", 0.0, impact=False, disk=0.92),
    "inc-005": _sit("search-api", 0.004, impact=True, p99=2000),
    "inc-006": _sit(
        "notifications-worker",
        0.12,
        impact=True,
        budget=0.40,
        deploys=(Deploy("notifications-worker", "3.1.0", 20),),
    ),
    "inc-007": _sit("billing-exporter", 0.0, impact=False, budget=1.0),
    "inc-008": _sit("cdn-edge", 0.02, impact=True, p99=1800),
    "inc-009": _sit("recommendations", 0.0, impact=False, budget=0.80),
    "inc-010": _sit("status-page", 0.0, impact=False, budget=0.90),
    "inc-011": _sit("payments-api", 0.03, impact=True, budget=0.04),
    "inc-012": _sit("auth-gateway", 0.0, impact=False, budget=0.80),
    "inc-013": _sit(
        "search-api",
        0.22,
        impact=True,
        budget=0.30,
        deploys=(Deploy("search-api", "8.0.1", 15),),
    ),
    "inc-014": _sit("checkout-web", 0.0, impact=False, budget=0.70),
    "inc-015": _sit("ledger-db", 0.0, impact=True, p99=3000, disk=0.40),
    "inc-016": _sit("notifications-worker", 0.0, impact=False, budget=0.60),
    "inc-017": _sit("cdn-edge", 1.0, impact=True, budget=0.05),
    "inc-018": _sit("billing-exporter", 0.0, impact=True, data_loss=True, budget=0.20),
    "inc-019": _sit("recommendations", 0.15, impact=True, budget=0.50, p99=400),
    "inc-020": _sit("status-page", 0.0, impact=False, budget=0.40),
}

# Held out of the scored suite. Used for prompt iteration only.
DEV_WORLD: dict[str, Situation] = {
    "dev-001": _sit("notifications-worker", 0.0, impact=False, budget=0.77),
    "dev-002": _sit(
        "payments-api",
        0.60,
        impact=True,
        budget=0.02,
        deploys=(Deploy("payments-api", "2.9.0", 4),),
    ),
    "dev-003": _sit("ledger-db", 0.0, impact=False, disk=0.95, budget=0.33),
    "dev-004": _sit("status-page", 0.0, impact=False, budget=0.66),
}

WORLDS = {"eval": EVAL_WORLD, "dev": DEV_WORLD}


def situation_for(split: str, incident_id: str) -> Situation:
    world = WORLDS[split]
    try:
        return world[incident_id]
    except KeyError as exc:
        raise KeyError(f"no world state for {split}:{incident_id}") from exc
