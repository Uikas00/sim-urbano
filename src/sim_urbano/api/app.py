"""Aplicacao FastAPI para controle da simulacao e serving do frontend estatico."""

from __future__ import annotations

from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from sim_urbano.core.config import GeometryMode, NucleationMode, PresetName, get_preset_config
from sim_urbano.core.generator import generate_world
from sim_urbano.core.models import WorldState
from sim_urbano.rules.pipeline import run_simulation, step_epoch

WEB_DIR = Path(__file__).resolve().parents[3] / "web"


class StepRequest(BaseModel):
    """Payload para avanco de 1 a 50 epocas."""

    steps: int = Field(default=1, ge=1, le=50)


class ResetRequest(BaseModel):
    """Payload opcional para reinicializar o mundo com overrides de configuracao."""

    preset: PresetName | None = None
    seed: int | None = None
    geometry_mode: GeometryMode | None = None
    target_cells: int | None = Field(default=None, ge=16, le=120)
    nucleation_mode: NucleationMode | None = None
    enable_far_brake: bool | None = None
    enable_modal_upgrade: bool | None = None
    enable_subcenter_nucleation: bool | None = None
    enable_freight_separation: bool | None = None
    enable_pollution_buffer: bool | None = None


class PresetRequest(BaseModel):
    """Payload para troca de preset nomeado."""

    preset: PresetName
    seed: int | None = None
    geometry_mode: GeometryMode | None = None
    nucleation_mode: NucleationMode | None = None


def create_app() -> FastAPI:
    """Fabrica da aplicacao FastAPI com estado em memoria isolado por instancia."""
    application = FastAPI(
        title="Simulador Urbano Procedural Homeostatico (v1)",
        version="0.1.0",
    )

    state_lock = Lock()
    current_state: WorldState = generate_world(get_preset_config("homeostatic", seed=42))

    @application.get("/api/state", response_model=WorldState)
    def get_state() -> WorldState:
        with state_lock:
            return current_state

    @application.post("/api/step", response_model=WorldState)
    def post_step(payload: StepRequest | None = Body(default=None)) -> WorldState:
        nonlocal current_state
        req = payload if payload is not None else StepRequest()
        with state_lock:
            if req.steps == 1:
                current_state = step_epoch(current_state, current_state.config)
            else:
                current_state = run_simulation(current_state, req.steps, current_state.config)
            return current_state

    @application.post("/api/reset", response_model=WorldState)
    def post_reset(payload: ResetRequest | None = Body(default=None)) -> WorldState:
        nonlocal current_state
        req = payload if payload is not None else ResetRequest()
        with state_lock:
            base_cfg = current_state.config
            seed = req.seed if req.seed is not None else base_cfg.seed
            geometry_mode = (
                req.geometry_mode if req.geometry_mode is not None else base_cfg.geometry_mode
            )
            target_cells = (
                req.target_cells if req.target_cells is not None else base_cfg.target_cells
            )
            nucleation_mode = (
                req.nucleation_mode
                if req.nucleation_mode is not None
                else base_cfg.nucleation_mode
            )

            flag_overrides: dict[str, Any] = {}
            for flag_name in (
                "enable_far_brake",
                "enable_modal_upgrade",
                "enable_subcenter_nucleation",
                "enable_freight_separation",
                "enable_pollution_buffer",
            ):
                val = getattr(req, flag_name)
                if val is not None:
                    flag_overrides[flag_name] = val

            if req.preset is not None:
                new_cfg = get_preset_config(
                    req.preset,
                    seed=seed,
                    geometry_mode=geometry_mode,
                    target_cells=target_cells,
                    nucleation_mode=nucleation_mode,
                    **flag_overrides,
                )
            else:
                updates: dict[str, Any] = {
                    "seed": seed,
                    "geometry_mode": geometry_mode,
                    "target_cells": target_cells,
                    "nucleation_mode": nucleation_mode,
                    **flag_overrides,
                }
                new_cfg = base_cfg.model_copy(update=updates)

            current_state = generate_world(new_cfg)
            return current_state

    @application.post("/api/preset", response_model=WorldState)
    def post_preset(payload: PresetRequest) -> WorldState:
        nonlocal current_state
        with state_lock:
            base_cfg = current_state.config
            new_cfg = get_preset_config(
                payload.preset,
                seed=payload.seed if payload.seed is not None else base_cfg.seed,
                geometry_mode=(
                    payload.geometry_mode
                    if payload.geometry_mode is not None
                    else base_cfg.geometry_mode
                ),
                target_cells=base_cfg.target_cells,
                nucleation_mode=(
                    payload.nucleation_mode
                    if payload.nucleation_mode is not None
                    else base_cfg.nucleation_mode
                ),
            )
            current_state = generate_world(new_cfg)
            return current_state

    @application.post("/api/edges/{edge_id}/toggle", response_model=WorldState)
    def toggle_edge(edge_id: str) -> WorldState:
        with state_lock:
            try:
                edge = current_state.get_edge(edge_id)
            except KeyError as exc:
                raise HTTPException(
                    status_code=404,
                    detail=f"Aresta nao encontrada: {edge_id}",
                ) from exc

            edge.active = not edge.active
            if not edge.active:
                edge.passenger_flow = 0.0
                edge.freight_flow = 0.0
                edge.saturation = 0.0
                edge.saturated_streak = 0
            return current_state

    @application.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        index_path = WEB_DIR / "index.html"
        if not index_path.exists():
            raise HTTPException(status_code=404, detail="Frontend web/index.html nao encontrado.")
        return FileResponse(index_path)

    if WEB_DIR.exists():
        application.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")

    return application


app = create_app()
