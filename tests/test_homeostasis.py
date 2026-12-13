"""Testes unitarios para pipeline homeostatico, latencia de obras e comparacao A/B."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from sim_urbano.core.config import get_preset_config
from sim_urbano.core.generator import generate_world
from sim_urbano.core.models import ConstructionOrder
from sim_urbano.rules.pipeline import run_simulation, step_epoch


@pytest.mark.parametrize("geometry_mode", ["hex_666", "oct_488"])
def test_multi_epoch_determinism(geometry_mode: str) -> None:
    cfg1 = get_preset_config("homeostatic", seed=42, geometry_mode=geometry_mode)
    cfg2 = get_preset_config("homeostatic", seed=42, geometry_mode=geometry_mode)

    end1 = run_simulation(generate_world(cfg1), epochs=15, config=cfg1)
    end2 = run_simulation(generate_world(cfg2), epochs=15, config=cfg2)

    assert end1.model_dump_json() == end2.model_dump_json()


def test_step_epoch_is_pure_and_does_not_mutate_input() -> None:
    cfg = get_preset_config("homeostatic", seed=42)
    initial = generate_world(cfg)
    snapshot_before = initial.model_dump_json()

    next_state = step_epoch(initial, cfg)

    assert initial.model_dump_json() == snapshot_before
    assert initial.epoch == 0
    assert next_state.epoch == 1
    assert len(next_state.history) == 1


def test_construction_latency_respects_exact_countdown() -> None:
    cfg = get_preset_config(
        "homeostatic",
        seed=42,
        construction_latency=3,
        enable_modal_upgrade=False,
        enable_freight_separation=False,
    )
    state = generate_world(cfg)
    target_edge = state.edges[0]
    base_cap = target_edge.passenger_capacity

    state.construction_queue.append(
        ConstructionOrder(
            id="test_order_1",
            edge_id=target_edge.id,
            layer="passenger",
            target_modal="brt",
            remaining_epochs=3,
            total_epochs=3,
        )
    )

    # Epoca 1 (restam 2) e Epoca 2 (resta 1): capacidade nao muda
    s1 = step_epoch(state, cfg)
    assert s1.get_edge(target_edge.id).passenger_modal == "local"
    assert s1.get_edge(target_edge.id).passenger_capacity == pytest.approx(base_cap)
    assert len(s1.construction_queue) == 1
    assert s1.construction_queue[0].remaining_epochs == 2

    s2 = step_epoch(s1, cfg)
    assert s2.get_edge(target_edge.id).passenger_modal == "local"
    assert s2.get_edge(target_edge.id).passenger_capacity == pytest.approx(base_cap)
    assert len(s2.construction_queue) == 1
    assert s2.construction_queue[0].remaining_epochs == 1

    # Epoca 3 (chega a 0): efetiva upgrade exatamente na 3a epoca
    s3 = step_epoch(s2, cfg)
    assert s3.get_edge(target_edge.id).passenger_modal == "brt"
    assert s3.get_edge(target_edge.id).passenger_capacity == pytest.approx(
        cfg.base_passenger_capacity * 2.4
    )
    assert len(s3.construction_queue) == 0


def test_homeostatic_rules_activate_while_rigid_radial_remains_inert() -> None:
    homeo_cfg = get_preset_config("homeostatic", seed=42, geometry_mode="hex_666")
    rigid_cfg = get_preset_config("rigid_radial", seed=42, geometry_mode="hex_666")

    homeo_end = run_simulation(generate_world(homeo_cfg), epochs=20, config=homeo_cfg)
    rigid_end = run_simulation(generate_world(rigid_cfg), epochs=20, config=rigid_cfg)

    # Homeostatic ativa freio, subcentro, upgrade modal, ferrovia e buffer
    assert any(m.brake_active_cells > 0 for m in homeo_end.history)
    assert any(c.role == "subcenter" for c in homeo_end.cells)
    assert any(e.passenger_modal in ("brt", "metro") for e in homeo_end.edges)
    assert any(e.freight_modal == "rail" for e in homeo_end.edges)
    assert any(c.role == "buffer" for c in homeo_end.cells)

    # Rigid Radial mantem todas as regras inertes
    assert all(m.brake_active_cells == 0 for m in rigid_end.history)
    assert not any(c.role == "subcenter" for c in rigid_end.cells)
    assert all(e.passenger_modal == "local" for e in rigid_end.edges)
    assert all(e.freight_modal == "road" for e in rigid_end.edges)
    assert not any(c.role == "buffer" for c in rigid_end.cells)
    assert len(rigid_end.construction_queue) == 0


@pytest.mark.parametrize("geometry_mode", ["hex_666", "oct_488"])
def test_ab_homeostatic_outperforms_rigid_radial_over_20_epochs(
    geometry_mode: str,
) -> None:
    homeo_cfg = get_preset_config("homeostatic", seed=42, geometry_mode=geometry_mode)
    rigid_cfg = get_preset_config("rigid_radial", seed=42, geometry_mode=geometry_mode)

    homeo_end = run_simulation(generate_world(homeo_cfg), epochs=20, config=homeo_cfg)
    rigid_end = run_simulation(generate_world(rigid_cfg), epochs=20, config=rigid_cfg)

    homeo_final = homeo_end.history[-1]
    rigid_final = rigid_end.history[-1]

    assert homeo_final.mean_impedance < rigid_final.mean_impedance
    assert homeo_final.mean_service_quality > rigid_final.mean_service_quality


def test_core_and_rules_have_no_api_or_web_imports() -> None:
    forbidden = {"fastapi", "uvicorn", "starlette", "sim_urbano.api"}
    src_root = Path(__file__).resolve().parents[1] / "src" / "sim_urbano"

    for subpkg in ("core", "rules"):
        for py_file in (src_root / subpkg).glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                else:
                    names = []
                for name in names:
                    assert not any(
                        name == mod or name.startswith(f"{mod}.") for mod in forbidden
                    ), f"Import proibido '{name}' em {py_file}"


def test_35_epoch_runway_progressive_far_and_unclamped_services() -> None:
    cfg = get_preset_config("homeostatic", seed=42, geometry_mode="hex_666")
    end_state = run_simulation(generate_world(cfg), epochs=35, config=cfg)

    pop_20 = end_state.history[19].total_population
    pop_35 = end_state.history[34].total_population
    assert pop_35 > pop_20

    epochs_under_98 = sum(1 for m in end_state.history if m.map_occupancy < 0.98)
    assert epochs_under_98 >= 25

    # Verticalizacao progressiva: celulas nao-freadas com BRT/Metro tem far_max > default_far_max
    transit_node_ids = {
        nid
        for e in end_state.edges
        if e.active and e.passenger_modal in ("brt", "metro")
        for nid in (e.source, e.target)
    }
    unbraked_transit_cells = [
        c
        for c in end_state.cells
        if c.id in transit_node_ids
        and c.cell_kind == "macro"
        and not c.is_anchor
        and c.role in ("rural", "residential", "center", "subcenter")
        and not c.brake_active
    ]
    unbraked_local_cells = [
        c
        for c in end_state.cells
        if c.id not in transit_node_ids
        and c.cell_kind == "macro"
        and not c.is_anchor
        and c.role in ("rural", "residential")
        and not c.brake_active
    ]
    assert len(unbraked_transit_cells) > 0
    assert len(unbraked_local_cells) > 0
    assert max(c.far_max for c in unbraked_transit_cells) > cfg.default_far_max
    assert max(c.far_max for c in unbraked_transit_cells) > max(
        c.far_max for c in unbraked_local_cells
    )

    # Qualidade de servico varia continuamente sem travamento artificial em 1.0
    qualities = [m.mean_service_quality for m in end_state.history]
    assert all(0.0 < q < 1.0 for q in qualities)
    assert len(set(qualities)) > 5


def test_low_far_max_exposes_unmet_demand_and_high_occupancy() -> None:
    cfg = get_preset_config(
        "homeostatic",
        seed=42,
        geometry_mode="hex_666",
        default_far_max=0.6,
        brake_far_max=0.4,
    )
    end_state = run_simulation(generate_world(cfg), epochs=25, config=cfg)

    assert any(m.unmet_demand > 0.0 for m in end_state.history)
    assert end_state.history[-1].unmet_demand > 0.0
    assert end_state.last_unmet_demand > 0.0
    assert max(m.map_occupancy for m in end_state.history) >= 0.95


def test_losch_nucleation_modes_ab_comparison() -> None:
    k3_cfg = get_preset_config(
        "homeostatic", seed=42, geometry_mode="hex_666", nucleation_mode="k3_only"
    )
    k4_cfg = get_preset_config(
        "homeostatic", seed=42, geometry_mode="hex_666", nucleation_mode="k4_corridor"
    )
    hybrid_cfg = get_preset_config(
        "homeostatic", seed=42, geometry_mode="hex_666", nucleation_mode="losch_hybrid"
    )

    k3_end = run_simulation(generate_world(k3_cfg), epochs=35, config=k3_cfg)
    k4_end = run_simulation(generate_world(k4_cfg), epochs=35, config=k4_cfg)
    hybrid_end_a = run_simulation(generate_world(hybrid_cfg), epochs=35, config=hybrid_cfg)
    hybrid_end_b = run_simulation(generate_world(hybrid_cfg), epochs=35, config=hybrid_cfg)

    # k3_only gera apenas K3
    assert k3_end.history[-1].k3_subcenter_count > 0
    assert k3_end.history[-1].k4_subcenter_count == 0
    assert all(
        c.subcenter_kind == "k3" for c in k3_end.cells if c.role == "subcenter"
    )
    assert any(ev.kind == "subcenter_k3" for ev in k3_end.events)
    assert not any(ev.kind == "subcenter_k4" for ev in k3_end.events)

    # k4_corridor gera apenas K4
    assert k4_end.history[-1].k4_subcenter_count > 0
    assert k4_end.history[-1].k3_subcenter_count == 0
    assert all(
        c.subcenter_kind == "k4" for c in k4_end.cells if c.role == "subcenter"
    )
    assert any(ev.kind == "subcenter_k4" for ev in k4_end.events)
    assert not any(ev.kind == "subcenter_k3" for ev in k4_end.events)

    # losch_hybrid permite coexistencia deterministica e sincronia de eventos/metricas
    assert hybrid_end_a.history[-1].k3_subcenter_count > 0
    assert hybrid_end_a.history[-1].k4_subcenter_count > 0
    assert hybrid_end_a.model_dump_json() == hybrid_end_b.model_dump_json()

    event_kinds_seen = {ev.kind for ev in hybrid_end_a.events}
    assert {
        "subcenter_k3",
        "subcenter_k4",
        "construction_started",
        "construction_completed",
        "far_brake_activated",
        "buffer_created",
    }.issubset(event_kinds_seen)

    for ev in hybrid_end_a.events:
        assert 1 <= ev.epoch <= hybrid_end_a.epoch
        metrics_for_epoch = hybrid_end_a.history[ev.epoch - 1]
        assert metrics_for_epoch.epoch == ev.epoch
        assert ev.kind in metrics_for_epoch.event_kinds

    # Celulas com freio ativo possuem brake_reason legivel; liberadas limpam para None
    assert any(
        c.brake_active and c.brake_reason is not None for c in hybrid_end_a.cells
    )
    assert all(
        c.brake_reason is None for c in hybrid_end_a.cells if not c.brake_active
    )
