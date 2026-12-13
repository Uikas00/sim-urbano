"""Regras homeostaticas plugaveis e fila de obras com latencia explicita."""

from __future__ import annotations

from typing import Any

from sim_urbano.core.config import SimConfig
from sim_urbano.core.models import (
    ConstructionOrder,
    Edge,
    EventKind,
    SimulationEvent,
    WorldState,
)

_PASSENGER_CAPACITY_MULTIPLIER: dict[str, float] = {
    "local": 1.0,
    "brt": 2.4,
    "metro": 5.2,
}

_FREIGHT_RAIL_MULTIPLIER = 3.5


def _emit_event(
    state: WorldState,
    kind: EventKind,
    entity_id: str,
    summary: str,
    metadata: dict[str, Any] | None = None,
) -> None:
    state.events.append(
        SimulationEvent(
            epoch=max(1, state.epoch),
            kind=kind,
            entity_id=entity_id,
            summary=summary,
            metadata=metadata if metadata is not None else {},
        )
    )


def advance_construction(state: WorldState, config: SimConfig) -> WorldState:
    """Decrementa o tempo restante das ordens em construcao e efetiva conclusoes."""
    remaining_orders: list[ConstructionOrder] = []
    edge_by_id = {edge.id: edge for edge in state.edges}

    for order in state.construction_queue:
        order.remaining_epochs = max(0, order.remaining_epochs - 1)
        if order.remaining_epochs == 0:
            edge = edge_by_id.get(order.edge_id)
            if edge is not None:
                upgraded = False
                if order.layer == "passenger":
                    if order.target_modal in _PASSENGER_CAPACITY_MULTIPLIER:
                        edge.passenger_modal = order.target_modal  # type: ignore[assignment]
                        edge.passenger_capacity = round(
                            config.base_passenger_capacity
                            * _PASSENGER_CAPACITY_MULTIPLIER[order.target_modal],
                            4,
                        )
                        upgraded = True
                elif order.layer == "freight" and order.target_modal == "rail":
                    edge.freight_modal = "rail"
                    edge.freight_capacity = round(
                        config.base_freight_capacity * _FREIGHT_RAIL_MULTIPLIER,
                        4,
                    )
                    upgraded = True
                edge.saturated_streak = 0
                if upgraded:
                    if order.layer == "passenger":
                        summary = (
                            f"Obra concluída em {edge.id}: modal de passageiros elevado "
                            f"para {order.target_modal.upper()}."
                        )
                    else:
                        summary = f"Obra concluída em {edge.id}: carga segregada em ferrovia."
                    _emit_event(
                        state,
                        "construction_completed",
                        edge.id,
                        summary,
                        {
                            "order_id": order.id,
                            "edge_id": edge.id,
                            "layer": order.layer,
                            "target_modal": order.target_modal,
                        },
                    )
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

        was_braked = cell.brake_active
        if cell.impedance >= config.far_brake_impedance_threshold or avg_inc_sat >= 1.15:
            reason = (
                "Impedância acima do limiar"
                if cell.impedance >= config.far_brake_impedance_threshold
                else "Saturação média das vias incidentes"
            )
            cell.brake_active = True
            cell.brake_reason = reason
            cell.far_max = config.brake_far_max
            if not was_braked:
                _emit_event(
                    state,
                    "far_brake_activated",
                    cell.id,
                    f"Freio FAR ativado em {cell.id}: {reason}.",
                    {
                        "reason": reason,
                        "impedance": cell.impedance,
                        "avg_sat": round(avg_inc_sat, 4),
                    },
                )
        elif was_braked:
            if (
                cell.impedance <= config.far_brake_impedance_threshold * 0.75
                and avg_inc_sat < 0.85
            ):
                cell.brake_active = False
                cell.brake_reason = None
                cell.far_max = config.default_far_max
                _emit_event(
                    state,
                    "far_brake_released",
                    cell.id,
                    f"Freio FAR liberado em {cell.id} após alívio de congestionamento.",
                    {
                        "impedance": cell.impedance,
                        "avg_sat": round(avg_inc_sat, 4),
                    },
                )


def _update_progressive_far_max(
    state: WorldState,
    config: SimConfig,
    incident_edges: dict[str, list[Edge]],
) -> None:
    for cell in sorted(state.cells, key=lambda c: c.id):
        if (
            cell.cell_kind != "macro"
            or cell.role not in ("rural", "residential", "center", "subcenter")
            or cell.brake_active
        ):
            continue

        active_inc = incident_edges[cell.id]
        if any(e.passenger_modal == "metro" for e in active_inc):
            infra_mult = config.metro_far_multiplier
        elif any(e.passenger_modal == "brt" for e in active_inc):
            infra_mult = config.brt_far_multiplier
        else:
            infra_mult = 1.0

        role_mult = (
            config.subcenter_far_multiplier
            if cell.role in ("center", "subcenter")
            else 1.0
        )
        cell.far_max = round(config.default_far_max * infra_mult * role_mult, 4)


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
            order = ConstructionOrder(
                id=f"order_{state.epoch}_{edge.id}_p_{next_modal}",
                edge_id=edge.id,
                layer="passenger",
                target_modal=next_modal,
                remaining_epochs=config.construction_latency,
                total_epochs=config.construction_latency,
            )
            state.construction_queue.append(order)
            pending_passenger.add(edge.id)
            _emit_event(
                state,
                "construction_started",
                edge.id,
                (
                    f"Obra iniciada em {edge.id}: upgrade para {next_modal.upper()} "
                    f"({config.construction_latency} épocas)."
                ),
                {
                    "order_id": order.id,
                    "edge_id": edge.id,
                    "layer": "passenger",
                    "target_modal": next_modal,
                    "remaining_epochs": config.construction_latency,
                },
            )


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
            order = ConstructionOrder(
                id=f"order_{state.epoch}_{edge.id}_f_rail",
                edge_id=edge.id,
                layer="freight",
                target_modal="rail",
                remaining_epochs=config.construction_latency,
                total_epochs=config.construction_latency,
            )
            state.construction_queue.append(order)
            pending_freight.add(edge.id)
            _emit_event(
                state,
                "construction_started",
                edge.id,
                (
                    f"Obra iniciada em {edge.id}: segregação ferroviária de carga "
                    f"({config.construction_latency} épocas)."
                ),
                {
                    "order_id": order.id,
                    "edge_id": edge.id,
                    "layer": "freight",
                    "target_modal": "rail",
                    "remaining_epochs": config.construction_latency,
                },
            )


def _apply_subcenter_nucleation(
    state: WorldState,
    config: SimConfig,
    adjacency: dict[str, list[str]],
    incident_edges: dict[str, list[Edge]],
) -> None:
    cell_by_id = {cell.id: cell for cell in state.cells}

    if config.nucleation_mode in ("k3_only", "losch_hybrid"):
        blocked_roles = {"center", "subcenter", "industrial"}
        for cell in sorted(state.cells, key=lambda c: c.id):
            if cell.cell_kind != "macro" or cell.role != "residential" or cell.is_anchor:
                continue
            if cell.population < 15.0 or cell.impedance < config.subcenter_nucleation_impedance:
                continue

            # Verifica vizinhos imediatos
            direct_nbs = [cell_by_id[nb_id] for nb_id in adjacency[cell.id]]
            if any(nb.role in blocked_roles for nb in direct_nbs):
                continue

            cell.role = "subcenter"
            cell.subcenter_kind = "k3"
            cell.jobs = round(cell.jobs + 35.0, 4)
            _emit_event(
                state,
                "subcenter_k3",
                cell.id,
                f"Novo subcentro K3 (isolamento) nucleado em {cell.id}.",
                {
                    "subcenter_kind": "k3",
                    "impedance": cell.impedance,
                    "population": cell.population,
                },
            )

    if config.nucleation_mode in ("k4_corridor", "losch_hybrid"):
        candidates: list[tuple[bool, float, str, Any, bool]] = []
        for cell in state.cells:
            if (
                cell.cell_kind != "macro"
                or cell.is_anchor
                or cell.role not in ("residential", "rural")
                or cell.population < 10.0
            ):
                continue

            active_inc = incident_edges[cell.id]
            has_transit = any(e.passenger_modal in ("brt", "metro") for e in active_inc)
            threshold = (
                config.k4_through_flow_threshold
                if has_transit
                else 1.5 * config.k4_through_flow_threshold
            )
            if cell.through_flow < threshold:
                continue

            candidates.append((not has_transit, -cell.through_flow, cell.id, cell, has_transit))

        candidates.sort(key=lambda item: (item[0], item[1], item[2]))
        for _, _, _, cell, has_transit in candidates:
            direct_nbs = [cell_by_id[nb_id] for nb_id in adjacency[cell.id]]
            if any(
                nb.role == "industrial" or nb.subcenter_kind == "k4"
                for nb in direct_nbs
            ):
                continue

            cell.role = "subcenter"
            cell.subcenter_kind = "k4"
            cell.jobs = round(cell.jobs + 40.0, 4)
            _emit_event(
                state,
                "subcenter_k4",
                cell.id,
                f"Novo subcentro K4 (corredor/TOD) nucleado em {cell.id}.",
                {
                    "subcenter_kind": "k4",
                    "through_flow": cell.through_flow,
                    "has_transit": has_transit,
                },
            )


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
                _emit_event(
                    state,
                    "buffer_created",
                    nb.id,
                    f"Buffer de poluição criado em {nb.id} adjacente a {cell.id}.",
                    {
                        "industrial_id": cell.id,
                        "pollution": cell.pollution,
                    },
                )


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
        _apply_subcenter_nucleation(state, config, adjacency, incident_edges)
    if config.enable_pollution_buffer:
        _apply_pollution_buffer(state, config, adjacency)
    if (
        config.enable_far_brake
        or config.enable_modal_upgrade
        or config.enable_subcenter_nucleation
    ):
        _update_progressive_far_max(state, config, incident_edges)

    return state
