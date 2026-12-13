"""Calculo de demanda superlinear e alocacao espacial de populacao e empregos."""

from __future__ import annotations

import math

from sim_urbano.core.config import SimConfig
from sim_urbano.core.models import Cell, WorldState


def _build_adjacency(state: WorldState) -> dict[str, list[str]]:
    adjacency: dict[str, list[str]] = {cell.id: [] for cell in state.cells}
    for edge in state.edges:
        if edge.active:
            adjacency[edge.source].append(edge.target)
            adjacency[edge.target].append(edge.source)
    return adjacency


def _cell_pop_capacity(cell: Cell) -> float:
    return cell.far_max * 50.0


def compute_habitable_capacity(state: WorldState) -> float:
    """Soma a capacidade populacional das macro-celulas habitaveis."""
    return sum(
        _cell_pop_capacity(c)
        for c in state.cells
        if c.cell_kind == "macro"
        and not c.is_anchor
        and c.role in ("rural", "residential", "center", "subcenter")
    )


def _allocate_population(state: WorldState, config: SimConfig, delta_pop: float) -> None:
    if delta_pop <= 0.0:
        state.last_unmet_demand = 0.0
        return

    cell_by_id = {cell.id: cell for cell in state.cells}
    adjacency = _build_adjacency(state)
    hubs = [c for c in state.cells if c.role in ("center", "subcenter")]
    if not hubs:
        hubs = [c for c in state.cells if c.jobs > 0.0]

    min_x, min_y, max_x, max_y = state.bounds
    diag = max(1.0, math.hypot(max_x - min_x, max_y - min_y))

    eligible: list[Cell] = [
        c
        for c in sorted(state.cells, key=lambda item: item.id)
        if c.cell_kind == "macro"
        and c.role in ("rural", "residential", "center", "subcenter")
        and not c.is_anchor
        and (_cell_pop_capacity(c) - c.population) > 1e-6
    ]
    if not eligible:
        state.last_unmet_demand = round(max(0.0, delta_pop), 4)
        return

    scores: dict[str, float] = {}
    for cell in eligible:
        if hubs:
            min_dist = min(
                math.hypot(cell.centroid[0] - h.centroid[0], cell.centroid[1] - h.centroid[1])
                for h in hubs
            )
        else:
            min_dist = 0.0
        proximity = 1.0 / (1.0 + (min_dist / (0.22 * diag)) ** 1.5)
        impedance_penalty = 1.0 / (1.0 + 0.5 * cell.impedance)
        brake_factor = 0.15 if cell.brake_active else 1.0

        # Penaliza proximidade industrial se buffer de poluicao estiver ativo
        pollution_factor = 1.0
        if config.enable_pollution_buffer:
            adj_pollution = max(
                (cell_by_id[nb_id].pollution for nb_id in adjacency[cell.id]),
                default=0.0,
            )
            if adj_pollution >= config.pollution_buffer_threshold:
                pollution_factor = 0.1

        utility = max(
            1e-6,
            proximity * (0.4 + 0.6 * cell.service_quality) * impedance_penalty * brake_factor * pollution_factor,
        )
        scores[cell.id] = utility ** 2

    # Water-filling deterministico respeitando capacidade derivada do far_max
    remaining = delta_pop
    active_pool = list(eligible)
    while remaining > 1e-6 and active_pool:
        total_weight = sum(scores[c.id] for c in active_pool)
        if total_weight <= 0.0:
            break
        allocated_this_round = 0.0
        next_pool: list[Cell] = []
        for cell in active_pool:
            headroom = max(0.0, _cell_pop_capacity(cell) - cell.population)
            if headroom <= 1e-6:
                continue
            share = remaining * (scores[cell.id] / total_weight)
            added = min(headroom, share)
            cell.population = round(cell.population + added, 4)
            allocated_this_round += added
            if (_cell_pop_capacity(cell) - cell.population) > 1e-6:
                next_pool.append(cell)
        if allocated_this_round <= 1e-6:
            break
        remaining -= allocated_this_round
        active_pool = next_pool

    state.last_unmet_demand = round(max(0.0, remaining), 4)

    # Promove rural -> residential ao receber populacao significativa
    for cell in state.cells:
        if cell.role == "rural" and cell.population >= 5.0:
            cell.role = "residential"


def inject_demand(state: WorldState, config: SimConfig) -> WorldState:
    """Calcula incremento superlinear de demanda e aloca populacao e empregos."""
    total_pop = sum(c.population for c in state.cells)
    base_pop = max(total_pop, 50.0)
    raw_superlinear = (base_pop / 100.0) ** config.superlinear_exponent
    delta_pop = (
        1.85 * config.growth_base_delta * raw_superlinear / (1.0 + 0.00095 * base_pop)
    )

    _allocate_population(state, config, delta_pop)

    new_total_pop = sum(c.population for c in state.cells)
    pop_ratio = max(1.0, new_total_pop / 100.0)
    activity_factor = pop_ratio ** config.superlinear_exponent

    centers = [c for c in state.cells if c.role == "center"]
    subcenters = sorted([c for c in state.cells if c.role == "subcenter"], key=lambda c: c.id)

    total_service_jobs = 60.0 * activity_factor
    subcenter_share = min(0.55, 0.18 * len(subcenters))
    center_jobs_target = total_service_jobs * (1.0 - subcenter_share)

    for center in centers:
        center.jobs = round(max(center.jobs, center_jobs_target), 4)

    if subcenters:
        per_subcenter = (total_service_jobs * subcenter_share) / len(subcenters)
        for sub in subcenters:
            sub.jobs = round(max(sub.jobs, per_subcenter), 4)

    for cell in state.cells:
        if cell.role == "industrial":
            cell.jobs = round(max(cell.jobs, 35.0 * (pop_ratio ** 0.85)), 4)
            cell.pollution = round(min(1.5, 0.30 + 0.008 * cell.jobs), 4)
        elif cell.role == "resource":
            cell.jobs = round(max(cell.jobs, 20.0 * (pop_ratio ** 0.75)), 4)
        elif cell.role == "port":
            cell.jobs = round(max(cell.jobs, 25.0 * (pop_ratio ** 0.85)), 4)

    return state
