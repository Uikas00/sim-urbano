# ARCHITECTURE.md — Simulador Urbano Procedural Homeostático (v1.1)

## 1. Visão Geral do Produto
Protótipo de simulador macro-urbano procedural projetado para experimentar regras de crescimento adaptativo (homeostase urbana) sobre grafos espaciais duais. Em vez de um plano diretor estático, o sistema testa como regras locais de retroalimentação (freio de densidade estilo Japão, upgrade modal com latência, nucleação de subcentros, separação de passageiros vs. carga e buffers de poluição) respondem ao crescimento populacional superlinear ($N^{1,15}$) em um território com restrições geográficas fixas.

## 2. Stack Tecnológico (Abordagem Híbrida Leve)
- **Linguagem do Motor:** Python 3.11+
- **Computação Espacial & Grafos:** `numpy`, `scipy` (`scipy.spatial.Voronoi`), `networkx` (grafo dual de Delaunay e roteamento Dijkstra)
- **Modelagem & Contratos de Estado:** `pydantic` v2 (estado tipado, validável e serializável em JSON)
- **Camada de API / Ponte Local:** `FastAPI` + `Uvicorn` (REST para controle de simulação e entrega de snapshots JSON; serve arquivos estáticos do frontend)
- **Camada Visual (Frontend):** HTML5 + CSS3 + Vanilla JavaScript (ES Modules) + Canvas 2D nativo — **sem Node.js, sem bundler e sem framework SPA**
- **Qualidade & Testes:** `pytest` (testes determinísticos de topologia, roteamento e regras homeostáticas)

## 3. Princípios e Restrições Técnicas Invioláveis
1. **Desacoplamento Estrito (Headless-First):** O motor (`core/` e `rules/`) não pode importar nada de `api/` nem conhecer detalhes de renderização. Deve rodar isoladamente via Python/CLI para experimentos em lote e testes automatizados.
2. **Estado Puro e Determinístico:** Toda a simulação reside em um objeto serializável `WorldState`. Qualquer aleatoriedade deve usar gerador com semente fixa (`seed` explícita em `SimConfig`), garantindo reprodutibilidade exata entre rodadas.
3. **Pipeline de Regras Plugáveis:** Cada mecanismo urbano (demanda, roteamento de passageiros, roteamento de carga, serviços e regras homeostáticas) é uma função pura e isolada no pipeline de época, ativável/desativável via flags em `SimConfig` para testes A/B (ex.: preset *Radial Rígido* vs. *Homeostático*).
4. **Fidelidade da v1 (Escopo Controlado):**
   - Malha de 30 a 60 macro-células (`6.6.6` hexagonal ou `4.8.8` octógonos + praças).
   - Topografia simplificada com **1 rio** (custo multiplicado de travessia/ponte) e **2 âncoras fixas** (1 polo extrativista/industrial e 1 porto).
   - **2 camadas de fluxo** no grafo de Delaunay: Passageiros (`Local` → `BRT` → `Metrô`) e Carga Pesada (`Caminhão` → `Ferrovia Isolada`, com peso viário $2{,}5\times$).
   - **Latência explícita de obras:** Upgrades de aresta entram em fila de construção por $k$ épocas antes de liberar nova capacidade.
5. **Frontend "Burro":** O JavaScript no Canvas apenas envia comandos (`reset`, `step`, `toggle_edge`, `set_preset`) e renderiza o snapshot JSON retornado pelo backend, consumindo limiares de `SimConfig`, telemetria de ocupação (`total_capacity`, `map_occupancy`, `unmet_demand`) e `SimulationEvent` para legendas dinâmicas e feed de eventos. Nenhuma regra urbana pode ser duplicada no frontend.
6. **Evolução Calibrada e Nucleação Híbrida de Lösch (v1.1):** O motor sustenta dinâmica de 30–50+ épocas com verticalização progressiva de `far_max` atrelada a `brt`/`metro`/`subcenter`, rastreamento de fluxo de passagem (`cell.through_flow`) e nucleação configurável via `nucleation_mode` (`k3_only`, `k4_corridor`, `losch_hybrid`) distinguindo subcentros por isolamento ($K=3$) e de corredor/TOD ($K=4$).

## 4. Divisão de Módulos do Sistema
```text
.
├── pyproject.toml                  # Dependências, metadata e configuração do pytest
├── src/
│   └── sim_urbano/
│       ├── __init__.py
│       ├── core/
│       │   ├── config.py           # SimConfig e presets (homeostatic, rigid_radial, japan_far_only)
│       │   ├── models.py           # Modelos Pydantic: Cell, Edge, ConstructionOrder, EpochMetrics, SimulationEvent, WorldState
│       │   └── generator.py        # Gerador determinístico de malha (6.6.6 / 4.8.8), rio e âncoras fixas
│       ├── rules/
│       │   ├── demand.py           # Crescimento superlinear (N^1.15) e alocação de população/atividade
│       │   ├── routing.py          # Roteamento Dijkstra para Passageiros e Carga + cálculo de saturação
│       │   ├── services.py         # Impedância de serviços básicos e degradação por congestionamento
│       │   ├── homeostasis.py      # Freio FAR, fila de obras com latência, nucleação de subcentros e buffer
│       │   └── pipeline.py         # Orquestrador do ciclo `step_epoch(state, config)`
│       └── api/
│           └── app.py              # FastAPI: endpoints de controle + static serving de `web/`
├── web/
│   ├── index.html                  # Layout minimalista (Canvas + controles + mini-gráfico de impedância)
│   ├── styles.css                  # Estilização limpa sem dependências externas
│   └── app.js                      # Cliente HTTP + renderizador Canvas 2D com 3 lentes visuais
└── tests/
    ├── test_generator.py           # Determinismo, conectividade, rio e âncoras
    ├── test_routing.py             # Fluxos de passageiros/carga, peso 2.5x e corte de aresta
    ├── test_homeostasis.py         # Freio FAR, latência de obra, nucleação e estabilidade de impedância
    └── test_api.py                 # Contrato JSON dos endpoints FastAPI
```

## 5. Fluxo de Dados por Época (`step_epoch`)
1. `advance_construction`: decrementa o tempo restante na fila de obras e efetiva upgrades concluídos.
2. `inject_demand`: calcula demanda total superlinear e aloca crescimento respeitando `far_max`, buffer de poluição e utilidade local.
3. `route_flows`: executa atribuição de passageiros (residência → empregos) e carga (recurso → indústria → comércio/porto) no grafo de Delaunay, atualizando saturação $\rho_{ij}$ e impedância $I_i$.
4. `evaluate_services`: atualiza qualidade de serviço local/regional baseada em $I_i$.
5. `apply_homeostasis`: dispara freio de FAR, enfileira upgrades de aresta (passageiros ou ferrovia de carga) e executa nucleação de subcentros conforme flags ativas em `SimConfig`.
6. `record_metrics`: anexa `EpochMetrics` ao histórico e retorna o novo `WorldState`.

## 6. Non-Goals (Fora de Escopo na v1)
- Subdivisão micro interna das células (Campos Tensoriais, Fused Grid, ruas locais 2D/3D ou lotes individuais).
- Microsimulação de veículos agente-a-agente (car-following, semáforos ou integração com SUMO).
- Relevo contínuo por mapas raster/DEM ou Voronoi geodésico (reservado para v2).
- Banco de dados relacional, autenticação, multiusuário ou deploy em nuvem.
- Build pipelines JavaScript (React, Vue, Vite, TypeScript transpilation ou npm).
