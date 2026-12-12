// Cliente HTTP + Renderizador Canvas 2D (Frontend estritamente "burro")

const ROLE_COLORS = {
  center: "#f59e0b",
  subcenter: "#fb7185",
  residential: "#3b82f6",
  rural: "#1e293b",
  industrial: "#a855f7",
  resource: "#84cc16",
  port: "#06b6d4",
  buffer: "#10b981",
  plaza_service: "#475569",
};

const ROLE_LABELS = {
  center: "Centro",
  subcenter: "Subcentro",
  residential: "Residencial",
  rural: "Rural",
  industrial: "Industrial",
  resource: "Recurso",
  port: "Porto",
  buffer: "Buffer",
  plaza_service: "Praça",
};

const state = {
  world: null,
  lens: "landuse",
  hoveredCellId: null,
  hoveredEdgeId: null,
  isBusy: false,
  playTimer: null,
};

const canvas = document.getElementById("world-canvas");
const ctx = canvas.getContext("2d");
const chartCanvas = document.getElementById("history-chart");
const chartCtx = chartCanvas.getContext("2d");

const statusPill = document.getElementById("status-pill");
const legendBar = document.getElementById("legend-bar");
const inspectorEl = document.getElementById("inspector-content");

const btnStep1 = document.getElementById("btn-step-1");
const btnStep5 = document.getElementById("btn-step-5");
const btnPlay = document.getElementById("btn-play");
const btnReset = document.getElementById("btn-reset");
const selectPreset = document.getElementById("select-preset");
const selectGeometry = document.getElementById("select-geometry");
const inputSeed = document.getElementById("input-seed");

const flagInputs = {
  enable_far_brake: document.getElementById("flag-far-brake"),
  enable_modal_upgrade: document.getElementById("flag-modal-upgrade"),
  enable_subcenter_nucleation: document.getElementById("flag-subcenter"),
  enable_freight_separation: document.getElementById("flag-freight-sep"),
  enable_pollution_buffer: document.getElementById("flag-pollution-buffer"),
};

function setBusy(busy, label = "Pronto") {
  state.isBusy = busy;
  statusPill.textContent = busy ? label : "Pronto";
  statusPill.classList.toggle("busy", busy);
  [btnStep1, btnStep5, btnReset, selectPreset, selectGeometry].forEach((el) => {
    el.disabled = busy;
  });
}

async function apiRequest(path, method = "GET", body = null) {
  if (state.isBusy) return null;
  setBusy(true, "Processando...");
  try {
    const opts = { method, headers: {} };
    if (body !== null) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const resp = await fetch(path, opts);
    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status}`);
    }
    const snapshot = await resp.json();
    applySnapshot(snapshot);
    return snapshot;
  } catch (err) {
    statusPill.textContent = `Erro: ${err.message}`;
    stopPlay();
    return null;
  } finally {
    setBusy(false);
  }
}

function applySnapshot(snapshot) {
  state.world = snapshot;
  syncControlsFromConfig(snapshot.config);
  updateKpis(snapshot);
  renderLegend();
  renderWorld();
  renderHistoryChart(snapshot.history || []);
  refreshInspector();
}

function syncControlsFromConfig(cfg) {
  if (!cfg) return;
  selectPreset.value = cfg.preset;
  selectGeometry.value = cfg.geometry_mode;
  inputSeed.value = cfg.seed;
  Object.entries(flagInputs).forEach(([key, input]) => {
    if (typeof cfg[key] === "boolean") {
      input.checked = cfg[key];
    }
  });
}

function updateKpis(world) {
  const latest =
    world.history && world.history.length > 0
      ? world.history[world.history.length - 1]
      : null;

  const totalPop = latest
    ? latest.total_population
    : world.cells.reduce((acc, c) => acc + c.population, 0);
  const macroCells = world.cells.filter((c) => c.cell_kind === "macro");
  const meanImp = latest
    ? latest.mean_impedance
    : macroCells.reduce((acc, c) => acc + c.impedance, 0) / Math.max(1, macroCells.length);
  const meanSvc = latest
    ? latest.mean_service_quality
    : macroCells.reduce((acc, c) => acc + c.service_quality, 0) / Math.max(1, macroCells.length);
  const maxSat = latest
    ? latest.max_saturation
    : Math.max(0, ...world.edges.filter((e) => e.active).map((e) => e.saturation));
  const subcenters = latest
    ? latest.subcenter_count
    : world.cells.filter((c) => c.role === "subcenter").length;
  const orders = latest ? latest.active_construction_orders : world.construction_queue.length;
  const brakes = latest
    ? latest.brake_active_cells
    : world.cells.filter((c) => c.brake_active).length;

  document.getElementById("kpi-epoch").textContent = String(world.epoch);
  document.getElementById("kpi-pop").textContent = totalPop.toFixed(0);
  document.getElementById("kpi-impedance").textContent = meanImp.toFixed(2);
  document.getElementById("kpi-service").textContent = meanSvc.toFixed(2);
  document.getElementById("kpi-sat").textContent = maxSat.toFixed(2);
  document.getElementById("kpi-subcenters").textContent = String(subcenters);
  document.getElementById("kpi-orders").textContent = String(orders);
  document.getElementById("kpi-brakes").textContent = String(brakes);
}

function getTransform() {
  const world = state.world;
  const rect = canvas.getBoundingClientRect();
  const width = Math.max(300, rect.width);
  const height = Math.max(300, rect.height);
  const [minX, minY, maxX, maxY] = world ? world.bounds : [0, 0, 100, 100];
  const spanX = Math.max(1, maxX - minX);
  const spanY = Math.max(1, maxY - minY);
  const pad = 28;
  const scale = Math.min((width - 2 * pad) / spanX, (height - 2 * pad) / spanY);
  const offsetX = (width - spanX * scale) * 0.5 - minX * scale;
  const offsetY = (height - spanY * scale) * 0.5 - minY * scale;

  return {
    width,
    height,
    scale,
    toScreen: ([x, y]) => [x * scale + offsetX, y * scale + offsetY],
    toWorld: (sx, sy) => [(sx - offsetX) / scale, (sy - offsetY) / scale],
  };
}

function saturationColor(sat) {
  if (sat < 0.5) return "#22c55e";
  if (sat < 0.85) return "#eab308";
  if (sat < 1.25) return "#f97316";
  return "#ef4444";
}

function impedanceColor(imp) {
  const t = Math.min(1, Math.max(0, imp / 4.0));
  const r = Math.round(30 + 215 * t);
  const g = Math.round(145 - 100 * Math.max(0, t - 0.35));
  const b = Math.round(170 * (1 - t));
  return `rgb(${r}, ${g}, ${b})`;
}

function cellFill(cell) {
  if (state.lens === "landuse") {
    return ROLE_COLORS[cell.role] || "#334155";
  }
  if (state.lens === "impedance") {
    return cell.cell_kind === "plaza" ? "#334155" : impedanceColor(cell.impedance);
  }
  // Lente de fluxos: fundo discreto para destacar arestas
  return cell.cell_kind === "plaza" ? "#1e293b" : "#111827";
}

function renderWorld() {
  const world = state.world;
  if (!world) return;

  const dpr = window.devicePixelRatio || 1;
  const tf = getTransform();
  canvas.width = Math.round(tf.width * dpr);
  canvas.height = Math.round(tf.height * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, tf.width, tf.height);

  const cellById = new Map(world.cells.map((c) => [c.id, c]));
  const ordersByEdge = new Map();
  world.construction_queue.forEach((order) => {
    if (!ordersByEdge.has(order.edge_id)) ordersByEdge.set(order.edge_id, []);
    ordersByEdge.get(order.edge_id).push(order);
  });

  // 1. Celulas
  world.cells.forEach((cell) => {
    if (!cell.polygon || cell.polygon.length < 3) return;
    ctx.beginPath();
    cell.polygon.forEach((pt, idx) => {
      const [sx, sy] = tf.toScreen(pt);
      if (idx === 0) ctx.moveTo(sx, sy);
      else ctx.lineTo(sx, sy);
    });
    ctx.closePath();

    ctx.fillStyle = cellFill(cell);
    ctx.globalAlpha = state.lens === "flows" ? 0.85 : 0.9;
    ctx.fill();
    ctx.globalAlpha = 1.0;

    const isHover = cell.id === state.hoveredCellId;
    ctx.lineWidth = isHover ? 2.4 : cell.is_anchor || cell.role === "subcenter" ? 1.8 : 0.9;
    ctx.strokeStyle = isHover
      ? "#ffffff"
      : cell.is_anchor
      ? "#f8fafc"
      : cell.role === "subcenter"
      ? "#fda4af"
      : "#273449";
    ctx.stroke();

    // Marcadores de freio FAR e ancoras
    const [cx, cy] = tf.toScreen(cell.centroid);
    if (cell.brake_active && state.lens !== "flows") {
      ctx.beginPath();
      ctx.arc(cx, cy, 7, 0, Math.PI * 2);
      ctx.strokeStyle = "#facc15";
      ctx.lineWidth = 2;
      ctx.stroke();
    }
    if (cell.is_anchor || cell.role === "center" || cell.role === "subcenter") {
      ctx.fillStyle = "#0b1120";
      ctx.beginPath();
      ctx.arc(cx, cy, 4.2, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#f8fafc";
      ctx.font = "bold 9px sans-serif";
      ctx.textAlign = "center";
      const tag =
        cell.role === "center"
          ? "C"
          : cell.role === "subcenter"
          ? "S"
          : cell.role === "resource"
          ? "R"
          : "P";
      ctx.fillText(tag, cx, cy - 8);
    }
  });

  // 2. Rio
  if (world.river_line && world.river_line.length >= 2) {
    ctx.save();
    ctx.beginPath();
    world.river_line.forEach((pt, idx) => {
      const [sx, sy] = tf.toScreen(pt);
      if (idx === 0) ctx.moveTo(sx, sy);
      else ctx.lineTo(sx, sy);
    });
    ctx.strokeStyle = "rgba(14, 165, 233, 0.35)";
    ctx.lineWidth = 10;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.stroke();

    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 3;
    ctx.stroke();
    ctx.restore();
  }

  // 3. Arestas do grafo dual
  world.edges.forEach((edge) => {
    const src = cellById.get(edge.source);
    const dst = cellById.get(edge.target);
    if (!src || !dst) return;
    const [x1, y1] = tf.toScreen(src.centroid);
    const [x2, y2] = tf.toScreen(dst.centroid);
    const isHover = edge.id === state.hoveredEdgeId;
    const edgeOrders = ordersByEdge.get(edge.id) || [];

    ctx.save();
    if (!edge.active) {
      ctx.setLineDash([5, 5]);
      ctx.strokeStyle = "#ef4444";
      ctx.lineWidth = isHover ? 3.5 : 2.2;
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.stroke();
      ctx.restore();
      return;
    }

    // Linha principal (modal de passageiros / saturacao)
    let strokeColor = "rgba(148, 163, 184, 0.45)";
    let lineWidth = 1.3;

    if (state.lens === "flows") {
      strokeColor = saturationColor(edge.saturation);
      lineWidth = Math.min(8, 1.4 + edge.saturation * 2.8);
    } else if (edge.passenger_modal === "metro") {
      strokeColor = "#38bdf8";
      lineWidth = 3.8;
    } else if (edge.passenger_modal === "brt") {
      strokeColor = "#facc15";
      lineWidth = 2.6;
    }

    if (edge.crosses_river) {
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.strokeStyle = "rgba(255, 255, 255, 0.35)";
      ctx.lineWidth = lineWidth + 3;
      ctx.stroke();
    }

    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.strokeStyle = isHover ? "#ffffff" : strokeColor;
    ctx.lineWidth = isHover ? lineWidth + 1.8 : lineWidth;
    ctx.stroke();

    // Ferrovia isolada paralela para carga
    if (edge.freight_modal === "rail") {
      const dx = x2 - x1;
      const dy = y2 - y1;
      const len = Math.max(1, Math.hypot(dx, dy));
      const nx = (-dy / len) * 3.5;
      const ny = (dx / len) * 3.5;
      ctx.beginPath();
      ctx.setLineDash([4, 3]);
      ctx.moveTo(x1 + nx, y1 + ny);
      ctx.lineTo(x2 + nx, y2 + ny);
      ctx.strokeStyle = "#c084fc";
      ctx.lineWidth = 2.2;
      ctx.stroke();
      ctx.setLineDash([]);
    }

    // Obra em andamento
    if (edgeOrders.length > 0) {
      const mx = (x1 + x2) * 0.5;
      const my = (y1 + y2) * 0.5;
      ctx.beginPath();
      ctx.arc(mx, my, 7, 0, Math.PI * 2);
      ctx.fillStyle = "#f59e0b";
      ctx.fill();
      ctx.fillStyle = "#0b1120";
      ctx.font = "bold 9px sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(String(edgeOrders[0].remaining_epochs), mx, my);
    }

    ctx.restore();
  });
}

function renderLegend() {
  let items = [];
  if (state.lens === "landuse") {
    items = Object.entries(ROLE_LABELS).map(
      ([role, label]) =>
        `<span class="legend-item"><i class="swatch" style="background:${ROLE_COLORS[role]}"></i>${label}</span>`
    );
    items.push(`<span class="legend-item"><i class="swatch" style="background:#facc15"></i>Freio FAR / BRT</span>`);
    items.push(`<span class="legend-item"><i class="swatch" style="background:#38bdf8"></i>Rio / Metrô</span>`);
    items.push(`<span class="legend-item"><i class="swatch" style="background:#c084fc"></i>Ferrovia Carga</span>`);
  } else if (state.lens === "flows") {
    items = [
      `<span class="legend-item"><i class="swatch" style="background:#22c55e"></i>Sat &lt; 0.5</span>`,
      `<span class="legend-item"><i class="swatch" style="background:#eab308"></i>0.5–0.85</span>`,
      `<span class="legend-item"><i class="swatch" style="background:#f97316"></i>0.85–1.25</span>`,
      `<span class="legend-item"><i class="swatch" style="background:#ef4444"></i>&gt; 1.25 / Corte</span>`,
      `<span class="legend-item"><i class="swatch" style="background:#c084fc"></i>Ferrovia Isolada</span>`,
      `<span class="legend-item"><i class="swatch" style="background:#f59e0b"></i>Obra em Fila</span>`,
    ];
  } else {
    items = [
      `<span class="legend-item"><i class="swatch" style="background:${impedanceColor(0.3)}"></i>Baixa Impedância</span>`,
      `<span class="legend-item"><i class="swatch" style="background:${impedanceColor(1.6)}"></i>Limiar Freio (1.5+)</span>`,
      `<span class="legend-item"><i class="swatch" style="background:${impedanceColor(3.8)}"></i>Congestionamento Severo</span>`,
    ];
  }
  legendBar.innerHTML = items.join("");
}

function renderHistoryChart(history) {
  const w = chartCanvas.width;
  const h = chartCanvas.height;
  chartCtx.clearRect(0, 0, w, h);

  chartCtx.strokeStyle = "#1f2937";
  chartCtx.lineWidth = 1;
  [0.25, 0.5, 0.75].forEach((f) => {
    const y = Math.round(h * f);
    chartCtx.beginPath();
    chartCtx.moveTo(0, y);
    chartCtx.lineTo(w, y);
    chartCtx.stroke();
  });

  if (!history || history.length === 0) {
    chartCtx.fillStyle = "#64748b";
    chartCtx.font = "11px sans-serif";
    chartCtx.fillText("Avance 1+ épocas para plotar histórico", 12, h / 2);
    return;
  }

  const padX = 14;
  const padY = 14;
  const plotW = w - padX * 2;
  const plotH = h - padY * 2;
  const maxImp = Math.max(2.0, ...history.map((m) => m.mean_impedance));

  const xAt = (idx) =>
    history.length === 1 ? padX + plotW * 0.5 : padX + (idx / (history.length - 1)) * plotW;

  // Serie 1: mean_impedance
  chartCtx.beginPath();
  history.forEach((m, idx) => {
    const x = xAt(idx);
    const y = padY + plotH * (1 - m.mean_impedance / maxImp);
    if (idx === 0) chartCtx.moveTo(x, y);
    else chartCtx.lineTo(x, y);
  });
  chartCtx.strokeStyle = "#f97316";
  chartCtx.lineWidth = 2;
  chartCtx.stroke();

  // Serie 2: mean_service_quality (0..1)
  chartCtx.beginPath();
  history.forEach((m, idx) => {
    const x = xAt(idx);
    const y = padY + plotH * (1 - m.mean_service_quality);
    if (idx === 0) chartCtx.moveTo(x, y);
    else chartCtx.lineTo(x, y);
  });
  chartCtx.strokeStyle = "#38bdf8";
  chartCtx.lineWidth = 2;
  chartCtx.stroke();

  chartCtx.fillStyle = "#94a3b8";
  chartCtx.font = "10px sans-serif";
  chartCtx.fillText(`Imp máx: ${maxImp.toFixed(1)}`, 6, 11);
}

function pointInPolygon(pt, polygon) {
  let inside = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const [xi, yi] = polygon[i];
    const [xj, yj] = polygon[j];
    const intersect =
      yi > pt[1] !== yj > pt[1] &&
      pt[0] < ((xj - xi) * (pt[1] - yi)) / (yj - yi + 1e-12) + xi;
    if (intersect) inside = !inside;
  }
  return inside;
}

function pointToSegmentDist(px, py, x1, y1, x2, y2) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const lenSq = dx * dx + dy * dy;
  if (lenSq <= 1e-9) return Math.hypot(px - x1, py - y1);
  const t = Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / lenSq));
  return Math.hypot(px - (x1 + t * dx), py - (y1 + t * dy));
}

function hitTest(clientX, clientY) {
  if (!state.world) return { cell: null, edge: null };
  const rect = canvas.getBoundingClientRect();
  const sx = clientX - rect.left;
  const sy = clientY - rect.top;
  const tf = getTransform();
  const cellById = new Map(state.world.cells.map((c) => [c.id, c]));

  let bestEdge = null;
  let bestDist = 10;
  for (const edge of state.world.edges) {
    const src = cellById.get(edge.source);
    const dst = cellById.get(edge.target);
    if (!src || !dst) continue;
    const [x1, y1] = tf.toScreen(src.centroid);
    const [x2, y2] = tf.toScreen(dst.centroid);
    const dist = pointToSegmentDist(sx, sy, x1, y1, x2, y2);
    if (dist < bestDist) {
      bestDist = dist;
      bestEdge = edge;
    }
  }

  const worldPt = tf.toWorld(sx, sy);
  let hitCell = null;
  for (const cell of state.world.cells) {
    if (pointInPolygon(worldPt, cell.polygon)) {
      hitCell = cell;
      break;
    }
  }
  return { cell: hitCell, edge: bestEdge };
}

function refreshInspector() {
  if (!state.world) return;
  if (state.hoveredEdgeId) {
    const edge = state.world.edges.find((e) => e.id === state.hoveredEdgeId);
    if (edge) {
      inspectorEl.innerHTML = `
        <table class="inspector-table">
          <tr><td>Aresta</td><td>${edge.id} (${edge.source} ↔ ${edge.target})</td></tr>
          <tr><td>Ativa</td><td>${edge.active ? "Sim" : "Cortada"}</td></tr>
          <tr><td>Travessia Rio</td><td>${edge.crosses_river ? `Sim (${edge.cost_multiplier}x)` : "Não"}</td></tr>
          <tr><td>Modal Passag.</td><td>${edge.passenger_modal} (cap ${edge.passenger_capacity.toFixed(0)})</td></tr>
          <tr><td>Modal Carga</td><td>${edge.freight_modal} (cap ${edge.freight_capacity.toFixed(0)})</td></tr>
          <tr><td>Fluxo Passag.</td><td>${edge.passenger_flow.toFixed(1)}</td></tr>
          <tr><td>Fluxo Carga</td><td>${edge.freight_flow.toFixed(1)}</td></tr>
          <tr><td>Saturação</td><td>${edge.saturation.toFixed(2)} (streak ${edge.saturated_streak})</td></tr>
        </table>`;
      return;
    }
  }
  if (state.hoveredCellId) {
    const cell = state.world.cells.find((c) => c.id === state.hoveredCellId);
    if (cell) {
      inspectorEl.innerHTML = `
        <table class="inspector-table">
          <tr><td>Célula</td><td>${cell.id} (${cell.cell_kind})</td></tr>
          <tr><td>Uso / Role</td><td>${cell.role}${cell.is_anchor ? " [Âncora]" : ""}</td></tr>
          <tr><td>População</td><td>${cell.population.toFixed(1)}</td></tr>
          <tr><td>Empregos</td><td>${cell.jobs.toFixed(1)}</td></tr>
          <tr><td>FAR Máx.</td><td>${cell.far_max.toFixed(2)} ${cell.brake_active ? "(Freio ativo)" : ""}</td></tr>
          <tr><td>Impedância</td><td>${cell.impedance.toFixed(2)}</td></tr>
          <tr><td>Qualidade Serv.</td><td>${cell.service_quality.toFixed(2)}</td></tr>
          <tr><td>Poluição</td><td>${cell.pollution.toFixed(2)}</td></tr>
        </table>`;
      return;
    }
  }
  inspectorEl.textContent = "Passe o mouse ou clique sobre uma célula ou aresta no mapa.";
}

function stopPlay() {
  if (state.playTimer !== null) {
    clearInterval(state.playTimer);
    state.playTimer = null;
  }
  btnPlay.textContent = "Play";
  btnPlay.classList.remove("playing");
}

function togglePlay() {
  if (state.playTimer !== null) {
    stopPlay();
    return;
  }
  btnPlay.textContent = "Pause";
  btnPlay.classList.add("playing");
  state.playTimer = setInterval(() => {
    if (!state.isBusy) {
      apiRequest("/api/step", "POST", { steps: 1 });
    }
  }, 650);
}

function buildResetPayload() {
  const seedVal = Number.parseInt(inputSeed.value, 10);
  return {
    preset: selectPreset.value,
    geometry_mode: selectGeometry.value,
    seed: Number.isFinite(seedVal) ? seedVal : 42,
    enable_far_brake: flagInputs.enable_far_brake.checked,
    enable_modal_upgrade: flagInputs.enable_modal_upgrade.checked,
    enable_subcenter_nucleation: flagInputs.enable_subcenter_nucleation.checked,
    enable_freight_separation: flagInputs.enable_freight_separation.checked,
    enable_pollution_buffer: flagInputs.enable_pollution_buffer.checked,
  };
}

// Eventos
document.querySelectorAll(".lens-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".lens-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.lens = btn.dataset.lens;
    renderLegend();
    renderWorld();
  });
});

btnStep1.addEventListener("click", () => apiRequest("/api/step", "POST", { steps: 1 }));
btnStep5.addEventListener("click", () => apiRequest("/api/step", "POST", { steps: 5 }));
btnPlay.addEventListener("click", togglePlay);
btnReset.addEventListener("click", () => {
  stopPlay();
  apiRequest("/api/reset", "POST", buildResetPayload());
});

selectPreset.addEventListener("change", () => {
  stopPlay();
  const seedVal = Number.parseInt(inputSeed.value, 10);
  apiRequest("/api/preset", "POST", {
    preset: selectPreset.value,
    seed: Number.isFinite(seedVal) ? seedVal : 42,
    geometry_mode: selectGeometry.value,
  });
});

selectGeometry.addEventListener("change", () => {
  stopPlay();
  apiRequest("/api/reset", "POST", buildResetPayload());
});

canvas.addEventListener("mousemove", (evt) => {
  const { cell, edge } = hitTest(evt.clientX, evt.clientY);
  const nextEdgeId = edge ? edge.id : null;
  const nextCellId = cell ? cell.id : null;
  if (nextEdgeId !== state.hoveredEdgeId || nextCellId !== state.hoveredCellId) {
    state.hoveredEdgeId = nextEdgeId;
    state.hoveredCellId = nextCellId;
    canvas.style.cursor = edge ? "pointer" : "crosshair";
    renderWorld();
    refreshInspector();
  }
});

canvas.addEventListener("mouseleave", () => {
  state.hoveredEdgeId = null;
  state.hoveredCellId = null;
  renderWorld();
  refreshInspector();
});

canvas.addEventListener("click", (evt) => {
  const { cell, edge } = hitTest(evt.clientX, evt.clientY);
  if (edge) {
    apiRequest(`/api/edges/${encodeURIComponent(edge.id)}/toggle`, "POST");
    return;
  }
  if (cell) {
    state.hoveredCellId = cell.id;
    refreshInspector();
  }
});

window.addEventListener("resize", renderWorld);

// Inicializacao
apiRequest("/api/state", "GET");
