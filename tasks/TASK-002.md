# TASK-002: Motor de Regras Urbanas, Roteamento Dual e Pipeline Homeostático (`rules/`)

## 1. Contexto & Motivação
Com a camada fundacional (`core/`) concluída e validada na `TASK-001`, o próximo passo previsto em `docs/ARCHITECTURE.md` e `STATE.md` é construir o motor headless completo em `src/sim_urbano/rules/`. Este módulo implementa o crescimento superlinear ($N^{1,15}$), o roteamento dual em grafos de Delaunay (passageiros vs. carga pesada com peso viário $2{,}5\times$), o cálculo de impedância de serviços e as regras plugáveis de homeostase urbana (freio FAR, fila de obras com latência, nucleação de subcentros, separação ferroviária de carga e buffer de poluição), permitindo comparar objetivamente os presets `homeostatic`, `rigid_radial` e `japan_far_only`.

## 2. Escopo & Requisitos
- [x] Implementar `src/sim_urbano/rules/demand.py` com `inject_demand(state: WorldState, config: SimConfig) -> WorldState`:
  - Calcular o incremento populacional e econômico da época sob demanda superlinear baseada em `config.superlinear_exponent` ($1{,}15$).
  - Alocar população nas células `macro` elegíveis (`rural`, `residential`, `center`, `subcenter`), respeitando a capacidade derivada de `cell.far_max` (`cell_pop_cap = cell.far_max * 50.0`), evitando células `plaza`, âncoras (`resource`, `port`), `industrial` e `buffer`.
  - Promover automaticamente células `rural` para `residential` assim que receberem população significativa.
  - Escalar gradualmente empregos no `center`, `subcenter` (se houver) e atividade `industrial`/`resource`/`port` de forma coerente com a população total, atualizando `pollution` nas células industriais.
- [x] Implementar `src/sim_urbano/rules/routing.py` com `route_flows(state: WorldState, config: SimConfig) -> WorldState`:
  - Construir o grafo `networkx.Graph` apenas com arestas onde `edge.active == True`, suportando testes de corte/falha de aresta sem lançar exceções não tratadas (`nx.NetworkXNoPath` deve aplicar penalidade alta de impedância, ex.: `5.0`, sem quebrar a simulação).
  - **Camada de Passageiros:** Rotear deslocamentos de cada célula com `population > 0` até polos de emprego (`jobs > 0`) usando modelo gravitacional simples (atratividade proporcional a `jobs / (travel_cost ** 2)` com caminhos mínimos via Dijkstra ponderados por `length * cost_multiplier` e fator modal `local=1.0`, `brt=0.7`, `metro=0.45`). Acumular `edge.passenger_flow`.
  - **Camada de Carga Pesada:** Rotear a cadeia produtiva mínima (`resource -> industrial -> center/subcenter/port`) em Dijkstra ponderado por custo e modal de carga (`road=1.0`, `rail=0.45`). Acumular `edge.freight_flow`.
  - **Saturação e Peso Viário ($2{,}5\times$):**
    - Se `edge.freight_modal == "road"`, a carga compartilha a pista de passageiros com multiplicador `config.freight_road_weight` ($2{,}5\times$): `passenger_sat = (passenger_flow + freight_flow * freight_road_weight) / passenger_capacity` e `freight_sat = freight_flow / freight_capacity`; `edge.saturation = max(passenger_sat, freight_sat)`.
    - Se `edge.freight_modal == "rail"`, a carga é segregada em ferrovia isolada e **não** penaliza a saturação de passageiros: `passenger_sat = passenger_flow / passenger_capacity`, `freight_sat = freight_flow / freight_capacity`, `edge.saturation = max(passenger_sat, freight_sat)`.
  - Atualizar `edge.saturated_streak` (incrementa se `edge.saturation >= config.saturation_upgrade_threshold`, senão zera) e calcular a impedância normalizada `cell.impedance` combinando custo médio de viagem e penalidade não linear de congestionamento nas arestas percorridas (em escala compatível com os limiares `1.5` e `1.8` de `SimConfig`).
- [x] Implementar `src/sim_urbano/rules/services.py` com `evaluate_services(state: WorldState, config: SimConfig) -> WorldState`:
  - Calcular `cell.service_quality` no intervalo `[0.0, 1.0]` como função decrescente da impedância local (`cell.impedance`) e da saturação das arestas incidentes (capturando degradação em cascata sob congestionamento).
  - Aplicar bônus de proximidade para células `macro` adjacentes a `plaza` (`role="plaza_service"` no modo `oct_488`) ou a `center`/`subcenter`.
- [x] Implementar `src/sim_urbano/rules/homeostasis.py` com `advance_construction(state: WorldState, config: SimConfig) -> WorldState` e `apply_homeostasis(state: WorldState, config: SimConfig) -> WorldState`:
  - `advance_construction`: decrementar `remaining_epochs` de cada `ConstructionOrder` na `construction_queue`; ao atingir `0`, efetivar o upgrade na aresta alvo (`local -> brt` com `2.4x` da capacidade base, `brt -> metro` com `5.2x` da capacidade base, ou `road -> rail` com `3.5x` da capacidade base de carga), zerar `saturated_streak` e remover a ordem concluída.
  - `apply_homeostasis` (controlado individualmente pelas 5 flags de `SimConfig`):
    1. `enable_far_brake`: se `cell.impedance >= config.far_brake_impedance_threshold` (ou saturação média adjacente alta), ativar `cell.brake_active = True` e reduzir `cell.far_max` para `config.brake_far_max`; caso contrário (com histerese simples), liberar `brake_active = False` e restaurar `default_far_max` (ou elevar `far_max` junto a nós conectados a `brt`/`metro`).
    2. `enable_modal_upgrade`: se aresta ativa tiver `saturated_streak >= config.saturation_streak_required`, `passenger_modal != "metro"` e não possuir ordem pendente para `layer="passenger"`, enfileirar `ConstructionOrder` com `remaining_epochs = config.construction_latency`.
    3. `enable_freight_separation`: se aresta ativa tiver fluxo de carga relevante, `saturated_streak >= config.saturation_streak_required`, `freight_modal == "road"` e não possuir ordem pendente para `layer="freight"`, enfileirar `ConstructionOrder(layer="freight", target_modal="rail", remaining_epochs=config.construction_latency)`.
    4. `enable_subcenter_nucleation`: se célula `residential` atingir `cell.impedance >= config.subcenter_nucleation_impedance` e densidade relevante (sem ser vizinha imediata de outro `center`/`subcenter` ou `industrial`), promover para `role="subcenter"` e injetar oferta local de `jobs`.
    5. `enable_pollution_buffer`: se célula `industrial` atingir `pollution >= config.pollution_buffer_threshold`, marcar células adjacentes não-âncora (`rural` ou baixa densidade) como `role="buffer"` (impedindo adensamento residencial colado à poluição e absorvendo empregos leves de escritório).
- [x] Implementar `src/sim_urbano/rules/pipeline.py` com `step_epoch(state: WorldState, config: SimConfig | None = None) -> WorldState` e `run_simulation(state: WorldState, epochs: int, config: SimConfig | None = None) -> WorldState`:
  - Operar sobre `state.model_copy(deep=True)` para manter pureza funcional (não mutar o objeto de entrada).
  - Executar exatamente a ordem documentada em `docs/ARCHITECTURE.md`: `advance_construction` -> `inject_demand` -> `route_flows` -> `evaluate_services` -> `apply_homeostasis` -> `record_metrics`, incrementando `state.epoch` e anexando `EpochMetrics` em `state.history`.
- [x] Exportar as funções principais em `src/sim_urbano/rules/__init__.py`.
- [x] Criar as suítes de testes `tests/test_routing.py` e `tests/test_homeostasis.py`.

## 3. Instruções de Implementação
1. Criar o pacote `src/sim_urbano/rules/` com `__init__.py`, `demand.py`, `routing.py`, `services.py`, `homeostasis.py` e `pipeline.py` seguindo rigorosamente o layout de `docs/ARCHITECTURE.md`.
2. Garantir determinismo absoluto em todas as funções de `rules/`: qualquer desempate ou escolha ordenada deve usar ordenação explícita por `id` (nunca depender de ordem arbitrária de `set`), e qualquer componente estocástico (se usado) deve derivar determinísticamente de `config.seed + state.epoch`.
3. Garantir que nenhum módulo em `rules/` ou `core/` importe `fastapi`, `uvicorn` ou qualquer dependência de API/UI.
4. Criar `tests/test_routing.py` validando:
   - Fluxos de passageiros e carga são preenchidos após `route_flows` e respeitam `cost_multiplier` do rio.
   - Efeito do peso viário $2{,}5\times$: com `freight_modal="road"`, o mesmo fluxo de carga gera saturação superior à de `freight_modal="rail"`.
   - Teste de resiliência/corte de aresta: desativar uma aresta (`active=False`) redistribui o fluxo sem lançar exceções; desativar todas as arestas de uma célula produz penalidade de impedância graciosa sem crash.
5. Criar `tests/test_homeostasis.py` validando:
   - Determinismo multi-época: duas execuções de 15 épocas com a mesma `seed` produzem `WorldState.model_dump_json()` idêntico.
   - Pureza de `step_epoch`: o objeto `WorldState` passado como entrada não é modificado *in-place*.
   - Latência de obras: ao enfileirar um upgrade com `construction_latency=3`, a capacidade da aresta **não** muda antes de 3 épocas e **muda** exatamente ao concluir a contagem.
   - Ativação individual das regras: freio FAR (`brake_active`), nucleação de subcentro (`subcenter_count > 0`), separação ferroviária (`freight_modal == "rail"`) e criação de `buffer` de poluição funcionam quando habilitados e ficam inertes no preset `rigid_radial`.
   - Teste A/B comparativo (20 épocas, mesma `seed`): o preset `homeostatic` apresenta menor `mean_impedance` e maior `mean_service_quality` final do que o preset `rigid_radial`, tanto em `hex_666` quanto em `oct_488`.
6. Executar `pytest` completo (incluindo `tests/test_generator.py`) e validar zero falhas ou regressões.

## 4. Restrições Invioláveis
- Respeitar estritamente as regras de `AGENTS.md` e as diretrizes de `docs/ARCHITECTURE.md`.
- **Não** implementar ainda a camada `src/sim_urbano/api/app.py` nem os arquivos de `web/` (reservados para `TASK-003`).
- Não alterar assinaturas ou contratos públicos de `core/` de forma incompatível com os testes de `TASK-001` (se algum campo auxiliar opcional for estritamente necessário em `SimConfig`, manter valor default retrocompatível).
- Executar a Agent Skill `/start-task` antes de iniciar a alteração de código.
- Executar a Agent Skill `/finish-task` e atualizar o `STATE.md` ao concluir.

## 5. Critérios de Aceite
- [x] Pipeline completo `step_epoch` e `run_simulation` funcional em modo 100% headless.
- [x] Todos os testes (`test_generator.py`, `test_routing.py`, `test_homeostasis.py`) passando com sucesso via `pytest`.
- [x] Comparação A/B (`homeostatic` vs. `rigid_radial`) comprovada em teste automatizado.
- [x] `STATE.md` devidamente atualizado.
