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

## ADR-003: Calibração Evolutiva, Nucleação Híbrida de Lösch (K=3/K=4) e Telemetria de Eventos (v1.1)
- **Status:** Aprovada
- **Contexto:** Experimentos pós-v1 revelaram três limitações: (1) curvas de impedância e serviço estabilizavam em linha reta após poucas épocas por lotação física silenciosa do mapa e clamping em `service_quality`; (2) a nucleação gerava apenas polos por isolamento ($K=3$), sem capturar subcentros de corredor/transbordo ($K=4$ / TOD); e (3) o frontend carecia de legendas sensíveis à lente, métricas de ocupação e explicações legíveis sem violar o princípio de frontend "burro".
- **Decisão:**
  1. Expor `total_capacity`, `map_occupancy`, `unmet_demand` e `SimulationEvent` diretamente nos contratos Pydantic do backend (`core/models.py`), recalibrando a taxa de crescimento e atrelando o aumento progressivo de `far_max` à conclusão de `brt`, `metro` e promoção a `subcenter`.
  2. Adicionar rastreamento de fluxo de passagem (`cell.through_flow`), discriminador `cell.subcenter_kind` (`"k3"` | `"k4"`) e modo configurável `nucleation_mode` (`"k3_only"` | `"k4_corridor"` | `"losch_hybrid"`), penalizando subcentros $K=4$ sobre vias ainda no modal `local` para refletir atrito entre tráfego local e expresso.
  3. Consumir esses contratos e os limiares de `state.config` diretamente em `web/` para legendas dinâmicas, gráfico com ocupação e marcadores de eventos, inspetor traduzido e mini-feed da época.
- **Consequências:**
  - *Positivas:* Distinção clara entre homeostase real e lotação física; fôlego evolutivo de 30–50+ épocas; testes A/B comparativos entre $K=3$, $K=4$ e híbrido; frontend totalmente explicativo sem duplicar regras urbanas.
  - *Negativas:* Pequeno aumento no tamanho do snapshot JSON por época devido ao histórico de `SimulationEvent` e novos campos em `Cell`/`EpochMetrics`, perfeitamente tolerável na escala de 30–60 macro-células.
