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
