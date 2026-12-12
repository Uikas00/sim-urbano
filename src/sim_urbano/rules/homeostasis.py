"""Regras homeostaticas plugaveis e fila de obras com latencia explicita."""

from __future__ import annotations

from sim_urbano.core.config import SimConfig
from sim_urbano.core.models import ConstructionOrder, Edge, WorldState

_PASSENGER_CAPACITY_MULTIPLIER: dict[str, float] = {
    "local": 1.0,
    "brt": 2.4,
    "metro": 5.2,
}

_FREIGHT_RAIL_MULTIPLIER = 3.5


def advance_construction(state: WorldState, config: SimConfig) -> WorldState:
    """Decrementa o tempo restante das ordens em construcao e efetiva conclusoes."""
    remaining_orders: list[ConstructionOrder] = []
    edge_by_id = {edge.id: edge for edge in state.edges}

    for order in state.construction_queue:
        order.remaining_epochs = max(0, order.remaining_epochs - 1)
        if order.remaining_epochs == 0:
            edge = edge_by_id.get(order.edge_id)
            if edge is not None:
                if order.layer == "passenger":
                    if order.target_modal in _PASSENGER_CAPACITY_MULTIPLIER:
                        edge.passenger_modal = order.target_modal  # type: ignore[assignment]
                        edge.passenger_capacity = round(
                            config.base_passenger_capacity
                            * _PASSENGER_CAPACITY_MULTIPLIER[order.target_modal],
                            4,
                        )
                elif order.layer == "freight" and order.target_modal == "rail":
                    edge.freight_modal = "rail"
                    edge.freight_capacity = round(
                        config.base_freight_capacity * _FREIGHT_RAIL_MULTIPLIER,
                        4,
                    )
                edge.saturated_streak = 0
        else:
            remaining_orders.append(order)

    state.construction_queue = remaining_orders
    return state


def _apply_far_brake(
    state: WorldState,
    config: SimConfig,
    incident_edges: dict[str, list[Edge]],
) -> None:
    for cell in sorted(state.cells, key=lambda c: c.id):
        if cell.cell_kind != "macro" or cell.role not in (
            "rural",
            "residential",
            "center",
            "subcenter",
        ):
            continue

        active_inc = incident_edges[cell.id]
        avg_inc_sat = (
            sum(e.saturation for e in active_inc) / len(active_inc) if active_inc else 0.0
        )

        if cell.impedance >= config.far_brake_impedance_threshold or avg_inc_sat >= 1.15:
            cell.brake_active = True
            cell.far_max = config.brake_far_max
        elif cell.brake_active:
            if (
                cell.impedance <= config.far_brake_impedance_threshold * 0.75
                and avg_inc_sat < 0.85
            ):
                cell.brake_active = False
                cell.far_max = config.default_far_max

        if not cell.brake_active:
            has_high_capacity_transit = any(
                e.passenger_modal in ("brt", "metro") for e in active_inc
            )
            if has_high_capacity_transit:
                cell.far_max = max(cell.far_max, round(config.default_far_max * 1.25, 4))
            else:
                cell.far_max = config.default_far_max


def _enqueue_modal_upgrades(state: WorldState, config: SimConfig) -> None:
    pending_passenger = {
        order.edge_id
        for order in state.construction_queue
        if order.layer == "passenger"
    }
    for edge in sorted(state.edges, key=lambda e: e.id):
        if not edge.active:
            continue
        if edge.id in pending_passenger:
            continue
        if edge.passenger_modal == "metro":
            continue
        if edge.saturated_streak >= config.saturation_streak_required:
            next_modal = "brt" if edge.passenger_modal == "local" else "metro"
            state.construction_queue.append(
                ConstructionOrder(
                    id=f"order_{state.epoch}_{edge.id}_p_{next_modal}",
                    edge_id=edge.id,
                    layer="passenger",
                    target_modal=next_modal,
                    remaining_epochs=config.construction_latency,
                    total_epochs=config.construction_latency,
                )
            )
            pending_passenger.add(edge.id)


def _enqueue_freight_separation(state: WorldState, config: SimConfig) -> None:
    pending_freight = {
        order.edge_id
        for order in state.construction_queue
        if order.layer == "freight"
    }
    for edge in sorted(state.edges, key=lambda e: e.id):
        if not edge.active:
            continue
        if edge.id in pending_freight:
            continue
        if edge.freight_modal != "road":
            continue
        if edge.freight_flow >= 10.0 and edge.saturated_streak >= config.saturation_streak_required:
            state.construction_queue.append(
                ConstructionOrder(
                    id=f"order_{state.epoch}_{edge.id}_f_rail",
                    edge_id=edge.id,
                    layer="freight",
                    target_modal="rail",
                    remaining_epochs=config.construction_latency,
                    total_epochs=config.construction_latency,
                )
            )
            pending_freight.add(edge.id)


def _apply_subcenter_nucleation(
    state: WorldState,
    config: SimConfig,
    adjacency: dict[str, list[str]],
) -> None:
    cell_by_id = {cell.id: cell for cell in state.cells}
    blocked_roles = {"center", "subcenter", "industrial"}

    for cell in sorted(state.cells, key=lambda c: c.id):
        if cell.cell_kind != "macro" or cell.role != "residential":
            continue
        if cell.population < 15.0 or cell.impedance < config.subcenter_nucleation_impedance:
            continue

        # Verifica vizinhos imediatos (incluindo macro-vizinhos conectados via praca)
        direct_nbs = [cell_by_id[nb_id] for nb_id in adjacency[cell.id]]
        if any(nb.role in blocked_roles for nb in direct_nbs):
            continue

        cell.role = "subcenter"
        cell.jobs = round(cell.jobs + 35.0, 4)


def _apply_pollution_buffer(
    state: WorldState,
    config: SimConfig,
    adjacency: dict[str, list[str]],
) -> None:
    cell_by_id = {cell.id: cell for cell in state.cells}

    for cell in sorted(state.cells, key=lambda c: c.id):
        if cell.role != "industrial" or cell.pollution < config.pollution_buffer_threshold:
            continue

        for nb_id in sorted(adjacency[cell.id]):
            nb = cell_by_id[nb_id]
            if (
                nb.cell_kind == "macro"
                and not nb.is_anchor
                and nb.role in ("rural", "residential")
                and nb.population < 40.0
            ):
                nb.role = "buffer"
                nb.jobs = round(max(nb.jobs, 8.0), 4)


def apply_homeostasis(state: WorldState, config: SimConfig) -> WorldState:
    """Executa as regras homeostaticas ativas conforme flags em SimConfig."""
    incident_edges: dict[str, list[Edge]] = {cell.id: [] for cell in state.cells}
    adjacency: dict[str, list[str]] = {cell.id: [] for cell in state.cells}

    for edge in state.edges:
        if edge.active:
            incident_edges[edge.source].append(edge)
            incident_edges[edge.target].append(edge)
            adjacency[edge.source].append(edge.target)
            adjacency[edge.target].append(edge.source)

    if config.enable_far_brake:
        _apply_far_brake(state, config, incident_edges)
    if config.enable_modal_upgrade:
        _enqueue_modal_upgrades(state, config)
    if config.enable_freight_separation:
        _enqueue_freight_separation(state, config)
    if config.enable_subcenter_nucleation:
        _apply_subcenter_nucleation(state, config, adjacency)
    if config.enable_pollution_buffer:
        _apply_pollution_buffer(state, config, adjacency)

    return state
