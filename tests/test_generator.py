"""Testes unitarios para configuracao, modelos e gerador espacial deterministico."""

from __future__ import annotations

import networkx as nx
import pytest

from sim_urbano.core.config import SimConfig, get_preset_config
from sim_urbano.core.generator import generate_world
from sim_urbano.core.models import WorldState


def _to_nx_graph(state: WorldState) -> nx.Graph:
    graph = nx.Graph()
    for cell in state.cells:
        graph.add_node(cell.id)
    for edge in state.edges:
        graph.add_edge(edge.source, edge.target)
    return graph


def _polygon_area(polygon: list[tuple[float, float]]) -> float:
    n = len(polygon)
    area = 0.0
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        area += x1 * y2 - x2 * y1
    return abs(area) * 0.5


@pytest.mark.parametrize("geometry_mode", ["hex_666", "oct_488"])
def test_determinism_same_seed_produces_identical_json(geometry_mode: str) -> None:
    cfg1 = SimConfig(seed=123, geometry_mode=geometry_mode, target_cells=42)
    cfg2 = SimConfig(seed=123, geometry_mode=geometry_mode, target_cells=42)

    world1 = generate_world(cfg1)
    world2 = generate_world(cfg2)

    assert world1.model_dump_json() == world2.model_dump_json()


@pytest.mark.parametrize("geometry_mode", ["hex_666", "oct_488"])
def test_world_connectivity_river_and_anchors(geometry_mode: str) -> None:
    cfg = SimConfig(seed=42, geometry_mode=geometry_mode, target_cells=42)
    state = generate_world(cfg)

    graph = _to_nx_graph(state)
    assert nx.is_connected(graph)

    macro_cells = [c for c in state.cells if c.cell_kind == "macro"]
    assert len(macro_cells) == 42

    for cell in state.cells:
        assert len(cell.polygon) >= 4
        assert _polygon_area(cell.polygon) > 0.0

    river_edges = [e for e in state.edges if e.crosses_river]
    land_edges = [e for e in state.edges if not e.crosses_river]
    assert len(river_edges) > 0
    assert len(land_edges) > 0
    assert all(e.cost_multiplier == pytest.approx(3.0) for e in river_edges)
    assert all(e.cost_multiplier == pytest.approx(1.0) for e in land_edges)

    centers = [c for c in state.cells if c.role == "center"]
    resources = [c for c in state.cells if c.role == "resource"]
    industrials = [c for c in state.cells if c.role == "industrial"]
    ports = [c for c in state.cells if c.role == "port"]

    assert len(centers) == 1
    assert len(resources) == 1
    assert len(industrials) == 1
    assert len(ports) == 1

    assert resources[0].is_anchor is True
    assert ports[0].is_anchor is True
    assert centers[0].is_anchor is False

    # Industrial deve ser adjacente a ancora resource
    assert graph.has_edge(resources[0].id, industrials[0].id)
    # Resource ao norte (y menor) e Port ao sul (y maior)
    assert resources[0].centroid[1] < ports[0].centroid[1]


def test_oct_488_has_macro_octagons_and_plazas() -> None:
    cfg = SimConfig(seed=99, geometry_mode="oct_488", target_cells=42)
    state = generate_world(cfg)

    macros = [c for c in state.cells if c.cell_kind == "macro"]
    plazas = [c for c in state.cells if c.cell_kind == "plaza"]

    assert len(macros) == 42
    assert len(plazas) > 0
    assert all(len(c.polygon) == 8 for c in macros)
    assert all(len(p.polygon) == 4 and p.role == "plaza_service" for p in plazas)

    graph = _to_nx_graph(state)
    for plaza in plazas:
        neighbors = list(graph.neighbors(plaza.id))
        assert len(neighbors) == 4
        assert all(state.get_cell(nb).cell_kind == "macro" for nb in neighbors)


@pytest.mark.parametrize("geometry_mode", ["hex_666", "oct_488"])
def test_world_state_json_roundtrip(geometry_mode: str) -> None:
    cfg = SimConfig(seed=7, geometry_mode=geometry_mode, target_cells=36)
    state = generate_world(cfg)

    raw_json = state.model_dump_json()
    restored = WorldState.model_validate_json(raw_json)
    assert restored == state


def test_presets_configure_rule_flags() -> None:
    homeo = get_preset_config("homeostatic")
    rigid = get_preset_config("rigid_radial")
    japan = get_preset_config("japan_far_only")

    assert homeo.enable_far_brake is True
    assert homeo.enable_modal_upgrade is True
    assert homeo.enable_subcenter_nucleation is True
    assert homeo.enable_freight_separation is True
    assert homeo.enable_pollution_buffer is True

    assert rigid.enable_far_brake is False
    assert rigid.enable_modal_upgrade is False
    assert rigid.enable_subcenter_nucleation is False
    assert rigid.enable_freight_separation is False
    assert rigid.enable_pollution_buffer is False

    assert japan.enable_far_brake is True
    assert japan.enable_modal_upgrade is False
    assert japan.enable_subcenter_nucleation is False


@pytest.mark.parametrize("geometry_mode", ["hex_666", "oct_488"])
@pytest.mark.parametrize("target_cells", [30, 37, 48, 60])
def test_varied_target_cells_stay_connected_and_valid(
    geometry_mode: str, target_cells: int
) -> None:
    cfg = SimConfig(seed=2026, geometry_mode=geometry_mode, target_cells=target_cells)
    state = generate_world(cfg)

    macro_cells = [c for c in state.cells if c.cell_kind == "macro"]
    assert len(macro_cells) == target_cells
    assert nx.is_connected(_to_nx_graph(state))
    assert any(e.crosses_river and e.cost_multiplier == pytest.approx(3.0) for e in state.edges)

