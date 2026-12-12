# Registro de Decisões Arquiteturais (ADRs)

## ADR-001: Arquitetura Híbrida Python (FastAPI) + Canvas 2D Estático (Sem Bundler)
- **Status:** Aprovada
- **Contexto:** O simulador precisa de bibliotecas maduras para grafos e geometria computacional (`scipy`, `networkx`, `numpy`) para experimentos analíticos e testes em lote, mas também exige visualização interativa imediata para diagnosticar falhas espaciais.
- **Decisão:** Implementar todo o motor de domínio e regras em Python puro desacoplado (`src/sim_urbano/core` e `rules`), exposto via `FastAPI`, servindo um frontend estático em Vanilla JS + Canvas 2D (`web/`) sem Node.js ou bundler.
- **Consequências:**
  - *Positivas:* Motor testável e executável em modo headless; zero fricção de toolchain frontend; contratos tipados em Pydantic.
  - *Negativas:* Comunicação por snapshot JSON limita a animação contínua em altíssima taxa de quadros no backend, o que é aceitável para uma simulação discreta por épocas.

## ADR-002: Inicialização da Arquitetura Anti-Drift em Projeto Greenfield
- **Status:** Aprovada
- **Contexto:** Projetos orientados por agentes tendem a sofrer drift arquitetural, perda de contexto entre sessões e expansão indevida de escopo quando não há fonte única de verdade e contratos explícitos de tarefa.
- **Decisão:** Adotar desde o commit inicial a estrutura Anti-Drift composta por `STATE.md` (SSOT de execução), `AGENTS.md` (regras invioláveis), `docs/ARCHITECTURE.md` e `docs/DECISIONS.md`, `tasks/` com `TEMPLATE.md`, skills `.agents/skills/start-task` e `finish-task`, script `scripts/council-packet.ps1` e marcação Git `council-sync`.
- **Consequências:**
  - *Positivas:* Rastreabilidade entre decisões do Conselho e execução; auditoria objetiva via `council-packet.md`; prevenção de regressões e escopo extra.
  - *Negativas:* Pequena sobrecarga documental ao iniciar e encerrar cada tarefa.
