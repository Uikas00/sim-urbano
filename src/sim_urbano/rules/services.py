"""Avaliacao de qualidade dos servicos urbanos sob congestao e proximidade."""

from __future__ import annotations

from sim_urbano.core.config import SimConfig
from sim_urbano.core.models import Edge, WorldState


def evaluate_services(state: WorldState, config: SimConfig) -> WorldState:
    """Atualiza cell.service_quality em [0.0, 1.0] baseado em impedancia e saturacao."""
    del config  # Reservado para parametrizacao futura mantendo assinatura uniforme

    cell_by_id = {cell.id: cell for cell in state.cells}
    incident_edges: dict[str, list[Edge]] = {cell.id: [] for cell in state.cells}
    adjacency: dict[str, list[str]] = {cell.id: [] for cell in state.cells}

    for edge in state.edges:
        if edge.active:
            incident_edges[edge.source].append(edge)
            incident_edges[edge.target].append(edge)
            adjacency[edge.source].append(edge.target)
            adjacency[edge.target].append(edge.source)

    for cell in state.cells:
        active_inc = incident_edges[cell.id]
        if not active_inc:
            cell.service_quality = 0.0
            continue

        avg_inc_sat = sum(e.saturation for e in active_inc) / len(active_inc)
        attenuation = 1.0
        if cell.cell_kind == "macro":
            neighbors = [cell_by_id[nb_id] for nb_id in adjacency[cell.id]]
            if any(nb.role == "plaza_service" for nb in neighbors):
                attenuation *= 0.82
            if cell.role in ("center", "subcenter") or any(
                nb.role in ("center", "subcenter") for nb in neighbors
            ):
                attenuation *= 0.85

        penalty = (0.35 * cell.impedance + 0.25 * avg_inc_sat) * attenuation
        cell.service_quality = round(1.0 / (1.0 + max(0.0, penalty)), 4)

    return state
