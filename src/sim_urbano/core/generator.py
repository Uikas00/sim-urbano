"""Gerador espacial deterministico de malhas urbanas (6.6.6 e 4.8.8)."""

from __future__ import annotations

import math

import networkx as nx
import numpy as np

from sim_urbano.core.config import SimConfig
from sim_urbano.core.models import Cell, Edge, Point2D, WorldState


def _round_point(x: float, y: float, ndigits: int = 4) -> Point2D:
    return (round(float(x), ndigits), round(float(y), ndigits))


def _segments_intersect(a: Point2D, b: Point2D, c: Point2D, d: Point2D) -> bool:
    """Retorna True se o segmento AB intersecta o segmento CD."""

    def orient(p: Point2D, q: Point2D, r: Point2D) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    def on_segment(p: Point2D, q: Point2D, r: Point2D) -> bool:
        return (
            min(p[0], r[0]) - 1e-9 <= q[0] <= max(p[0], r[0]) + 1e-9
            and min(p[1], r[1]) - 1e-9 <= q[1] <= max(p[1], r[1]) + 1e-9
        )

    o1 = orient(a, b, c)
    o2 = orient(a, b, d)
    o3 = orient(c, d, a)
    o4 = orient(c, d, b)

    if (o1 > 1e-9 and o2 < -1e-9 or o1 < -1e-9 and o2 > 1e-9) and (
        o3 > 1e-9 and o4 < -1e-9 or o3 < -1e-9 and o4 > 1e-9
    ):
        return True

    if abs(o1) <= 1e-9 and on_segment(a, c, b):
        return True
    if abs(o2) <= 1e-9 and on_segment(a, d, b):
        return True
    if abs(o3) <= 1e-9 and on_segment(c, a, d):
        return True
    if abs(o4) <= 1e-9 and on_segment(c, b, d):
        return True
    return False


def _polyline_intersects_segment(
    polyline: list[Point2D],
    p1: Point2D,
    p2: Point2D,
) -> bool:
    for idx in range(len(polyline) - 1):
        if _segments_intersect(p1, p2, polyline[idx], polyline[idx + 1]):
            return True
    return False


def _choose_grid_shape(target_cells: int) -> tuple[int, int]:
    """Escolhe (rows, cols) equilibrado para comportar target_cells macro-celulas."""
    best_rows = max(4, round(math.sqrt(target_cells)))
    best_cols = max(4, math.ceil(target_cells / best_rows))
    if best_rows * best_cols < target_cells:
        best_cols += 1
    return best_rows, best_cols


def _select_grid_positions(rows: int, cols: int, target_cells: int) -> list[tuple[int, int]]:
    """Seleciona exatamente target_cells posicoes mantendo linhas inteiras no topo e fundo."""
    all_positions = [(r, c) for r in range(rows) for c in range(cols)]
    excess = len(all_positions) - target_cells
    if excess <= 0:
        return all_positions

    # Remove excesso da penultima linha ou extremidades das linhas do meio para preservar bordas norte/sul
    removable: list[tuple[int, int]] = []
    mid_rows = list(range(1, rows - 1))
    for r in reversed(mid_rows):
        for c in reversed(range(cols)):
            removable.append((r, c))

    to_remove = set(removable[:excess])
    return [pos for pos in all_positions if pos not in to_remove]


def _build_hex_666(
    config: SimConfig,
) -> tuple[list[Cell], list[tuple[str, str]]]:
    """Gera grade hexagonal regular (tesselacao 6.6.6) e pares de vizinhanca."""
    rows, cols = _choose_grid_shape(config.target_cells)
    positions = set(_select_grid_positions(rows, cols, config.target_cells))

    radius = 8.0
    dx = math.sqrt(3.0) * radius
    dy = 1.5 * radius

    cells: list[Cell] = []
    pos_to_id: dict[tuple[int, int], str] = {}

    ordered_positions = sorted(positions)
    for idx, (r, c) in enumerate(ordered_positions):
        cx = (c + (0.5 if r % 2 == 1 else 0.0)) * dx + radius
        cy = r * dy + radius
        polygon = [
            _round_point(
                cx + radius * math.cos(math.radians(60 * k - 30)),
                cy + radius * math.sin(math.radians(60 * k - 30)),
            )
            for k in range(6)
        ]
        cell_id = f"cell_{idx:03d}"
        pos_to_id[(r, c)] = cell_id
        cells.append(
            Cell(
                id=cell_id,
                polygon=polygon,
                centroid=_round_point(cx, cy),
                cell_kind="macro",
                role="rural",
                far_max=config.default_far_max,
            )
        )

    edge_pairs: set[tuple[str, str]] = set()
    for r, c in ordered_positions:
        u = pos_to_id[(r, c)]
        if r % 2 == 0:
            neighbor_offsets = [
                (0, 1),
                (0, -1),
                (-1, 0),
                (-1, -1),
                (1, 0),
                (1, -1),
            ]
        else:
            neighbor_offsets = [
                (0, 1),
                (0, -1),
                (-1, 1),
                (-1, 0),
                (1, 1),
                (1, 0),
            ]
        for dr, dc in neighbor_offsets:
            nb = (r + dr, c + dc)
            if nb in pos_to_id:
                v = pos_to_id[nb]
                pair = (u, v) if u < v else (v, u)
                edge_pairs.add(pair)

    return cells, sorted(edge_pairs)


def _build_oct_488(
    config: SimConfig,
) -> tuple[list[Cell], list[tuple[str, str]]]:
    """Gera tesselacao quadrada truncada 4.8.8 (octogonos macro + pracas intermediarias)."""
    rows, cols = _choose_grid_shape(config.target_cells)
    positions = set(_select_grid_positions(rows, cols, config.target_cells))

    side = 6.0
    step = side * (1.0 + math.sqrt(2.0))
    half = step / 2.0
    chamfer = side / 2.0
    plaza_radius = side * math.sqrt(2.0) / 2.0

    cells: list[Cell] = []
    pos_to_id: dict[tuple[int, int], str] = {}

    ordered_positions = sorted(positions)
    for idx, (r, c) in enumerate(ordered_positions):
        cx = c * step + half
        cy = r * step + half
        polygon = [
            _round_point(cx + half, cy - chamfer),
            _round_point(cx + half, cy + chamfer),
            _round_point(cx + chamfer, cy + half),
            _round_point(cx - chamfer, cy + half),
            _round_point(cx - half, cy + chamfer),
            _round_point(cx - half, cy - chamfer),
            _round_point(cx - chamfer, cy - half),
            _round_point(cx + chamfer, cy - half),
        ]
        cell_id = f"cell_{idx:03d}"
        pos_to_id[(r, c)] = cell_id
        cells.append(
            Cell(
                id=cell_id,
                polygon=polygon,
                centroid=_round_point(cx, cy),
                cell_kind="macro",
                role="rural",
                far_max=config.default_far_max,
            )
        )

    edge_pairs: set[tuple[str, str]] = set()
    # Arestas diretas entre octogonos adjacentes ortogonalmente
    for r, c in ordered_positions:
        u = pos_to_id[(r, c)]
        for dr, dc in ((0, 1), (1, 0)):
            nb = (r + dr, c + dc)
            if nb in pos_to_id:
                v = pos_to_id[nb]
                pair = (u, v) if u < v else (v, u)
                edge_pairs.add(pair)

    # Pracas intermediarias conectadas aos 4 octogonos adjacentes
    plaza_idx = 0
    for r in range(rows - 1):
        for c in range(cols - 1):
            quad = [(r, c), (r, c + 1), (r + 1, c + 1), (r + 1, c)]
            if all(q in pos_to_id for q in quad):
                px = c * step + step
                py = r * step + step
                plaza_poly = [
                    _round_point(px + plaza_radius, py),
                    _round_point(px, py + plaza_radius),
                    _round_point(px - plaza_radius, py),
                    _round_point(px, py - plaza_radius),
                ]
                plaza_id = f"plaza_{plaza_idx:03d}"
                plaza_idx += 1
                cells.append(
                    Cell(
                        id=plaza_id,
                        polygon=plaza_poly,
                        centroid=_round_point(px, py),
                        cell_kind="plaza",
                        role="plaza_service",
                        far_max=config.default_far_max,
                    )
                )
                for q in quad:
                    oct_id = pos_to_id[q]
                    pair = (plaza_id, oct_id) if plaza_id < oct_id else (oct_id, plaza_id)
                    edge_pairs.add(pair)

    return cells, sorted(edge_pairs)


def _compute_bounds(cells: list[Cell]) -> tuple[float, float, float, float]:
    xs = [pt[0] for cell in cells for pt in cell.polygon]
    ys = [pt[1] for cell in cells for pt in cell.polygon]
    return (
        round(min(xs), 4),
        round(min(ys), 4),
        round(max(xs), 4),
        round(max(ys), 4),
    )


def _build_river_line(
    bounds: tuple[float, float, float, float],
    cells: list[Cell],
    rng: np.random.Generator,
) -> list[Point2D]:
    """Cria polilinha de rio leste-oeste separando faixa norte e faixa sul."""
    min_x, min_y, max_x, max_y = bounds
    height = max_y - min_y
    width = max_x - min_x

    # Posiciona o rio entre ~52% e ~64% da altura para garantir margens claras norte/sul
    base_y = min_y + height * float(rng.uniform(0.52, 0.64))

    # Evita coincidir exatamente com centroides existentes
    macro_ys = sorted({cell.centroid[1] for cell in cells if cell.cell_kind == "macro"})
    for cy in macro_ys:
        if abs(base_y - cy) < 0.8:
            base_y += 1.3

    num_segments = 5
    river_points: list[Point2D] = []
    for i in range(num_segments + 1):
        t = i / num_segments
        x = (min_x - 0.02 * width) + t * (1.04 * width)
        jitter = float(rng.uniform(-0.045, 0.045)) * height if 0 < i < num_segments else 0.0
        river_points.append(_round_point(x, base_y + jitter))
    return river_points


def _river_y_at_x(river_line: list[Point2D], x: float) -> float:
    for idx in range(len(river_line) - 1):
        x0, y0 = river_line[idx]
        x1, y1 = river_line[idx + 1]
        if x0 <= x <= x1 or idx == len(river_line) - 2:
            span = x1 - x0
            t = 0.0 if abs(span) < 1e-9 else (x - x0) / span
            return y0 + t * (y1 - y0)
    return river_line[0][1]


def _assign_anchors_and_roles(
    cells: list[Cell],
    edges: list[Edge],
    river_line: list[Point2D],
    rng: np.random.Generator,
) -> None:
    """Posiciona deterministicamente centro urbano, resource, industrial e port."""
    cell_by_id = {cell.id: cell for cell in cells}
    macro_cells = [cell for cell in cells if cell.cell_kind == "macro"]

    adjacency: dict[str, list[str]] = {cell.id: [] for cell in cells}
    for edge in edges:
        adjacency[edge.source].append(edge.target)
        adjacency[edge.target].append(edge.source)

    min_x = min(c.centroid[0] for c in macro_cells)
    max_x = max(c.centroid[0] for c in macro_cells)
    min_y = min(c.centroid[1] for c in macro_cells)
    max_y = max(c.centroid[1] for c in macro_cells)
    mid_x = 0.5 * (min_x + max_x)
    mid_y = 0.5 * (min_y + max_y)

    # 1. Resource na borda norte (menor y, estritamente ao norte do rio)
    north_border = [
        c
        for c in macro_cells
        if abs(c.centroid[1] - min_y) <= 1.0 and c.centroid[1] < _river_y_at_x(river_line, c.centroid[0])
    ]
    if not north_border:
        north_border = sorted(macro_cells, key=lambda c: c.centroid[1])[:3]

    north_sorted = sorted(north_border, key=lambda c: (c.centroid[1], c.centroid[0]))
    res_idx = int(rng.integers(0, len(north_sorted)))
    resource_cell = north_sorted[res_idx]
    resource_cell.role = "resource"
    resource_cell.is_anchor = True
    resource_cell.jobs = 20.0

    # 2. Industrial adjacente ao resource (preferencialmente celula macro ao norte do rio)
    macro_neighbors = [
        cell_by_id[nb_id]
        for nb_id in adjacency[resource_cell.id]
        if cell_by_id[nb_id].cell_kind == "macro" and nb_id != resource_cell.id
    ]
    north_neighbors = [
        c for c in macro_neighbors if c.centroid[1] < _river_y_at_x(river_line, c.centroid[0])
    ]
    industrial_pool = north_neighbors if north_neighbors else macro_neighbors
    industrial_pool = sorted(industrial_pool, key=lambda c: (c.centroid[1], abs(c.centroid[0] - mid_x), c.id))
    industrial_cell = industrial_pool[0]
    industrial_cell.role = "industrial"
    industrial_cell.jobs = 35.0
    industrial_cell.pollution = 0.4

    # 3. Port na borda sul / margem sul do rio
    occupied = {resource_cell.id, industrial_cell.id}
    south_candidates = [
        c
        for c in macro_cells
        if c.id not in occupied
        and c.centroid[1] > _river_y_at_x(river_line, c.centroid[0])
        and abs(c.centroid[1] - max_y) <= 1.0
    ]
    if not south_candidates:
        south_candidates = sorted(
            [c for c in macro_cells if c.id not in occupied],
            key=lambda c: -c.centroid[1],
        )[:3]
    south_sorted = sorted(south_candidates, key=lambda c: (-c.centroid[1], c.centroid[0]))
    port_idx = int(rng.integers(0, len(south_sorted)))
    port_cell = south_sorted[port_idx]
    port_cell.role = "port"
    port_cell.is_anchor = True
    port_cell.jobs = 25.0

    # 4. Centro urbano inicial proximo ao centro geometrico do territorio
    occupied.add(port_cell.id)
    center_candidates = [c for c in macro_cells if c.id not in occupied]
    center_candidates.sort(
        key=lambda c: (
            math.hypot(c.centroid[0] - mid_x, c.centroid[1] - mid_y),
            c.id,
        )
    )
    center_cell = center_candidates[0]
    center_cell.role = "center"
    center_cell.population = 100.0
    center_cell.jobs = 60.0


def generate_world(config: SimConfig) -> WorldState:
    """Gera um WorldState inicial deterministico conforme SimConfig."""
    rng = np.random.default_rng(config.seed)

    if config.geometry_mode == "hex_666":
        cells, edge_pairs = _build_hex_666(config)
    elif config.geometry_mode == "oct_488":
        cells, edge_pairs = _build_oct_488(config)
    else:
        raise ValueError(f"Modo geometrico desconhecido: {config.geometry_mode}")

    bounds = _compute_bounds(cells)
    river_line = _build_river_line(bounds, cells, rng)

    cell_by_id = {cell.id: cell for cell in cells}
    edges: list[Edge] = []
    for idx, (u, v) in enumerate(edge_pairs):
        cu = cell_by_id[u]
        cv = cell_by_id[v]
        length = math.hypot(cv.centroid[0] - cu.centroid[0], cv.centroid[1] - cu.centroid[1])
        crosses_river = _polyline_intersects_segment(river_line, cu.centroid, cv.centroid)
        edges.append(
            Edge(
                id=f"edge_{idx:03d}",
                source=u,
                target=v,
                length=round(length, 4),
                crosses_river=crosses_river,
                cost_multiplier=config.river_cost_multiplier if crosses_river else 1.0,
                passenger_capacity=config.base_passenger_capacity,
                freight_capacity=config.base_freight_capacity,
            )
        )

    # Verifica conectividade plena do grafo inicial
    graph = nx.Graph()
    for cell in cells:
        graph.add_node(cell.id)
    for edge in edges:
        graph.add_edge(edge.source, edge.target)
    if not nx.is_connected(graph):
        raise RuntimeError("Grafo gerado nao e conexo.")

    _assign_anchors_and_roles(cells, edges, river_line, rng)

    return WorldState(
        epoch=0,
        config=config,
        cells=cells,
        edges=edges,
        river_line=river_line,
        bounds=bounds,
    )
