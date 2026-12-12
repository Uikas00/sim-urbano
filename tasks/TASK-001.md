# TASK-001: Scaffolding do Projeto, Contratos de Estado e Gerador Espacial Determinístico

## 1. Contexto & Motivação
Esta é a tarefa fundacional do Simulador Urbano Procedural Homeostático (v1), conforme definido em `docs/ARCHITECTURE.md`. Antes de implementar roteamento, regras homeostáticas ou interface web, precisamos estabelecer a estrutura do pacote Python, os modelos de dados tipados (`WorldState`) e o gerador espacial determinístico capaz de produzir malhas `6.6.6` (hexagonal) e `4.8.8` (octógonos + praças) com 1 rio e 2 âncoras geográficas fixas.

## 2. Escopo & Requisitos
- [ ] Configurar o projeto Python com `pyproject.toml` (Python 3.11+, `numpy`, `scipy`, `networkx`, `pydantic`, `fastapi`, `uvicorn`, `pytest` como dependência de desenvolvimento) usando layout `src/sim_urbano/`.
- [ ] Implementar `src/sim_urbano/core/config.py` com `SimConfig` (Pydantic) contendo `seed`, `geometry_mode` (`"hex_666"` | `"oct_488"`), `target_cells` (padrão 36–48), expoente superlinear (`1.15`), pesos de carga (`2.5`), latência de obras (`3`), limiares homeostáticos, flags booleanas para ligar/desligar cada regra e pelo menos dois presets nomeados (`homeostatic` e `rigid_radial`).
- [ ] Implementar `src/sim_urbano/core/models.py` com os modelos Pydantic serializáveis em JSON: `Cell`, `Edge`, `ConstructionOrder`, `EpochMetrics` e `WorldState`.
  - `Cell` deve conter: `id`, `polygon` (lista de vértices `[x, y]`), `centroid`, `cell_kind` (`"macro"` | `"plaza"`), `role` (`"rural"` | `"residential"` | `"subcenter"` | `"center"` | `"resource"` | `"industrial"` | `"port"` | `"buffer"` | `"plaza_service"`), `population`, `jobs`, `pollution`, `impedance`, `service_quality`, `far_max`, `brake_active` e `is_anchor`.
  - `Edge` deve conter: `id`, `source`, `target`, `length`, `crosses_river`, `cost_multiplier`, `passenger_modal` (`"local"` | `"brt"` | `"metro"`), `freight_modal` (`"road"` | `"rail"`), `passenger_capacity`, `freight_capacity`, `passenger_flow`, `freight_flow`, `saturation`, `saturated_streak` e `active` (booleano para permitir teste de corte de aresta).
- [ ] Implementar `src/sim_urbano/core/generator.py` com função `generate_world(config: SimConfig) -> WorldState`:
  - Suportar os dois modos de tesselação (`hex_666` e `oct_488`), gerando polígonos válidos e o grafo de adjacência (arestas da rede dual de Delaunay/vizinhança).
  - Inserir uma linha de **rio** cortando o território e marcar automaticamente `crosses_river=True` e `cost_multiplier=3.0` nas arestas que o atravessam.
  - Posicionar determinísticamente: 1 centro urbano inicial, 1 âncora fixa de `resource` (borda norte), 1 célula `industrial` adjacente e 1 âncora fixa de `port` (borda sul/margem do rio).
  - Garantir que o grafo inicial seja 100% conexo.
- [ ] Criar suíte de testes unitários em `tests/test_generator.py`.

## 3. Instruções de Implementação
1. Criar `pyproject.toml` e a estrutura de diretórios `src/sim_urbano/core/` e `tests/` respeitando exatamente o mapa de módulos em `docs/ARCHITECTURE.md`.
2. Implementar `config.py` e `models.py` garantindo serialização limpa via `model_dump()` / `model_dump_json()` sem objetos não serializáveis (ex.: não armazenar instâncias `networkx.Graph` diretamente dentro do `WorldState`).
3. Implementar `generator.py` usando exclusivamente `numpy.random.default_rng(config.seed)` para qualquer escolha estocástica, garantindo determinismo absoluto.
   - Para `hex_666`, gerar grade hexagonal regular (ou Voronoi relaxado convergente) com polígonos fechados e arestas ligando centroides de células vizinhas.
   - Para `oct_488`, gerar tesselação quadrada truncada composta por octógonos (`cell_kind="macro"`) e quadrados intermediários (`cell_kind="plaza"`, `role="plaza_service"`), conectando cada praça aos 4 octógonos adjacentes e mantendo conectividade plena.
4. Criar `tests/test_generator.py` validando:
   - Determinismo: duas chamadas com a mesma `seed` produzem `model_dump_json()` idêntico.
   - Ambos os modos (`hex_666` e `oct_488`) geram polígonos válidos, grafo 100% conexo (verificado via `networkx.is_connected`), presença de arestas com `crosses_river=True` e `cost_multiplier == 3.0`, e exatamente 1 `center`, 1 `resource` (`is_anchor=True`) e 1 `port` (`is_anchor=True`).
   - No modo `oct_488`, confirmar a existência de células `plaza` além das `macro`.
5. Executar `pytest` e garantir 100% de aprovação.

## 4. Restrições Invioláveis
- Respeitar estritamente as regras de `AGENTS.md` e as diretrizes de `docs/ARCHITECTURE.md`.
- **Não** implementar ainda o motor de roteamento, regras homeostáticas, API FastAPI ou arquivos em `web/` (ficarão para `TASK-002` e `TASK-003`).
- Não introduzir dependências fora da lista definida em `docs/ARCHITECTURE.md`.
- Executar a Agent Skill `/start-task` antes de iniciar a alteração de código.
- Executar a Agent Skill `/finish-task` e atualizar o `STATE.md` ao concluir.

## 5. Critérios de Aceite
- [ ] Código funcional e sem regressões.
- [ ] Testes em `tests/test_generator.py` passando com sucesso via `pytest`.
- [ ] `WorldState` serializa e desserializa em JSON sem perda de dados.
- [ ] `STATE.md` devidamente atualizado.
