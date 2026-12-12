# STATE.md — Fonte Única da Verdade (SSOT)

## Objetivo Atual
Construir o **Simulador Urbano Procedural Homeostático (v1)** com motor determinístico em Python (`src/sim_urbano/core` e `rules`), exposto via `FastAPI` e visualizado em frontend estático Vanilla JS + Canvas 2D (`web/`), sem Node.js ou bundler.

## Funcionalidades Concluídas
- Infraestrutura de governança Anti-Drift inicializada (`STATE.md`, `AGENTS.md`, `docs/DECISIONS.md`, `tasks/TEMPLATE.md`, skills e `scripts/council-packet.ps1`).

## Tasks Ativas / Backlog Inicial
- [ ] **TASK-001:** Scaffolding do projeto, contratos de estado (`SimConfig`, `WorldState`) e gerador espacial determinístico (`hex_666` e `oct_488`).
- [ ] **TASK-002 (Prevista):** Motor de demanda superlinear ($N^{1,15}$), roteamento dual (passageiros e carga), impedância de serviços e regras homeostáticas (`rules/`).
- [ ] **TASK-003 (Prevista):** Camada `FastAPI` (`api/`) e frontend estático Canvas 2D (`web/`).

## Dívidas Técnicas / Riscos
- Nenhuma identificada no momento.
