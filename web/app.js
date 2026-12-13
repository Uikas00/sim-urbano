// Cliente HTTP + Renderizador Canvas 2D (Frontend estritamente "burro")

const SUBCENTER_K3_COLOR = "#fb7185";
const SUBCENTER_K4_COLOR = "#14b8a6";
const CENTER_COLOR = "#f59e0b";

const ROLE_COLORS = {
  center: CENTER_COLOR,
  subcenter: SUBCENTER_K3_COLOR,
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

const PASSENGER_MODAL_LABELS = {
  local: "Local",
  brt: "BRT",
  metro: "Metrô",
};

const EVENT_BADGE_LABELS = {
  subcenter_k3: "K3",
  subcenter_k4: "K4",
  construction_started: "Obra +",
  construction_completed: "Obra ✓",
  far_brake_activated: "Freio ↑",
  far_brake_released: "Freio ↓",
  buffer_created: "Buffer",
};

const HABITABLE_ROLES = new Set(["rural", "residential", "center", "subcenter"]);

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
const eventsFeedEl = document.getElementById("events-feed");

const btnStep1 = document.getElementById("btn-step-1");
const btnStep5 = document.getElementById("btn-step-5");
const btnPlay = document.getElementById("btn-play");
const btnReset = document.getElementById("btn-reset");
const selectPreset = document.getElementById("select-preset");
const selectGeometry = document.getElementById("select-geometry");
const selectNucleationMode = document.getElementById("select-nucleation-mode");
const inputSeed = document.getElementById("input-seed");
const kpiUnmetCard = document.getElementById("kpi-unmet-card");

const flagInputs = {
  enable_far_brake: document.getElementById("flag-far-brake"),
  enable_modal_upgrade: document.getElementById("flag-modal-upgrade"),
  enable_subcenter_nucleation: document.getElementById("flag-subcenter"),
  enable_freight_separation: document.getElementById("flag-freight-sep"),
  enable_pollution_buffer: document.getElementById("flag-pollution-buffer"),
};

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function setBusy(busy, label = "Processando...") {
  state.isBusy = busy;
  statusPill.classList.toggle("busy", busy);
  if (busy) {
    statusPill.classList.remove("error");
    statusPill.textContent = label;
  }
  [btnStep1, btnStep5, btnReset, selectPreset, selectGeometry, selectNucleationMode].forEach((el) => {
    if (el) el.disabled = busy;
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
      let detail = `HTTP ${resp.status}`;
      try {
        const errBody = await resp.json();
        if (errBody && errBody.detail) {
          detail = `HTTP ${resp.status}: ${
            typeof errBody.detail === "string" ? errBody.detail : JSON.stringify(errBody.detail)
          }`;
        }
      } catch {
        // Mantem mensagem HTTP padrao quando o corpo nao e JSON
      }
      throw new Error(detail);
    }
    const snapshot = await resp.json();
    applySnapshot(snapshot);
    statusPill.classList.remove("error");
    statusPill.textContent = "Pronto";
    return snapshot;
  } catch (err) {
    statusPill.classList.remove("busy");
    statusPill.classList.add("error");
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
  renderEventsFeed(snapshot.events || []);
}

function syncControlsFromConfig(cfg) {
  if (!cfg) return;
  selectPreset.value = cfg.preset;
  selectGeometry.value = cfg.geometry_mode;
  if (cfg.nucleation_mode && selectNucleationMode) {
    selectNucleationMode.value = cfg.nucleation_mode;
  }
  inputSeed.value = cfg.seed;
  Object.entries(flagInputs).forEach(([key, input]) => {
    if (typeof cfg[key] === "boolean") {
      input.checked = cfg[key];
    }
  });
}

function computeFallbackCapacity(world) {
  return world.cells
    .filter((c) => c.cell_kind === "macro" && !c.is_anchor && HABITABLE_ROLES.has(c.role))
    .reduce((acc, c) => acc + c.far_max * 50.0, 0);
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
  const k3Count =
    latest && typeof latest.k3_subcenter_count === "number"
      ? latest.k3_subcenter_count
      : world.cells.filter((c) => c.role === "subcenter" && c.subcenter_kind === "k3").length;
  const k4Count =
    latest && typeof latest.k4_subcenter_count === "number"
      ? latest.k4_subcenter_count
      : world.cells.filter((c) => c.role === "subcenter" && c.subcenter_kind === "k4").length;
  const orders = latest ? latest.active_construction_orders : world.construction_queue.length;
  const brakes = latest
    ? latest.brake_active_cells
    : world.cells.filter((c) => c.brake_active).length;

  let mapOccupancy = 0;
  if (latest && typeof latest.map_occupancy === "number") {
    mapOccupancy = latest.map_occupancy;
  } else {
    const cap = computeFallbackCapacity(world);
    mapOccupancy = cap > 0 ? totalPop / cap : 0;
  }

  const unmetDemand =
    latest && typeof latest.unmet_demand === "number"
      ? latest.unmet_demand
      : world.last_unmet_demand ?? 0;

  document.getElementById("kpi-epoch").textContent = String(world.epoch);
  document.getElementById("kpi-pop").textContent = totalPop.toFixed(0);
  document.getElementById("kpi-occupancy").textContent = `${(mapOccupancy * 100).toFixed(1)}%`;
  document.getElementById("kpi-unmet").textContent = unmetDemand.toFixed(1);
  if (kpiUnmetCard) {
    kpiUnmetCard.classList.toggle("alert", unmetDemand > 0);
  }
  document.getElementById("kpi-impedance").textContent = meanImp.toFixed(2);
  document.getElementById("kpi-service").textContent = meanSvc.toFixed(2);
  document.getElementById("kpi-sat").textContent = maxSat.toFixed(2);
  document.getElementById("kpi-subcenters").textContent = `${subcenters} (${k3Count} / ${k4Count})`;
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

function getSaturationThreshold() {
  return state.world?.config?.saturation_upgrade_threshold ?? 0.85;
}

function getImpedanceScaleMax() {
  const cfg = state.world?.config;
  const brakeThr = cfg?.far_brake_impedance_threshold ?? 1.5;
  const k3Thr = cfg?.subcenter_nucleation_impedance ?? 1.8;
  return Math.max(4.0, Math.ceil(Math.max(brakeThr, k3Thr) * 1.35 * 2) / 2);
}

function saturationColor(sat) {
  const thr = getSaturationThreshold();
  const lowCut = thr * 0.6;
  const criticalCut = Math.max(1.25, thr * 1.4);
  if (sat < lowCut) return "#22c55e";
  if (sat < thr) return "#eab308";
  if (sat < criticalCut) return "#f97316";
  return "#ef4444";
}

function impedanceColor(imp) {
  const maxScale = getImpedanceScaleMax();
  const t = Math.min(1, Math.max(0, imp / maxScale));
  const r = Math.round(30 + 215 * t);
  const g = Math.round(145 - 100 * Math.max(0, t - 0.35));
  const b = Math.round(170 * (1 - t));
  return `rgb(${r}, ${g}, ${b})`;
}

function cellFill(cell) {
  if (state.lens === "landuse") {
    if (cell.role === "subcenter") {
      return cell.subcenter_kind === "k4" ? SUBCENTER_K4_COLOR : SUBCENTER_K3_COLOR;
    }
    return ROLE_COLORS[cell.role] || "#334155";
  }
  if (state.lens === "impedance") {
    return cell.cell_kind === "plaza" ? "#334155" : impedanceColor(cell.impedance);
  }
  // Lente de fluxos: fundo discreto para destacar arestas
  return cell.cell_kind === "plaza" ? "#1e293b" : "#111827";
}

function drawCellTagBadge(cx, cy, tag, accentColor) {
  const w = tag.length > 1 ? 18 : 14;
  const h = 13;
  const x = cx - w / 2;
  const y = cy - h / 2;
  const r = 4;

  ctx.save();
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();

  ctx.fillStyle = "#0b1120";
  ctx.fill();
  ctx.lineWidth = 1.5;
  ctx.strokeStyle = accentColor;
  ctx.stroke();

  ctx.fillStyle = "#f8fafc";
  ctx.font = "bold 8.5px sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(tag, cx, cy + 0.5);
  ctx.restore();
}

function drawBrakeRing(cx, cy) {
  ctx.save();
  // Anel externo tracejado ambar
  ctx.beginPath();
  ctx.setLineDash([4, 3]);
  ctx.arc(cx, cy, 14, 0, Math.PI * 2);
  ctx.strokeStyle = "#facc15";
  ctx.lineWidth = 2.2;
  ctx.stroke();

  // Anel interno solido laranja/ambar para contraste duplo
  ctx.beginPath();
  ctx.setLineDash([]);
  ctx.arc(cx, cy, 10.2, 0, Math.PI * 2);
  ctx.strokeStyle = "#f59e0b";
  ctx.lineWidth = 1.5;
  ctx.stroke();
  ctx.restore();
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
    ctx.globalAlpha = state.lens === "flows" ? 0.85 : 0.92;
    ctx.fill();
    ctx.globalAlpha = 1.0;

    const isHover = cell.id === state.hoveredCellId;
    const isK4 = cell.role === "subcenter" && cell.subcenter_kind === "k4";
    ctx.lineWidth = isHover
      ? 2.6
      : cell.role === "center" || cell.role === "subcenter"
      ? 2.0
      : cell.is_anchor
      ? 1.8
      : 0.9;
    ctx.strokeStyle = isHover
      ? "#ffffff"
      : cell.role === "center"
      ? "#fde047"
      : cell.role === "subcenter"
      ? isK4
        ? "#5eead4"
        : "#fda4af"
      : cell.is_anchor
      ? "#f8fafc"
      : "#273449";
    ctx.stroke();

    const [cx, cy] = tf.toScreen(cell.centroid);

    // Anel duplo/tracejado de Freio FAR ativo (visivel em Uso do Solo e Impedancia)
    if (cell.brake_active && state.lens !== "flows") {
      drawBrakeRing(cx, cy);
    }

    // Rótulos de Centro (C), Subcentro K3/K4 e Âncoras
    if (cell.is_anchor || cell.role === "center" || cell.role === "subcenter") {
      let tag = "P";
      let badgeColor = "#e2e8f0";
      if (cell.role === "center") {
        tag = "C";
        badgeColor = CENTER_COLOR;
      } else if (cell.role === "subcenter") {
        tag = cell.subcenter_kind === "k4" ? "K4" : "K3";
        badgeColor = cell.subcenter_kind === "k4" ? SUBCENTER_K4_COLOR : SUBCENTER_K3_COLOR;
      } else if (cell.role === "resource") {
        tag = "R";
        badgeColor = ROLE_COLORS.resource;
      } else if (cell.role === "industrial") {
        tag = "I";
        badgeColor = ROLE_COLORS.industrial;
      } else if (cell.role === "port") {
        tag = "P";
        badgeColor = ROLE_COLORS.port;
      }
      drawCellTagBadge(cx, cy, tag, badgeColor);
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
      ctx.setLineDash([6, 4]);
      ctx.strokeStyle = isHover ? "#ffffff" : "#ef4444";
      ctx.lineWidth = isHover ? 3.5 : 2.3;
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.stroke();
      ctx.setLineDash([]);

      // Marca de corte no ponto medio
      const mx = (x1 + x2) * 0.5;
      const my = (y1 + y2) * 0.5;
      ctx.strokeStyle = "#fca5a5";
      ctx.lineWidth = 1.8;
      ctx.beginPath();
      ctx.moveTo(mx - 4, my - 4);
      ctx.lineTo(mx + 4, my + 4);
      ctx.moveTo(mx + 4, my - 4);
      ctx.lineTo(mx - 4, my + 4);
      ctx.stroke();

      ctx.restore();
      return;
    }

    let strokeColor = "rgba(148, 163, 184, 0.5)";
    let lineWidth = 1.4;

    if (state.lens === "flows") {
      strokeColor = saturationColor(edge.saturation);
      const modalBase =
        edge.passenger_modal === "metro" ? 4.2 : edge.passenger_modal === "brt" ? 2.7 : 1.5;
      lineWidth = Math.min(8.5, modalBase + edge.saturation * 2.1);
    } else if (edge.passenger_modal === "metro") {
      strokeColor = "#38bdf8";
      lineWidth = 4.2;
    } else if (edge.passenger_modal === "brt") {
      strokeColor = "#facc15";
      lineWidth = 2.8;
    }

    // Halo de ponte para travessia do rio
    if (edge.crosses_river) {
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.strokeStyle = "rgba(248, 250, 252, 0.36)";
      ctx.lineWidth = lineWidth + 4;
      ctx.stroke();
    }

    // Linha principal (modal de passageiros / saturacao)
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.strokeStyle = isHover ? "#ffffff" : strokeColor;
    ctx.lineWidth = isHover ? lineWidth + 1.8 : lineWidth;
    ctx.stroke();

    // Realce de trilho central discreto para Metro na lente de Fluxos
    if (state.lens === "flows" && edge.passenger_modal === "metro") {
      ctx.beginPath();
      ctx.setLineDash([6, 4]);
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.strokeStyle = "rgba(248, 250, 252, 0.55)";
      ctx.lineWidth = 1.2;
      ctx.stroke();
      ctx.setLineDash([]);
    }

    // Ferrovia isolada paralela tracejada para carga
    if (edge.freight_modal === "rail") {
      const dx = x2 - x1;
      const dy = y2 - y1;
      const len = Math.max(1, Math.hypot(dx, dy));
      const nx = (-dy / len) * 4.0;
      const ny = (dx / len) * 4.0;
      ctx.beginPath();
      ctx.setLineDash([5, 3]);
      ctx.moveTo(x1 + nx, y1 + ny);
      ctx.lineTo(x2 + nx, y2 + ny);
      ctx.strokeStyle = "#c084fc";
      ctx.lineWidth = 2.2;
      ctx.stroke();
      ctx.setLineDash([]);
    }

    // Badge circular de obra em andamento
    if (edgeOrders.length > 0) {
      const mx = (x1 + x2) * 0.5;
      const my = (y1 + y2) * 0.5;
      ctx.beginPath();
      ctx.arc(mx, my, 8, 0, Math.PI * 2);
      ctx.fillStyle = "#f59e0b";
      ctx.fill();
      ctx.lineWidth = 1.3;
      ctx.strokeStyle = "#fef08a";
      ctx.stroke();
      ctx.fillStyle = "#0b1120";
      ctx.font = "bold 9px sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(String(edgeOrders[0].remaining_epochs), mx, my + 0.5);
    }

    ctx.restore();
  });
}

function renderLegend() {
  const cfg = state.world?.config;
  const items = [];

  if (state.lens === "landuse") {
    items.push(
      `<span class="legend-item"><i class="swatch circle-badge" style="border-color:${CENTER_COLOR}">C</i>Centro (C)</span>`,
      `<span class="legend-item"><i class="swatch" style="background:${SUBCENTER_K3_COLOR}"></i>Subcentro K3</span>`,
      `<span class="legend-item"><i class="swatch" style="background:${SUBCENTER_K4_COLOR}"></i>Subcentro K4</span>`,
      `<span class="legend-item"><i class="swatch" style="background:${ROLE_COLORS.residential}"></i>${ROLE_LABELS.residential}</span>`,
      `<span class="legend-item"><i class="swatch" style="background:${ROLE_COLORS.rural}"></i>${ROLE_LABELS.rural}</span>`,
      `<span class="legend-item"><i class="swatch" style="background:${ROLE_COLORS.industrial}"></i>${ROLE_LABELS.industrial}</span>`,
      `<span class="legend-item"><i class="swatch" style="background:${ROLE_COLORS.resource}"></i>${ROLE_LABELS.resource}</span>`,
      `<span class="legend-item"><i class="swatch" style="background:${ROLE_COLORS.port}"></i>${ROLE_LABELS.port}</span>`,
      `<span class="legend-item"><i class="swatch" style="background:${ROLE_COLORS.plaza_service}"></i>${ROLE_LABELS.plaza_service}</span>`,
      `<span class="legend-item"><i class="swatch" style="background:${ROLE_COLORS.buffer}"></i>${ROLE_LABELS.buffer}</span>`,
      `<span class="legend-item"><i class="swatch brake-ring"></i>Freio FAR ativo</span>`,
      `<span class="legend-item"><i class="line-swatch river"></i>Rio</span>`
    );
  } else if (state.lens === "flows") {
    const thr = cfg?.saturation_upgrade_threshold ?? 0.85;
    const lowCut = thr * 0.6;
    const criticalCut = Math.max(1.25, thr * 1.4);

    items.push(
      `<span class="legend-item"><i class="line-swatch local"></i>Local</span>`,
      `<span class="legend-item"><i class="line-swatch brt"></i>BRT</span>`,
      `<span class="legend-item"><i class="line-swatch metro"></i>Metrô</span>`,
      `<span class="legend-item"><i class="line-swatch rail"></i>Ferrovia de Carga</span>`,
      `<span class="legend-item"><i class="line-swatch cut"></i>Via Cortada</span>`,
      `<span class="legend-item"><i class="badge-swatch">k</i>Badge de Obra (k épocas)</span>`,
      `<span class="legend-divider"></span>`,
      `<span class="legend-item"><i class="swatch" style="background:#22c55e"></i>Sat &lt; ${lowCut.toFixed(2)}</span>`,
      `<span class="legend-item"><i class="swatch" style="background:#eab308"></i>${lowCut.toFixed(2)}–${thr.toFixed(2)}</span>`,
      `<span class="legend-item"><i class="swatch" style="background:#f97316"></i>≥ ${thr.toFixed(2)} (Limiar Upgrade)</span>`,
      `<span class="legend-item"><i class="swatch" style="background:#ef4444"></i>≥ ${criticalCut.toFixed(2)} (Crítico)</span>`
    );
  } else {
    const maxScale = getImpedanceScaleMax();
    const brakeThr = cfg?.far_brake_impedance_threshold ?? 1.5;
    const k3Thr = cfg?.subcenter_nucleation_impedance ?? 1.8;
    const brakePct = Math.min(96, Math.max(4, (brakeThr / maxScale) * 100));
    const k3Pct = Math.min(96, Math.max(4, (k3Thr / maxScale) * 100));

    const stops = [0, 0.25, 0.5, 0.75, 1]
      .map((t) => `${impedanceColor(t * maxScale)} ${Math.round(t * 100)}%`)
      .join(", ");

    items.push(
      `<div class="legend-scale-block">
        <div class="impedance-gradient-wrap">
          <div class="impedance-gradient-bar" style="background: linear-gradient(90deg, ${stops});"></div>
          <div class="impedance-tick" style="left:${brakePct.toFixed(1)}%;">
            <span class="impedance-tick-line brake"></span>
            <span class="impedance-tick-label">Freio FAR (${brakeThr.toFixed(2)})</span>
          </div>
          <div class="impedance-tick" style="left:${k3Pct.toFixed(1)}%;">
            <span class="impedance-tick-line k3"></span>
            <span class="impedance-tick-label" style="margin-top:${Math.abs(k3Pct - brakePct) < 22 ? "12px" : "1px"};">Nucleação K3 (${k3Thr.toFixed(2)})</span>
          </div>
        </div>
      </div>`,
      `<span class="legend-item"><i class="swatch brake-ring"></i>Freio FAR ativo</span>`
    );
  }

  legendBar.innerHTML = items.join("");
}

function renderHistoryChart(history) {
  const dpr = window.devicePixelRatio || 1;
  const rect = chartCanvas.getBoundingClientRect();
  const w = Math.max(260, Math.round(rect.width || 320));
  const h = Math.max(130, Math.round(rect.height || 150));

  chartCanvas.width = Math.round(w * dpr);
  chartCanvas.height = Math.round(h * dpr);
  chartCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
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
  const padY = 16;
  const plotW = w - padX * 2;
  const plotH = h - padY * 2;
  const maxImp = Math.max(2.0, ...history.map((m) => m.mean_impedance));

  const xAt = (idx) =>
    history.length === 1 ? padX + plotW * 0.5 : padX + (idx / (history.length - 1)) * plotW;

  // Marcadores verticais sutis para eventos estruturais (K3, K4, Obra concluida)
  history.forEach((m, idx) => {
    const kinds = Array.isArray(m.event_kinds) ? m.event_kinds : [];
    const markers = [];
    if (kinds.includes("subcenter_k3")) markers.push("#fb7185");
    if (kinds.includes("subcenter_k4")) markers.push("#14b8a6");
    if (kinds.includes("construction_completed")) markers.push("#facc15");
    if (markers.length === 0) return;

    const x = xAt(idx);
    chartCtx.save();
    chartCtx.setLineDash([2, 3]);
    chartCtx.strokeStyle = "rgba(148, 163, 184, 0.35)";
    chartCtx.lineWidth = 1;
    chartCtx.beginPath();
    chartCtx.moveTo(x, padY);
    chartCtx.lineTo(x, h - padY);
    chartCtx.stroke();
    chartCtx.setLineDash([]);

    markers.forEach((color, mIdx) => {
      chartCtx.beginPath();
      chartCtx.arc(x, h - 6 - mIdx * 7, 2.8, 0, Math.PI * 2);
      chartCtx.fillStyle = color;
      chartCtx.fill();
    });
    chartCtx.restore();
  });

  // Serie 0: map_occupancy (0..100% area + linha sutil)
  chartCtx.save();
  chartCtx.beginPath();
  history.forEach((m, idx) => {
    const occ = Math.min(1, Math.max(0, m.map_occupancy ?? 0));
    const x = xAt(idx);
    const y = padY + plotH * (1 - occ);
    if (idx === 0) chartCtx.moveTo(x, y);
    else chartCtx.lineTo(x, y);
  });
  const lastX = xAt(history.length - 1);
  const firstX = xAt(0);
  chartCtx.lineTo(lastX, padY + plotH);
  chartCtx.lineTo(firstX, padY + plotH);
  chartCtx.closePath();
  chartCtx.fillStyle = "rgba(167, 139, 250, 0.14)";
  chartCtx.fill();

  chartCtx.beginPath();
  history.forEach((m, idx) => {
    const occ = Math.min(1, Math.max(0, m.map_occupancy ?? 0));
    const x = xAt(idx);
    const y = padY + plotH * (1 - occ);
    if (idx === 0) chartCtx.moveTo(x, y);
    else chartCtx.lineTo(x, y);
  });
  chartCtx.strokeStyle = "#a78bfa";
  chartCtx.lineWidth = 1.6;
  chartCtx.setLineDash([4, 2]);
  chartCtx.stroke();
  chartCtx.restore();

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
  chartCtx.textAlign = "left";
  chartCtx.fillText(`Imp máx: ${maxImp.toFixed(1)}`, 6, 11);
  chartCtx.textAlign = "right";
  chartCtx.fillText(`E${history[history.length - 1].epoch} · 100%`, w - 6, 11);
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

function formatRoleInspector(cell) {
  const baseLabel = ROLE_LABELS[cell.role] || cell.role;
  if (cell.role === "subcenter") {
    if (cell.subcenter_kind === "k4") {
      return `${baseLabel} <span class="inspector-badge k4">K4 — Corredor/TOD</span>`;
    }
    return `${baseLabel} <span class="inspector-badge k3">K3 — Isolamento</span>`;
  }
  return `${escapeHtml(baseLabel)}${cell.is_anchor ? " [Âncora]" : ""}`;
}

function refreshInspector() {
  if (!state.world) return;
  const satThreshold = getSaturationThreshold();

  if (state.hoveredEdgeId) {
    const edge = state.world.edges.find((e) => e.id === state.hoveredEdgeId);
    if (edge) {
      const passengerLabel = PASSENGER_MODAL_LABELS[edge.passenger_modal] || edge.passenger_modal;
      const freightLabel =
        edge.freight_modal === "rail"
          ? "Segregada (Ferrovia)"
          : "Compartilhada 2,5× (Rodoviária)";
      const satStatus = !edge.active
        ? `<span class="inspector-badge warn">Via cortada</span>`
        : edge.saturation >= satThreshold
        ? `<span class="inspector-badge warn">Acima do limiar (≥ ${satThreshold.toFixed(2)})</span>`
        : `<span class="inspector-badge ok">Abaixo do limiar (&lt; ${satThreshold.toFixed(2)})</span>`;

      const edgeOrders = (state.world.construction_queue || []).filter(
        (o) => o.edge_id === edge.id
      );
      const orderText =
        edgeOrders.length > 0
          ? edgeOrders
              .map((o) => {
                const targetLabel =
                  o.target_modal === "rail"
                    ? "Ferrovia"
                    : PASSENGER_MODAL_LABELS[o.target_modal] || o.target_modal.toUpperCase();
                return `${escapeHtml(targetLabel)} (${o.remaining_epochs} ép.)`;
              })
              .join(", ")
          : "Nenhuma";

      inspectorEl.innerHTML = `
        <table class="inspector-table">
          <tr><td>Aresta</td><td>${escapeHtml(edge.id)} (${escapeHtml(edge.source)} ↔ ${escapeHtml(edge.target)})</td></tr>
          <tr><td>Estado da Via</td><td>${edge.active ? "Ativa" : "Cortada"}</td></tr>
          <tr><td>Travessia de Rio</td><td>${edge.crosses_river ? `Ponte (${edge.cost_multiplier}×)` : "Não"}</td></tr>
          <tr><td>Modal Passageiros</td><td>${escapeHtml(passengerLabel)} (cap. ${edge.passenger_capacity.toFixed(0)})</td></tr>
          <tr><td>Modal Carga</td><td>${freightLabel} (cap. ${edge.freight_capacity.toFixed(0)})</td></tr>
          <tr><td>Fluxo Passageiros</td><td>${edge.passenger_flow.toFixed(1)}</td></tr>
          <tr><td>Fluxo Carga</td><td>${edge.freight_flow.toFixed(1)}</td></tr>
          <tr><td>Saturação</td><td>${edge.saturation.toFixed(2)} (seq. ${edge.saturated_streak})</td></tr>
          <tr><td>Limiar de Upgrade</td><td>${satStatus}</td></tr>
          <tr><td>Obra em Fila</td><td>${orderText}</td></tr>
        </table>`;
      return;
    }
  }

  if (state.hoveredCellId) {
    const cell = state.world.cells.find((c) => c.id === state.hoveredCellId);
    if (cell) {
      const kindLabel = cell.cell_kind === "plaza" ? "Praça" : "Macro-célula";
      const isHabitable =
        cell.cell_kind === "macro" && !cell.is_anchor && HABITABLE_ROLES.has(cell.role);
      const capacity = cell.far_max * 50.0;
      const occPct = capacity > 0 ? (cell.population / capacity) * 100 : 0;
      const occupancyRow = isHabitable
        ? `<tr><td>Ocupação Física</td><td>${cell.population.toFixed(1)} / ${capacity.toFixed(0)} hab (${occPct.toFixed(1)}%)</td></tr>`
        : "";
      const brakeAlert = cell.brake_active
        ? `<div class="inspector-alert"><strong>Freio FAR Ativo:</strong> ${escapeHtml(
            cell.brake_reason || "Restrição de densidade aplicada"
          )}</div>`
        : "";

      inspectorEl.innerHTML = `
        <table class="inspector-table">
          <tr><td>Célula</td><td>${escapeHtml(cell.id)} (${kindLabel})</td></tr>
          <tr><td>Uso / Papel</td><td>${formatRoleInspector(cell)}</td></tr>
          ${occupancyRow}
          <tr><td>População</td><td>${cell.population.toFixed(1)}</td></tr>
          <tr><td>Empregos</td><td>${cell.jobs.toFixed(1)}</td></tr>
          <tr><td>Fluxo de Passagem</td><td>${(cell.through_flow ?? 0).toFixed(1)}</td></tr>
          <tr><td>FAR Máx.</td><td>${cell.far_max.toFixed(2)}${cell.brake_active ? " (Freio ativo)" : ""}</td></tr>
          <tr><td>Impedância</td><td>${cell.impedance.toFixed(2)}</td></tr>
          <tr><td>Qualidade Serviço</td><td>${cell.service_quality.toFixed(2)}</td></tr>
          <tr><td>Poluição</td><td>${cell.pollution.toFixed(2)}</td></tr>
        </table>
        ${brakeAlert}`;
      return;
    }
  }

  inspectorEl.textContent = "Passe o mouse ou clique sobre uma célula ou aresta no mapa.";
}

function renderEventsFeed(events) {
  if (!eventsFeedEl) return;
  if (!events || events.length === 0) {
    eventsFeedEl.textContent = "Nenhum evento registrado até o momento.";
    return;
  }

  const recent = events.slice(-5).reverse();
  const rows = recent.map((ev) => {
    const kind = ev.kind || "event";
    const badgeLabel = EVENT_BADGE_LABELS[kind] || kind;
    return `
      <li class="event-item">
        <span class="event-epoch">E${escapeHtml(ev.epoch)}</span>
        <span class="event-badge ${escapeHtml(kind)}">${escapeHtml(badgeLabel)}</span>
        <span class="event-summary">${escapeHtml(ev.summary)}</span>
      </li>`;
  });
  eventsFeedEl.innerHTML = `<ul class="events-list">${rows.join("")}</ul>`;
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
    nucleation_mode: selectNucleationMode.value,
    seed: Number.isFinite(seedVal) ? seedVal : 42,
    enable_far_brake: flagInputs.enable_far_brake.checked,
    enable_modal_upgrade: flagInputs.enable_modal_upgrade.checked,
    enable_subcenter_nucleation: flagInputs.enable_subcenter_nucleation.checked,
    enable_freight_separation: flagInputs.enable_freight_separation.checked,
    enable_pollution_buffer: flagInputs.enable_pollution_buffer.checked,
  };
}

// Eventos de UI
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
    nucleation_mode: selectNucleationMode.value,
  });
});

selectGeometry.addEventListener("change", () => {
  stopPlay();
  apiRequest("/api/reset", "POST", buildResetPayload());
});

selectNucleationMode.addEventListener("change", () => {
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

window.addEventListener("resize", () => {
  renderWorld();
  if (state.world) {
    renderHistoryChart(state.world.history || []);
  }
});

// Inicializacao
apiRequest("/api/state", "GET");
