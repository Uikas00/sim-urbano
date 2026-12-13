"""Contratos Pydantic de estado da simulacao urbana."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from sim_urbano.core.config import SimConfig

Point2D = tuple[float, float]
CellKind = Literal["macro", "plaza"]
CellRole = Literal[
    "rural",
    "residential",
    "subcenter",
    "center",
    "resource",
    "industrial",
    "port",
    "buffer",
    "plaza_service",
]
PassengerModal = Literal["local", "brt", "metro"]
FreightModal = Literal["road", "rail"]
SubcenterKind = Literal["k3", "k4"]
EventKind = Literal[
    "subcenter_k3",
    "subcenter_k4",
    "construction_started",
    "construction_completed",
    "far_brake_activated",
    "far_brake_released",
    "buffer_created",
]


class Cell(BaseModel):
    """Macro-celula espacial ou praca intermediaria na malha urbana."""

    id: str
    polygon: list[Point2D]
    centroid: Point2D
    cell_kind: CellKind = "macro"
    role: CellRole = "rural"
    population: float = Field(default=0.0, ge=0.0)
    jobs: float = Field(default=0.0, ge=0.0)
    pollution: float = Field(default=0.0, ge=0.0)
    impedance: float = Field(default=0.0, ge=0.0)
    service_quality: float = Field(default=1.0, ge=0.0, le=1.0)
    far_max: float = Field(default=4.0, gt=0.0)
    brake_active: bool = False
    is_anchor: bool = False
    through_flow: float = Field(default=0.0, ge=0.0)
    subcenter_kind: SubcenterKind | None = None
    brake_reason: str | None = None


class Edge(BaseModel):
    """Aresta do grafo dual conectando duas celulas adjacentes."""

    id: str
    source: str
    target: str
    length: float = Field(gt=0.0)
    crosses_river: bool = False
    cost_multiplier: float = Field(default=1.0, ge=1.0)
    passenger_modal: PassengerModal = "local"
    freight_modal: FreightModal = "road"
    passenger_capacity: float = Field(default=100.0, gt=0.0)
    freight_capacity: float = Field(default=60.0, gt=0.0)
    passenger_flow: float = Field(default=0.0, ge=0.0)
    freight_flow: float = Field(default=0.0, ge=0.0)
    saturation: float = Field(default=0.0, ge=0.0)
    saturated_streak: int = Field(default=0, ge=0)
    active: bool = True


class ConstructionOrder(BaseModel):
    """Ordem de upgrade modal em fila de construcao com latencia explicita."""

    id: str
    edge_id: str
    layer: Literal["passenger", "freight"]
    target_modal: str
    remaining_epochs: int = Field(ge=0)
    total_epochs: int = Field(ge=1)


class SimulationEvent(BaseModel):
    """Evento estruturado emitido por regras urbanas durante uma epoca."""

    epoch: int = Field(ge=0)
    kind: EventKind
    entity_id: str
    summary: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class EpochMetrics(BaseModel):
    """Indicadores agregados registrados ao final de cada epoca."""

    epoch: int = Field(ge=0)
    total_population: float = Field(ge=0.0)
    total_jobs: float = Field(ge=0.0)
    mean_impedance: float = Field(ge=0.0)
    max_saturation: float = Field(ge=0.0)
    mean_service_quality: float = Field(ge=0.0, le=1.0)
    active_construction_orders: int = Field(default=0, ge=0)
    subcenter_count: int = Field(default=0, ge=0)
    brake_active_cells: int = Field(default=0, ge=0)
    total_capacity: float = Field(default=0.0, ge=0.0)
    map_occupancy: float = Field(default=0.0, ge=0.0)
    unmet_demand: float = Field(default=0.0, ge=0.0)
    k3_subcenter_count: int = Field(default=0, ge=0)
    k4_subcenter_count: int = Field(default=0, ge=0)
    event_kinds: list[EventKind] = Field(default_factory=list)


class WorldState(BaseModel):
    """Estado completo, puro e serializavel em JSON da simulacao."""

    epoch: int = Field(default=0, ge=0)
    config: SimConfig
    cells: list[Cell]
    edges: list[Edge]
    construction_queue: list[ConstructionOrder] = Field(default_factory=list)
    history: list[EpochMetrics] = Field(default_factory=list)
    river_line: list[Point2D] = Field(default_factory=list)
    bounds: tuple[float, float, float, float] = (0.0, 0.0, 100.0, 100.0)
    last_unmet_demand: float = Field(default=0.0, ge=0.0)
    events: list[SimulationEvent] = Field(default_factory=list)

    def get_cell(self, cell_id: str) -> Cell:
        """Retorna uma celula pelo id ou lança KeyError."""
        for cell in self.cells:
            if cell.id == cell_id:
                return cell
        raise KeyError(f"Celula nao encontrada: {cell_id}")

    def get_edge(self, edge_id: str) -> Edge:
        """Retorna uma aresta pelo id ou lança KeyError."""
        for edge in self.edges:
            if edge.id == edge_id:
                return edge
        raise KeyError(f"Aresta nao encontrada: {edge_id}")
