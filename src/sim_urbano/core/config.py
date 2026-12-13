"""Configuracoes e presets da simulacao urbana homeostatica."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

GeometryMode = Literal["hex_666", "oct_488"]
PresetName = Literal["homeostatic", "rigid_radial", "japan_far_only"]
NucleationMode = Literal["k3_only", "k4_corridor", "losch_hybrid"]


class SimConfig(BaseModel):
    """Parametros determinísticos e flags de regras do simulador."""

    seed: int = 42
    preset: PresetName = "homeostatic"
    geometry_mode: GeometryMode = "hex_666"
    target_cells: int = Field(default=42, ge=16, le=120)
    nucleation_mode: NucleationMode = "losch_hybrid"

    # Dinamica macro-urbana e transporte
    growth_base_delta: float = Field(default=11.0, gt=0.0)
    superlinear_exponent: float = Field(default=1.15, gt=0.0)
    freight_road_weight: float = Field(default=2.5, ge=1.0)
    construction_latency: int = Field(default=3, ge=1)
    river_cost_multiplier: float = Field(default=3.0, ge=1.0)

    # Capacidades basicas das arestas
    base_passenger_capacity: float = Field(default=100.0, gt=0.0)
    base_freight_capacity: float = Field(default=60.0, gt=0.0)

    # Limiares homeostaticos
    saturation_upgrade_threshold: float = Field(default=0.85, gt=0.0, le=2.0)
    saturation_streak_required: int = Field(default=2, ge=1)
    far_brake_impedance_threshold: float = Field(default=1.5, gt=0.0)
    subcenter_nucleation_impedance: float = Field(default=1.8, gt=0.0)
    default_far_max: float = Field(default=4.0, gt=0.0)
    brake_far_max: float = Field(default=1.5, gt=0.0)
    pollution_buffer_threshold: float = Field(default=0.7, gt=0.0)

    # Verticalizacao progressiva (estilo japones) e nucleacao K4 de Lösch
    brt_far_multiplier: float = Field(default=1.65, ge=1.0)
    metro_far_multiplier: float = Field(default=2.8, ge=1.0)
    subcenter_far_multiplier: float = Field(default=1.35, ge=1.0)
    k4_through_flow_threshold: float = Field(default=28.0, gt=0.0)
    k4_local_friction_factor: float = Field(default=1.35, ge=1.0)

    # Flags plugaveis do pipeline de regras
    enable_far_brake: bool = True
    enable_modal_upgrade: bool = True
    enable_subcenter_nucleation: bool = True
    enable_freight_separation: bool = True
    enable_pollution_buffer: bool = True

    @classmethod
    def from_preset(cls, preset: PresetName, **overrides: Any) -> SimConfig:
        """Instancia um SimConfig aplicando um preset nomeado."""
        return get_preset_config(preset, **overrides)


_PRESET_FLAGS: dict[PresetName, dict[str, bool]] = {
    "homeostatic": {
        "enable_far_brake": True,
        "enable_modal_upgrade": True,
        "enable_subcenter_nucleation": True,
        "enable_freight_separation": True,
        "enable_pollution_buffer": True,
    },
    "rigid_radial": {
        "enable_far_brake": False,
        "enable_modal_upgrade": False,
        "enable_subcenter_nucleation": False,
        "enable_freight_separation": False,
        "enable_pollution_buffer": False,
    },
    "japan_far_only": {
        "enable_far_brake": True,
        "enable_modal_upgrade": False,
        "enable_subcenter_nucleation": False,
        "enable_freight_separation": False,
        "enable_pollution_buffer": False,
    },
}


def get_preset_config(preset: PresetName, **overrides: Any) -> SimConfig:
    """Retorna um SimConfig configurado para o preset informado."""
    if preset not in _PRESET_FLAGS:
        raise ValueError(f"Preset desconhecido: {preset}")
    params: dict[str, Any] = {"preset": preset, **_PRESET_FLAGS[preset], **overrides}
    return SimConfig(**params)
