"""Orquestrador do ciclo discreto de epocas da simulacao urbana."""

from __future__ import annotations

from sim_urbano.core.config import SimConfig
from sim_urbano.core.models import EpochMetrics, WorldState
from sim_urbano.rules.demand import compute_habitable_capacity, inject_demand
from sim_urbano.rules.homeostasis import advance_construction, apply_homeostasis
from sim_urbano.rules.routing import route_flows
from sim_urbano.rules.services import evaluate_services


def record_metrics(state: WorldState) -> WorldState:
    """Calcula e anexa EpochMetrics ao historico do WorldState."""
    macro_cells = [c for c in state.cells if c.cell_kind == "macro"]
    metric_cells = macro_cells if macro_cells else state.cells

    total_population = round(sum(c.population for c in state.cells), 4)
    total_jobs = round(sum(c.jobs for c in state.cells), 4)
    mean_impedance = round(
        sum(c.impedance for c in metric_cells) / len(metric_cells),
        4,
    )
    mean_service_quality = round(
        sum(c.service_quality for c in metric_cells) / len(metric_cells),
        4,
    )
    active_edges = [e for e in state.edges if e.active]
    max_saturation = round(
        max((e.saturation for e in active_edges), default=0.0),
        4,
    )
    subcenter_count = sum(1 for c in state.cells if c.role == "subcenter")
    k3_subcenter_count = sum(
        1 for c in state.cells if c.role == "subcenter" and c.subcenter_kind == "k3"
    )
    k4_subcenter_count = sum(
        1 for c in state.cells if c.role == "subcenter" and c.subcenter_kind == "k4"
    )
    brake_active_cells = sum(1 for c in state.cells if c.brake_active)
    total_capacity = round(compute_habitable_capacity(state), 4)
    map_occupancy = (
        round(total_population / total_capacity, 4) if total_capacity > 0.0 else 0.0
    )
    unmet_demand = round(state.last_unmet_demand, 4)
    event_kinds = sorted({ev.kind for ev in state.events if ev.epoch == state.epoch})

    state.history.append(
        EpochMetrics(
            epoch=state.epoch,
            total_population=total_population,
            total_jobs=total_jobs,
            mean_impedance=mean_impedance,
            max_saturation=max_saturation,
            mean_service_quality=mean_service_quality,
            active_construction_orders=len(state.construction_queue),
            subcenter_count=subcenter_count,
            brake_active_cells=brake_active_cells,
            total_capacity=total_capacity,
            map_occupancy=map_occupancy,
            unmet_demand=unmet_demand,
            k3_subcenter_count=k3_subcenter_count,
            k4_subcenter_count=k4_subcenter_count,
            event_kinds=event_kinds,
        )
    )
    return state


def step_epoch(state: WorldState, config: SimConfig | None = None) -> WorldState:
    """Executa uma epoca completa de simulacao de forma pura (sem mutar a entrada)."""
    cfg = config if config is not None else state.config
    next_state = state.model_copy(deep=True)
    next_state.config = cfg.model_copy(deep=True)
    next_state.epoch += 1

    next_state = advance_construction(next_state, cfg)
    next_state = inject_demand(next_state, cfg)
    next_state = route_flows(next_state, cfg)
    next_state = evaluate_services(next_state, cfg)
    next_state = apply_homeostasis(next_state, cfg)

    next_state = record_metrics(next_state)
    return next_state


def run_simulation(
    state: WorldState,
    epochs: int,
    config: SimConfig | None = None,
) -> WorldState:
    """Executa N epocas sequenciais retornando o WorldState resultante."""
    if epochs < 0:
        raise ValueError("O numero de epocas deve ser >= 0.")

    current = state.model_copy(deep=True)
    cfg = config if config is not None else current.config
    for _ in range(epochs):
        current = step_epoch(current, cfg)
    return current
