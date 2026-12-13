# STATE.md — Fonte Única da Verdade (SSOT)

## Objetivo Atual
Construir o **Simulador Urbano Procedural Homeostático (v1.1)** com motor determinístico em Python (`src/sim_urbano/core` e `rules`), exposto via `FastAPI` e visualizado em frontend estático Vanilla JS + Canvas 2D (`web/`), sem Node.js ou bundler. *(Escopo v1 concluído: `TASK-001`, `TASK-002` e `TASK-003`; evolução v1.1 conforme `ADR-003` concluída: `TASK-004` e `TASK-005`).*

## Funcionalidades Concluídas
- Infraestrutura de governança Anti-Drift inicializada (`STATE.md`, `AGENTS.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `tasks/TEMPLATE.md`, skills `.agents/skills/{start-task,finish-task}` e `scripts/council-packet.ps1`, com tag Git `council-sync`).
- **TASK-001 (Concluída):**
  - Scaffolding Python via `pyproject.toml` com ambiente `.venv` (`numpy`, `scipy`, `networkx`, `pydantic`, `fastapi`, `uvicorn`, `pytest`).
  - `src/sim_urbano/core/config.py`: `SimConfig` e presets (`homeostatic`, `rigid_radial`, `japan_far_only`).
  - `src/sim_urbano/core/models.py`: contratos Pydantic JSON-serializáveis (`Cell`, `Edge`, `ConstructionOrder`, `EpochMetrics`, `WorldState`).
  - `src/sim_urbano/core/generator.py`: `generate_world(config)` determinístico com modos `hex_666` e `oct_488`, rio com `crosses_river=True` / `cost_multiplier=3.0`, grafo 100% conexo e âncoras fixas (`center`, `resource`, `industrial`, `port`).
  - `tests/test_generator.py`: suíte determinística validada via `pytest`.
- **TASK-002 (Concluída):**
  - `src/sim_urbano/rules/demand.py`: crescimento superlinear ($N^{1,15}$), alocação respeitando `far_max * 50.0`, promoção `rural -> residential` e escala de empregos/poluição.
  - `src/sim_urbano/rules/routing.py`: roteamento dual Dijkstra (passageiros gravitacional + cadeia de carga), peso viário $2{,}5\times$ em `road` vs. segregação em `rail`, `saturated_streak` e resiliência a corte de arestas (`active=False` / `NetworkXNoPath`).
  - `src/sim_urbano/rules/services.py`: degradação de `service_quality` em `[0.0, 1.0]` com bônus de proximidade a `plaza_service` e `center`/`subcenter`.
  - `src/sim_urbano/rules/homeostasis.py`: fila de obras com latência (`advance_construction`) e 5 regras plugáveis (`enable_far_brake`, `enable_modal_upgrade`, `enable_freight_separation`, `enable_subcenter_nucleation`, `enable_pollution_buffer`).
  - `src/sim_urbano/rules/pipeline.py`: `step_epoch` puro, `run_simulation` e `record_metrics`.
  - `tests/test_routing.py` e `tests/test_homeostasis.py`: suíte completa validando determinismo, pureza, latência, corte de aresta, comparação A/B (`homeostatic` vs. `rigid_radial`) e desacoplamento sem imports de API.
- **TASK-003 (Concluída):**
  - `src/sim_urbano/api/app.py`: fábrica `create_app()` + `app` FastAPI com `GET /api/state`, `POST /api/step`, `POST /api/reset`, `POST /api/preset`, `POST /api/edges/{edge_id}/toggle` e serving estático relativo de `web/`.
  - `web/index.html`, `web/styles.css`, `web/app.js`: interface Vanilla JS + Canvas 2D estritamente "burra" com 3 lentes visuais, hit-test para corte de arestas e inspeção de células/arestas, KPIs, controles de preset/geometria/seed/flags e mini-gráfico de `mean_impedance` e `mean_service_quality`.
  - `tests/test_api.py`: suíte HTTP cobrindo contratos, validações `422`/`404`, assets estáticos e determinismo ponta a ponta (`httpx` adicionado às dependências `dev` em `pyproject.toml`).
- **TASK-004 (Concluída — v1.1 / ADR-003):**
  - `src/sim_urbano/core/config.py`: `NucleationMode` (`k3_only`, `k4_corridor`, `losch_hybrid`), `growth_base_delta`, multiplicadores de verticalização (`brt_far_multiplier`, `metro_far_multiplier`, `subcenter_far_multiplier`), limiares K4 (`k4_through_flow_threshold`, `k4_local_friction_factor`) e suporte a `nucleation_mode` em `get_preset_config`.
  - `src/sim_urbano/core/models.py`: `SubcenterKind`, `EventKind`, `SimulationEvent` e campos retrocompatíveis em `Cell` (`through_flow`, `subcenter_kind`, `brake_reason`), `EpochMetrics` (`total_capacity`, `map_occupancy`, `unmet_demand`, `k3_subcenter_count`, `k4_subcenter_count`, `event_kinds`) e `WorldState` (`last_unmet_demand`, `events`).
  - `src/sim_urbano/rules/`: calibração evolutiva + `compute_habitable_capacity` + `last_unmet_demand` em `demand.py`; `through_flow` e atrito local/expresso em `k4` em `routing.py`; atenuação contínua de `service_quality` em `services.py`; verticalização progressiva de `far_max`, `brake_reason`, nucleação híbrida $K=3 + K=4$ e emissão de `SimulationEvent` em `homeostasis.py`; sincronização de época de eventos e métricas v1.1 em `pipeline.py`.
  - `src/sim_urbano/api/app.py`: suporte a `nucleation_mode` em `ResetRequest` e `PresetRequest`.
  - `tests/test_routing.py`, `tests/test_homeostasis.py`, `tests/test_api.py`: validação de `through_flow`, atrito local/expresso, fôlego de 35 épocas, demanda reprimida/lotação, testes A/B de Lösch e contratos `nucleation_mode` / `422`.
- **TASK-005 (Concluída — v1.1 / ADR-003):**
  - `web/index.html`, `web/styles.css`, `web/app.js`: seletor `#select-nucleation-mode`, KPIs `#kpi-occupancy`, `#kpi-unmet` (`#kpi-unmet-card.alert`) e `#kpi-subcenters` (`K3 / K4`), diferenciação visual `C` / `K3` / `K4`, anel de Freio FAR e estilos de modais/obras no Canvas 2D, legendas dinâmicas guiadas por `state.config`, gráfico temporal com `map_occupancy` e marcadores de eventos, inspetor traduzido em português, mini-feed `#events-feed` e correção de persistência de erro em `statusPill` (`.status-pill.error`) em `apiRequest()`.
  - `tests/test_api.py`: validação de serving estático para os controles, KPIs, telemetria e estilos da v1.1 (`GET /`, `GET /app.js`, `GET /styles.css`).

## Tasks Ativas / Backlog Inicial
- [x] **TASK-001:** Scaffolding do projeto, contratos de estado (`SimConfig`, `WorldState`) e gerador espacial determinístico (`hex_666` e `oct_488`).
- [x] **TASK-002:** Motor de demanda superlinear ($N^{1,15}$), roteamento dual (passageiros e carga), impedância de serviços e regras homeostáticas (`rules/`).
- [x] **TASK-003:** Camada `FastAPI` (`api/`) e frontend estático Canvas 2D (`web/`).
- [x] **TASK-004:** Calibração evolutiva, telemetria de ocupação/eventos e nucleação híbrida de Lösch ($K=3 + K=4$) no motor (`ADR-003` / v1.1).
- [x] **TASK-005:** Linguagem visual, legendas dinâmicas e observabilidade no frontend (`web/`) e validação de serving estático (`ADR-003` / v1.1).

## Dívidas Técnicas / Riscos
- Nenhuma identificada no momento.
