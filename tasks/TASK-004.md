# TASK-004: Calibração Evolutiva, Telemetria de Ocupação/Eventos e Nucleação Híbrida de Lösch (K=3 + K=4)

## 1. Contexto & Motivação
Após a entrega da v1, experimentos visuais identificaram estabilização prematura em linha reta causada por lotação silenciosa do espaço físico, destravamento insuficiente de `far_max` junto à infraestrutura de alta capacidade e clamping precoce de `service_quality`. Além disso, o motor só captura nucleação por isolamento ($K=3$), sem modelar subcentros orientados a corredores de passagem ($K=4$ / TOD). Alinhada à atualização v1.1 de `docs/ARCHITECTURE.md` e à `ADR-003`, esta tarefa calibra o fôlego evolutivo do motor para 30–50+ épocas, adiciona telemetria explícita de ocupação/demanda reprimida/eventos estruturados e implementa a nucleação híbrida $K=3 + K=4$ no backend (`core/`, `rules/` e contrato de `api/`).

## 2. Escopo & Requisitos
- [x] **Contratos de Configuração (`src/sim_urbano/core/config.py`):**
  - Adicionar `NucleationMode = Literal["k3_only", "k4_corridor", "losch_hybrid"]`.
  - Estender `SimConfig` com campos retrocompatíveis (valores default explícitos):
    - `nucleation_mode: NucleationMode = "losch_hybrid"`
    - `growth_base_delta: float = 11.0` (calibrável para fôlego de 30–50+ épocas)
    - `brt_far_multiplier: float = 1.65`
    - `metro_far_multiplier: float = 2.8`
    - `subcenter_far_multiplier: float = 1.35`
    - `k4_through_flow_threshold: float = 28.0`
    - `k4_local_friction_factor: float = 1.35`
  - Garantir que `get_preset_config` aceite `nucleation_mode` opcional, usando `"losch_hybrid"` por padrão em `homeostatic` e mantendo todas as regras inertes em `rigid_radial`.
- [x] **Contratos de Modelo e Telemetria (`src/sim_urbano/core/models.py`):**
  - Adicionar `SubcenterKind = Literal["k3", "k4"]` e `EventKind = Literal["subcenter_k3", "subcenter_k4", "construction_started", "construction_completed", "far_brake_activated", "far_brake_released", "buffer_created"]`.
  - Criar modelo `SimulationEvent(BaseModel)` com: `epoch: int`, `kind: EventKind`, `entity_id: str`, `summary: str` (frase curta e legível em português), `metadata: dict[str, Any] = Field(default_factory=dict)`.
  - Estender `Cell` (com defaults retrocompatíveis): `through_flow: float = 0.0`, `subcenter_kind: SubcenterKind | None = None`, `brake_reason: str | None = None`.
  - Estender `EpochMetrics` (com defaults retrocompatíveis): `total_capacity: float = 0.0`, `map_occupancy: float = 0.0`, `unmet_demand: float = 0.0`, `k3_subcenter_count: int = 0`, `k4_subcenter_count: int = 0`, `event_kinds: list[EventKind] = Field(default_factory=list)`.
  - Estender `WorldState` (com defaults retrocompatíveis): `last_unmet_demand: float = 0.0`, `events: list[SimulationEvent] = Field(default_factory=list)`.
- [x] **Calibração de Demanda e Diagnóstico de Ocupação (`src/sim_urbano/rules/demand.py`):**
  - Recalibrar `delta_pop` usando `config.growth_base_delta` e crescimento superlinear controlado (`N^1.15`) de forma que a cidade apresente dinâmica ativa contínua por 30 a 50+ épocas antes de atingir lotação física em `homeostatic`.
  - Registrar em `state.last_unmet_demand` a parcela exata `remaining` de demanda populacional que não pôde ser alocada por falta de capacidade ou bloqueio de freio/buffer naquela época.
  - Expor função auxiliar pura `compute_habitable_capacity(state: WorldState) -> float` somando `_cell_pop_capacity(c)` das células `macro` habitáveis (não-âncora, `role in ("rural", "residential", "center", "subcenter")`).
- [x] **Fluxo de Passagem (`through_flow`) e Atrito Local/Expresso (`src/sim_urbano/rules/routing.py`):**
  - Zerar `cell.through_flow = 0.0` no início de `route_flows`.
  - Durante `_route_passengers`, acumular o `flow` de cada viagem em `cell.through_flow` exclusivamente para os nós estritamente intermediários do caminho (`path_nodes[1:-1]`), medindo centralidade real de passagem.
  - Em `_update_saturations`: se uma aresta ativa ainda operar em `passenger_modal == "local"` e estiver conectada a pelo menos uma célula com `subcenter_kind == "k4"`, multiplicar a parcela de passageiros na saturação por `config.k4_local_friction_factor` (modelando o atrito entre transbordo local e fluxo de corredor sem faixa exclusiva; o atrito cessa automaticamente quando a aresta sobe para `brt` ou `metro`).
- [x] **Remoção de Clamping Prematuro (`src/sim_urbano/rules/services.py`):**
  - Substituir o bônus aditivo fixo que saturava `service_quality` em `1.0` por uma formulação contínua em `(0.0, 1.0]` onde a proximidade a `plaza_service` e `center`/`subcenter` atenua a penalidade de impedância/saturação (mantendo vantagem mensurável de `oct_488`/praças e de proximidade a centros sem achatar a curva em `1.0` nas primeiras épocas).
- [x] **Verticalização Progressiva, Nucleação Híbrida $K=3/K=4$ e Emissão de Eventos (`src/sim_urbano/rules/homeostasis.py`):**
  - **Eventos:** emitir `SimulationEvent` com `epoch = state.epoch + 1` (época em curso no ciclo `step_epoch`) para cada transição relevante: `construction_started`, `construction_completed`, `far_brake_activated`, `far_brake_released`, `subcenter_k3`, `subcenter_k4`, `buffer_created`.
  - **Destravamento Progressivo de `far_max` (estilo código japonês):** quando `cell.brake_active` for `False`, calcular o teto construtivo de acordo com a melhor infraestrutura concluída incidente na célula (`local`: `1.0x`, `brt`: `config.brt_far_multiplier`, `metro`: `config.metro_far_multiplier`) multiplicado por `config.subcenter_far_multiplier` caso a célula seja `center` ou `subcenter`. Quando `brake_active` for ativado, registrar em `cell.brake_reason` o motivo curto em português (ex.: `"Impedância acima do limiar"` ou `"Saturação média das vias incidentes"`), limpando para `None` ao liberar.
  - **Nucleação Híbrida de Lösch (controlada por `config.enable_subcenter_nucleation` e `config.nucleation_mode`):**
    - **$K=3$ (Isolamento / Deserto de Serviço — ativo em `k3_only` e `losch_hybrid`):** célula `macro` `residential`, `population >= 15.0`, `impedance >= config.subcenter_nucleation_impedance`, sem vizinho imediato `center`/`subcenter`/`industrial`. Promove para `role = "subcenter"`, `subcenter_kind = "k3"`, injeta empregos locais e emite evento `subcenter_k3`.
    - **$K=4$ (Corredor / TOD — ativo em `k4_corridor` e `losch_hybrid`):** célula `macro` não-âncora (`residential` ou `rural` com `population >= 10.0`), sem vizinho imediato `industrial` e não adjacente a outro `subcenter` $K=4$ (evitando conurbação colada), que apresente fluxo de passagem relevante (`cell.through_flow >= config.k4_through_flow_threshold`) com prioridade para eixos com `brt`/`metro` incidente (ou, em vias ainda `local`, apenas sob fluxo de passagem mais intenso, ex.: `>= 1.5 * config.k4_through_flow_threshold`, disparando o atrito local/expresso até o upgrade). Promove para `role = "subcenter"`, `subcenter_kind = "k4"`, injeta empregos de transbordo e emite evento `subcenter_k4`.
- [x] **Orquestrador e Métricas (`src/sim_urbano/rules/pipeline.py`):**
  - Garantir que `step_epoch` passe o número da próxima época (ou incremente `state.epoch` antes da emissão/padronize o carimbo de época) de forma que todos os `SimulationEvent` gerados dentro da época `t` tenham `event.epoch == t` e coincidam exatamente com `EpochMetrics.epoch == t`.
  - Em `record_metrics`, preencher `total_capacity`, `map_occupancy` (`round(total_population / total_capacity, 4)` se `total_capacity > 0` senão `0.0`), `unmet_demand` (`round(state.last_unmet_demand, 4)`), `k3_subcenter_count`, `k4_subcenter_count` e `event_kinds` (lista ordenada e sem duplicatas dos `kind` emitidos nesta época).
- [x] **Exposição na API (`src/sim_urbano/api/app.py`):**
  - Adicionar `nucleation_mode: NucleationMode | None = None` em `ResetRequest` e `PresetRequest`, aplicando o override em `SimConfig` sem quebrar chamadas existentes.
- [x] **Suíte de Testes (`tests/test_routing.py`, `tests/test_homeostasis.py`, `tests/test_api.py`):**
  - Validar `cell.through_flow > 0` em nós intermediários após `route_flows`.
  - Validar atrito local/expresso: subcentro `k4` em aresta `local` eleva saturação comparada à mesma aresta promovida para `brt`.
  - Validar fôlego evolutivo: em 35 épocas no preset `homeostatic`, a população continua crescendo após a época 20, `map_occupancy` permanece abaixo de `0.98` por pelo menos 25 épocas, `far_max` cresce em células servidas por `brt`/`metro` acima de células apenas `local`, e `mean_service_quality` varia sem travamento artificial em `1.0`.
  - Validar diagnóstico de lotação: com `default_far_max` artificialmente baixo, `unmet_demand > 0` e `map_occupancy` próximo de `1.0` são registrados corretamente em `EpochMetrics`.
  - Validar testes A/B de Lösch: `k3_only` gera apenas `subcenter_kind == "k3"`, `k4_corridor` gera `subcenter_kind == "k4"`, e `losch_hybrid` permite coexistência e eventos `subcenter_k3`/`subcenter_k4` determinísticos.
  - Validar que `homeostatic` continua superando `rigid_radial` em `mean_impedance` e `mean_service_quality` (em `hex_666` e `oct_488`), que o determinismo multi-época e a pureza de `step_epoch` permanecem intactos, e que `POST /api/reset` e `POST /api/preset` aceitam `nucleation_mode` (e rejeitam valor inválido com `422`).

## 3. Instruções de Implementação
1. Atualizar primeiro `src/sim_urbano/core/config.py` e `src/sim_urbano/core/models.py`, preservando todos os defaults retrocompatíveis dos campos existentes.
2. Atualizar `src/sim_urbano/rules/demand.py`, `routing.py`, `services.py`, `homeostasis.py` e `pipeline.py`, mantendo ordenação explícita por `id` em todo desempate para determinismo absoluto.
3. Atualizar `src/sim_urbano/api/app.py` apenas para aceitar e repassar `nucleation_mode` em `ResetRequest` e `PresetRequest`.
4. Expandir `tests/test_routing.py`, `tests/test_homeostasis.py` e `tests/test_api.py` com os cenários listados acima e executar `pytest` completo (incluindo o teste AST de desacoplamento entre `core/`/`rules/` e `api/`).

## 4. Restrições Invioláveis
- Respeitar estritamente as regras de `AGENTS.md` e `docs/ARCHITECTURE.md` (v1.1).
- **Não** alterar arquivos em `web/` nesta tarefa (reservado integralmente para a `TASK-005`).
- Manter `core/` e `rules/` 100% livres de imports de `fastapi`, `uvicorn` ou `sim_urbano.api`.
- Não quebrar nenhum teste existente da v1 (`test_generator.py`, `test_routing.py`, `test_homeostasis.py`, `test_api.py`).
- Executar a Agent Skill `/start-task` antes de iniciar a alteração de código.
- Executar a Agent Skill `/finish-task` e atualizar o `STATE.md` ao concluir.

## 5. Critérios de Aceite
- [x] Motor sustenta dinâmica ativa por 30–50+ épocas sem platô falso por lotação silenciosa, com `map_occupancy` e `unmet_demand` reportados em toda época.
- [x] Verticalização progressiva atrelada a `brt`/`metro`/`subcenter` comprovada em teste automatizado.
- [x] Modos `k3_only`, `k4_corridor` e `losch_hybrid` validados via testes A/B determinísticos, com `through_flow`, atrito local/expresso e emissão estruturada de `SimulationEvent`.
- [x] Toda a suíte `pytest` passa sem falhas ou regressões e `STATE.md` está atualizado.
