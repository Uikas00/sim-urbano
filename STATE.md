# STATE.md — Fonte Única da Verdade (SSOT)

## Objetivo Atual
Construir o **Simulador Urbano Procedural Homeostático (v1)** com motor determinístico em Python (`src/sim_urbano/core` e `rules`), exposto via `FastAPI` e visualizado em frontend estático Vanilla JS + Canvas 2D (`web/`), sem Node.js ou bundler.

## Funcionalidades Concluídas
- Infraestrutura de governança Anti-Drift inicializada (`STATE.md`, `AGENTS.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `tasks/TEMPLATE.md`, skills `.agents/skills/{start-task,finish-task}` e `scripts/council-packet.ps1`, com tag Git `council-sync`).
- **TASK-001 (Concluída):**
  - Scaffolding Python via `pyproject.toml` com ambiente `.venv` (`numpy`, `scipy`, `networkx`, `pydantic`, `fastapi`, `uvicorn`, `pytest`).
  - `src/sim_urbano/core/config.py`: `SimConfig` e presets (`homeostatic`, `rigid_radial`, `japan_far_only`).
  - `src/sim_urbano/core/models.py`: contratos Pydantic JSON-serializáveis (`Cell`, `Edge`, `ConstructionOrder`, `EpochMetrics`, `WorldState`).
  - `src/sim_urbano/core/generator.py`: `generate_world(config)` determinístico com modos `hex_666` e `oct_488` (octógonos `macro` + praças `plaza`), rio com `crosses_river=True` / `cost_multiplier=3.0`, grafo 100% conexo e âncoras fixas (`center`, `resource`, `industrial`, `port`).
  - `tests/test_generator.py`: suíte determinística validada via `pytest`.

## Tasks Ativas / Backlog Inicial
- [x] **TASK-001:** Scaffolding do projeto, contratos de estado (`SimConfig`, `WorldState`) e gerador espacial determinístico (`hex_666` e `oct_488`).
- [ ] **TASK-002 (Próxima / Prevista):** Motor de demanda superlinear ($N^{1,15}$), roteamento dual (passageiros e carga), impedância de serviços e regras homeostáticas (`rules/`).
- [ ] **TASK-003 (Prevista):** Camada `FastAPI` (`api/`) e frontend estático Canvas 2D (`web/`).

## Dívidas Técnicas / Riscos
- Nenhuma identificada no momento.
