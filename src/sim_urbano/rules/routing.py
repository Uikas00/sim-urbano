"""Roteamento dual (Passageiros e Carga Pesada) sobre o grafo de adjacencia."""

from __future__ import annotations

import statistics

import networkx as nx

from sim_urbano.core.config import SimConfig
from sim_urbano.core.models import Edge, WorldState

_PASSENGER_MODAL_FACTOR: dict[str, float] = {
    "local": 1.0,
    "brt": 0.7,
    "metro": 0.45,
}

_FREIGHT_MODAL_FACTOR: dict[str, float] = {
    "road": 1.0,
    "rail": 0.45,
}

DISCONNECTION_IMPEDANCE_PENALTY = 5.0


def _build_active_graph(
    state: WorldState,
) -> tuple[nx.Graph, dict[tuple[str, str], Edge]]:
    graph = nx.Graph()
    for cell in state.cells:
        graph.add_node(cell.id)

    edge_lookup: dict[tuple[str, str], Edge] = {}
    for edge in state.edges:
        edge.passenger_flow = 0.0
        edge.freight_flow = 0.0
        if not edge.active:
            edge.saturation = 0.0
            edge.saturated_streak = 0
            continue

        p_factor = _PASSENGER_MODAL_FACTOR[edge.passenger_modal]
        f_factor = _FREIGHT_MODAL_FACTOR[edge.freight_modal]
        p_weight = edge.length * edge.cost_multiplier * p_factor
        f_weight = edge.length * edge.cost_multiplier * f_factor

        graph.add_edge(
            edge.source,
            edge.target,
            edge_id=edge.id,
            passenger_weight=p_weight,
            freight_weight=f_weight,
        )
        edge_lookup[(edge.source, edge.target)] = edge
        edge_lookup[(edge.target, edge.source)] = edge

    return graph, edge_lookup


def _reference_edge_length(state: WorldState) -> float:
    lengths = [edge.length for edge in state.edges if edge.length > 0.0]
    return statistics.median(lengths) if lengths else 10.0


def _route_passengers(
    state: WorldState,
    graph: nx.Graph,
    edge_lookup: dict[tuple[str, str], Edge],
    ref_len: float,
) -> dict[str, list[tuple[float, float, list[Edge]]]]:
    """Atribui fluxos de passageiros via modelo gravitacional e caminhos minimos."""
    cell_by_id = {c.id: c for c in state.cells}
    origins = sorted([c for c in state.cells if c.population > 0.0], key=lambda c: c.id)
    job_hubs = sorted([c for c in state.cells if c.jobs > 0.0], key=lambda c: c.id)

    origin_trips: dict[str, list[tuple[float, float, list[Edge]]]] = {}
    if not job_hubs:
        return origin_trips

    for orig in origins:
        distances, paths = nx.single_source_dijkstra(
            graph,
            source=orig.id,
            weight="passenger_weight",
        )

        attractiveness: list[tuple[str, float, float, list[str], list[Edge]]] = []
        for dest in job_hubs:
            if dest.id not in distances:
                continue
            raw_cost = float(distances[dest.id])
            norm_cost = (0.35 if dest.id == orig.id else raw_cost / ref_len)
            score = dest.jobs / ((norm_cost ** 2) + 0.25)
            path_nodes = paths[dest.id]
            path_edges = [
                edge_lookup[(path_nodes[i], path_nodes[i + 1])]
                for i in range(len(path_nodes) - 1)
            ]
            attractiveness.append((dest.id, score, norm_cost, path_nodes, path_edges))

        if not attractiveness:
            origin_trips[orig.id] = []
            continue

        total_score = sum(item[1] for item in attractiveness)
        commuters = orig.population * 0.55
        trips: list[tuple[float, float, list[Edge]]] = []
        for dest_id, score, norm_cost, path_nodes, path_edges in attractiveness:
            share = score / total_score if total_score > 0.0 else 0.0
            flow = commuters * share
            if dest_id != orig.id:
                for edge in path_edges:
                    edge.passenger_flow = round(edge.passenger_flow + flow, 4)
                for mid_id in path_nodes[1:-1]:
                    mid_cell = cell_by_id[mid_id]
                    mid_cell.through_flow = round(mid_cell.through_flow + flow, 4)
            trips.append((share, norm_cost, path_edges))
        origin_trips[orig.id] = trips

    return origin_trips


def _route_freight(
    state: WorldState,
    graph: nx.Graph,
    edge_lookup: dict[tuple[str, str], Edge],
) -> set[str]:
    """Roteia cadeia produtiva (resource -> industrial -> center/subcenter/port)."""
    disconnected_nodes: set[str] = set()
    resources = sorted([c for c in state.cells if c.role == "resource"], key=lambda c: c.id)
    industrials = sorted([c for c in state.cells if c.role == "industrial"], key=lambda c: c.id)
    destinations = sorted(
        [c for c in state.cells if c.role in ("center", "subcenter", "port") and c.jobs > 0.0],
        key=lambda c: c.id,
    )

    if not industrials:
        return disconnected_nodes

    def _add_path_flow(src_id: str, dst_id: str, flow: float) -> None:
        if src_id == dst_id or flow <= 0.0:
            return
        try:
            nodes = nx.shortest_path(graph, source=src_id, target=dst_id, weight="freight_weight")
        except nx.NetworkXNoPath:
            disconnected_nodes.add(src_id)
            disconnected_nodes.add(dst_id)
            return
        for i in range(len(nodes) - 1):
            edge = edge_lookup[(nodes[i], nodes[i + 1])]
            edge.freight_flow = round(edge.freight_flow + flow, 4)

    for ind in industrials:
        raw_flow = max(10.0, 0.8 * ind.jobs)
        if resources:
            per_res = raw_flow / len(resources)
            for res in resources:
                _add_path_flow(res.id, ind.id, per_res)

        if destinations:
            total_out = max(12.0, 1.0 * ind.jobs)
            total_dest_jobs = sum(d.jobs for d in destinations)
            for dest in destinations:
                weight = dest.jobs / total_dest_jobs if total_dest_jobs > 0.0 else 1.0 / len(destinations)
                _add_path_flow(ind.id, dest.id, total_out * weight)

    return disconnected_nodes


def _update_saturations(state: WorldState, config: SimConfig) -> None:
    cell_by_id = {c.id: c for c in state.cells}
    for edge in state.edges:
        if not edge.active:
            continue
        passenger_flow = edge.passenger_flow
        if edge.passenger_modal == "local":
            src_cell = cell_by_id[edge.source]
            tgt_cell = cell_by_id[edge.target]
            if src_cell.subcenter_kind == "k4" or tgt_cell.subcenter_kind == "k4":
                passenger_flow *= config.k4_local_friction_factor

        if edge.freight_modal == "road":
            passenger_sat = (
                passenger_flow + edge.freight_flow * config.freight_road_weight
            ) / edge.passenger_capacity
        else:
            passenger_sat = passenger_flow / edge.passenger_capacity

        freight_sat = edge.freight_flow / edge.freight_capacity
        edge.saturation = round(max(passenger_sat, freight_sat), 4)

        if edge.saturation >= config.saturation_upgrade_threshold:
            edge.saturated_streak += 1
        else:
            edge.saturated_streak = 0


def _update_cell_impedances(
    state: WorldState,
    origin_trips: dict[str, list[tuple[float, float, list[Edge]]]],
    disconnected_freight_nodes: set[str],
    graph: nx.Graph,
) -> None:
    incident_edges: dict[str, list[Edge]] = {cell.id: [] for cell in state.cells}
    for edge in state.edges:
        if edge.active:
            incident_edges[edge.source].append(edge)
            incident_edges[edge.target].append(edge)

    for cell in state.cells:
        active_inc = incident_edges[cell.id]
        if not active_inc:
            cell.impedance = DISCONNECTION_IMPEDANCE_PENALTY
            continue

        if cell.id in origin_trips:
            trips = origin_trips[cell.id]
            if not trips:
                cell.impedance = DISCONNECTION_IMPEDANCE_PENALTY
                continue
            weighted_imp = 0.0
            for share, norm_cost, path_edges in trips:
                if path_edges:
                    mean_sat_sq = sum(e.saturation ** 2 for e in path_edges) / len(path_edges)
                else:
                    mean_sat_sq = 0.0
                trip_imp = 0.25 * norm_cost + 0.75 * mean_sat_sq
                weighted_imp += share * trip_imp
            if cell.id in disconnected_freight_nodes:
                weighted_imp = max(weighted_imp, DISCONNECTION_IMPEDANCE_PENALTY)
            cell.impedance = round(weighted_imp, 4)
        else:
            if cell.id in disconnected_freight_nodes and graph.degree(cell.id) == 0:
                cell.impedance = DISCONNECTION_IMPEDANCE_PENALTY
                continue
            avg_sat_sq = sum(e.saturation ** 2 for e in active_inc) / len(active_inc)
            avg_mult = sum(e.cost_multiplier for e in active_inc) / len(active_inc)
            base_imp = 0.25 * avg_mult + 0.75 * avg_sat_sq
            if cell.id in disconnected_freight_nodes:
                base_imp = max(base_imp, DISCONNECTION_IMPEDANCE_PENALTY * 0.8)
            cell.impedance = round(base_imp, 4)


def route_flows(state: WorldState, config: SimConfig) -> WorldState:
    """Executa roteamento de passageiros e carga, calcula saturacao e impedancia."""
    for cell in state.cells:
        cell.through_flow = 0.0

    graph, edge_lookup = _build_active_graph(state)
    ref_len = _reference_edge_length(state)

    origin_trips = _route_passengers(state, graph, edge_lookup, ref_len)
    disconnected_freight_nodes = _route_freight(state, graph, edge_lookup)
    _update_saturations(state, config)
    _update_cell_impedances(state, origin_trips, disconnected_freight_nodes, graph)

    return state
