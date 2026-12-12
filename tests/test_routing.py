"""Testes unitarios para roteamento dual, peso viario 2.5x e corte de arestas."""

from __future__ import annotations

import pytest

from sim_urbano.core.config import SimConfig
from sim_urbano.core.generator import generate_world
from sim_urbano.rules.demand import inject_demand
from sim_urbano.rules.routing import DISCONNECTION_IMPEDANCE_PENALTY, route_flows


def test_route_flows_populates_passenger_and_freight_and_respects_river_cost() -> None:
    cfg = SimConfig(seed=42, geometry_mode="hex_666", target_cells=42)
    state = generate_world(cfg)
    state = inject_demand(state, cfg)
    state = route_flows(state, cfg)

    assert sum(e.passenger_flow for e in state.edges) > 0.0
    assert sum(e.freight_flow for e in state.edges) > 0.0
    assert any(e.saturation > 0.0 for e in state.edges)

    river_edges = [e for e in state.edges if e.crosses_river]
    assert all(e.cost_multiplier == pytest.approx(3.0) for e in river_edges)


def test_freight_road_weight_increases_saturation_compared_to_rail() -> None:
    cfg = SimConfig(seed=42, geometry_mode="hex_666", target_cells=42)
    base_state = inject_demand(generate_world(cfg), cfg)

    road_state = route_flows(base_state.model_copy(deep=True), cfg)

    rail_state = base_state.model_copy(deep=True)
    for edge in rail_state.edges:
        edge.freight_modal = "rail"
        edge.freight_capacity = cfg.base_freight_capacity * 3.5
    rail_state = route_flows(rail_state, cfg)

    freight_edges_road = [e for e in road_state.edges if e.freight_flow > 0.0]
    assert len(freight_edges_road) > 0

    road_by_id = {e.id: e for e in road_state.edges}
    rail_by_id = {e.id: e for e in rail_state.edges}

    total_sat_road = sum(road_by_id[e.id].saturation for e in freight_edges_road)
    total_sat_rail = sum(rail_by_id[e.id].saturation for e in freight_edges_road)
    assert total_sat_road > total_sat_rail


def test_edge_cut_redistributes_flow_and_isolated_cell_handles_no_path() -> None:
    cfg = SimConfig(seed=42, geometry_mode="hex_666", target_cells=42)
    state = inject_demand(generate_world(cfg), cfg)
    baseline = route_flows(state.model_copy(deep=True), cfg)

    # Corta a aresta com maior fluxo de passageiros
    busiest = max(baseline.edges, key=lambda e: e.passenger_flow)
    assert busiest.passenger_flow > 0.0

    cut_state = state.model_copy(deep=True)
    cut_state.get_edge(busiest.id).active = False
    cut_state = route_flows(cut_state, cfg)

    assert cut_state.get_edge(busiest.id).passenger_flow == 0.0
    assert cut_state.get_edge(busiest.id).saturation == 0.0
    assert sum(e.passenger_flow for e in cut_state.edges) > 0.0

    # Isola completamente o centro urbano cortando todas as arestas incidentes
    isolated_state = state.model_copy(deep=True)
    center = next(c for c in isolated_state.cells if c.role == "center")
    for edge in isolated_state.edges:
        if edge.source == center.id or edge.target == center.id:
            edge.active = False

    isolated_state = route_flows(isolated_state, cfg)
    assert isolated_state.get_cell(center.id).impedance == pytest.approx(
        DISCONNECTION_IMPEDANCE_PENALTY
    )
