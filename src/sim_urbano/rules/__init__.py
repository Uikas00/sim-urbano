"""Motor headless de regras urbanas, roteamento dual e homeostase."""

from sim_urbano.rules.demand import compute_habitable_capacity, inject_demand
from sim_urbano.rules.homeostasis import advance_construction, apply_homeostasis
from sim_urbano.rules.pipeline import record_metrics, run_simulation, step_epoch
from sim_urbano.rules.routing import route_flows
from sim_urbano.rules.services import evaluate_services

__all__ = [
    "advance_construction",
    "apply_homeostasis",
    "compute_habitable_capacity",
    "evaluate_services",
    "inject_demand",
    "record_metrics",
    "route_flows",
    "run_simulation",
    "step_epoch",
]
