"""Testes de contrato HTTP, serving estatico e determinismo da API FastAPI."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from sim_urbano.api.app import create_app
from sim_urbano.core.models import WorldState


def test_static_frontend_routes_serve_html_css_and_js(
    monkeypatch, tmp_path: Path
) -> None:
    # Garante resolucao relativa ao repositorio mesmo fora do diretorio raiz
    monkeypatch.chdir(tmp_path)
    client = TestClient(create_app())

    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert "text/html" in root_resp.headers["content-type"]
    assert "world-canvas" in root_resp.text
    for expected in (
        "select-nucleation-mode",
        "events-feed",
        "kpi-occupancy",
        "kpi-unmet",
        "kpi-unmet-card",
    ):
        assert expected in root_resp.text

    css_resp = client.get("/styles.css")
    assert css_resp.status_code == 200
    assert "text/css" in css_resp.headers["content-type"]
    assert "#world-canvas" in css_resp.text
    assert ".status-pill.error" in css_resp.text
    assert "#kpi-unmet-card.alert" in css_resp.text

    js_resp = client.get("/app.js")
    assert js_resp.status_code == 200
    assert "javascript" in js_resp.headers["content-type"]
    assert "/api/step" in js_resp.text
    for expected in (
        "select-nucleation-mode",
        "events-feed",
        "map_occupancy",
        "unmet_demand",
        "subcenter_kind",
        "brake_reason",
        "through_flow",
    ):
        assert expected in js_resp.text


def test_get_state_and_post_step_contracts() -> None:
    client = TestClient(create_app())

    r0 = client.get("/api/state")
    assert r0.status_code == 200
    s0 = WorldState.model_validate(r0.json())
    assert s0.epoch == 0
    assert s0.config.preset == "homeostatic"
    assert s0.config.seed == 42

    # Step default (1 epoca)
    r1 = client.post("/api/step")
    assert r1.status_code == 200
    s1 = WorldState.model_validate(r1.json())
    assert s1.epoch == 1
    assert len(s1.history) == 1

    # Step multiplo (5 epocas)
    r5 = client.post("/api/step", json={"steps": 5})
    assert r5.status_code == 200
    s6 = WorldState.model_validate(r5.json())
    assert s6.epoch == 6
    assert len(s6.history) == 6

    # Validacao 422 para steps invalidos
    assert client.post("/api/step", json={"steps": 0}).status_code == 422
    assert client.post("/api/step", json={"steps": 51}).status_code == 422


def test_post_reset_and_post_preset_contracts() -> None:
    client = TestClient(create_app())
    client.post("/api/step", json={"steps": 3})

    reset_resp = client.post(
        "/api/reset",
        json={
            "seed": 99,
            "geometry_mode": "oct_488",
            "target_cells": 36,
            "enable_far_brake": False,
        },
    )
    assert reset_resp.status_code == 200
    reset_state = WorldState.model_validate(reset_resp.json())
    assert reset_state.epoch == 0
    assert reset_state.history == []
    assert reset_state.config.seed == 99
    assert reset_state.config.geometry_mode == "oct_488"
    assert reset_state.config.enable_far_brake is False
    assert any(c.cell_kind == "plaza" for c in reset_state.cells)

    # Preset preserva seed e geometry_mode quando omitidos
    preset_resp = client.post("/api/preset", json={"preset": "rigid_radial"})
    assert preset_resp.status_code == 200
    preset_state = WorldState.model_validate(preset_resp.json())
    assert preset_state.epoch == 0
    assert preset_state.config.preset == "rigid_radial"
    assert preset_state.config.seed == 99
    assert preset_state.config.geometry_mode == "oct_488"
    assert preset_state.config.enable_far_brake is False
    assert preset_state.config.enable_modal_upgrade is False

    # Preset invalido retorna 422
    bad_preset = client.post("/api/preset", json={"preset": "inexistente"})
    assert bad_preset.status_code == 422

    # Reset e Preset aceitam nucleation_mode e rejeitam valor invalido com 422
    reset_k4 = client.post(
        "/api/reset",
        json={"preset": "homeostatic", "nucleation_mode": "k4_corridor"},
    )
    assert reset_k4.status_code == 200
    assert WorldState.model_validate(reset_k4.json()).config.nucleation_mode == "k4_corridor"

    preset_k3 = client.post(
        "/api/preset",
        json={"preset": "homeostatic", "nucleation_mode": "k3_only"},
    )
    assert preset_k3.status_code == 200
    assert WorldState.model_validate(preset_k3.json()).config.nucleation_mode == "k3_only"

    assert (
        client.post("/api/reset", json={"nucleation_mode": "k9_invalido"}).status_code
        == 422
    )
    assert (
        client.post(
            "/api/preset",
            json={"preset": "homeostatic", "nucleation_mode": "k9_invalido"},
        ).status_code
        == 422
    )


def test_toggle_edge_contract_and_404() -> None:
    client = TestClient(create_app())
    stepped = WorldState.model_validate(
        client.post("/api/step", json={"steps": 2}).json()
    )
    busiest = max(stepped.edges, key=lambda e: e.passenger_flow)
    assert busiest.active is True
    assert busiest.passenger_flow > 0.0

    off_resp = client.post(f"/api/edges/{busiest.id}/toggle")
    assert off_resp.status_code == 200
    off_state = WorldState.model_validate(off_resp.json())
    toggled_off = off_state.get_edge(busiest.id)
    assert toggled_off.active is False
    assert toggled_off.passenger_flow == 0.0
    assert toggled_off.freight_flow == 0.0
    assert toggled_off.saturation == 0.0
    assert toggled_off.saturated_streak == 0
    assert off_state.epoch == stepped.epoch
    assert len(off_state.history) == len(stepped.history)

    on_resp = client.post(f"/api/edges/{busiest.id}/toggle")
    assert on_resp.status_code == 200
    on_state = WorldState.model_validate(on_resp.json())
    assert on_state.get_edge(busiest.id).active is True

    missing_resp = client.post("/api/edges/edge_nao_existe/toggle")
    assert missing_resp.status_code == 404


def test_api_end_to_end_determinism() -> None:
    c1 = TestClient(create_app())
    c2 = TestClient(create_app())

    payload = {"preset": "homeostatic", "seed": 777, "geometry_mode": "hex_666"}
    c1.post("/api/preset", json=payload)
    c2.post("/api/preset", json=payload)

    s1 = c1.post("/api/step", json={"steps": 5})
    s2 = c2.post("/api/step", json={"steps": 5})

    assert s1.status_code == 200
    assert s2.status_code == 200
    assert s1.json() == s2.json()
