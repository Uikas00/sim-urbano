# STATE.md — Fonte Única da Verdade (SSOT)

## Objetivo Atual
Construir o **Simulador Urbano Procedural Homeostático (v1)** com motor determinístico em Python (`src/sim_urbano/core` e `rules`), exposto via `FastAPI` e visualizado em frontend estático Vanilla JS + Canvas 2D (`web/`), sem Node.js ou bundler.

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

## Tasks Ativas / Backlog Inicial
- [x] **TASK-001:** Scaffolding do projeto, contratos de estado (`SimConfig`, `WorldState`) e gerador espacial determinístico (`hex_666` e `oct_488`).
- [x] **TASK-002:** Motor de demanda superlinear ($N^{1,15}$), roteamento dual (passageiros e carga), impedância de serviços e regras homeostáticas (`rules/`).
- [ ] **TASK-003 (Próxima / Prevista):** Camada `FastAPI` (`api/`) e frontend estático Canvas 2D (`web/`).

## Dívidas Técnicas / Riscos
- Nenhuma identificada no momento.
