"""Nucleo de configuracao, contratos de estado e geracao espacial."""

from sim_urbano.core.config import NucleationMode, SimConfig, get_preset_config
from sim_urbano.core.generator import generate_world
from sim_urbano.core.models import (
    Cell,
    ConstructionOrder,
    Edge,
    EpochMetrics,
    EventKind,
    SimulationEvent,
    SubcenterKind,
    WorldState,
)

__all__ = [
    "Cell",
    "ConstructionOrder",
    "Edge",
    "EpochMetrics",
    "EventKind",
    "NucleationMode",
    "SimConfig",
    "SimulationEvent",
    "SubcenterKind",
    "WorldState",
    "generate_world",
    "get_preset_config",
]
