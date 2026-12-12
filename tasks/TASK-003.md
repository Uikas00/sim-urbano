# TASK-003: Camada FastAPI (`api/`) e Frontend Estático Canvas 2D (`web/`)

## 1. Contexto & Motivação
Com o motor headless (`core/` e `rules/`) concluído e validado nas `TASK-001` e `TASK-002`, falta entregar a ponte REST local (`src/sim_urbano/api/app.py`) e a interface visual interativa (`web/`) previstas em `docs/ARCHITECTURE.md` e na ADR-001. Esta tarefa fecha o escopo da v1 permitindo executar experimentos visuais em tempo real entre os presets (`homeostatic`, `rigid_radial`, `japan_far_only`), inspecionar as 3 lentes urbanas no Canvas 2D, cortar arestas interativamente para testes de resiliência e acompanhar a curva de impedância por época — mantendo o frontend estritamente "burro" e sem dependências de build JavaScript.

## 2. Escopo & Requisitos
- [x] Implementar a camada de API em `src/sim_urbano/api/__init__.py` e `src/sim_urbano/api/app.py` usando `FastAPI`:
  - Expor uma fábrica `create_app() -> FastAPI` (para isolamento determinístico nos testes) e uma instância padrão `app = create_app()` pronta para `uvicorn sim_urbano.api.app:app`.
  - Manter o estado da sessão em memória (`WorldState` inicializado com preset padrão `homeostatic` e `seed=42`), delegando toda a lógica de domínio exclusivamente para `core/` e `rules/`.
  - Disponibilizar os contratos REST abaixo retornando o snapshot serializado de `WorldState` (JSON Pydantic):
    - `GET /api/state`: retorna o `WorldState` atual.
    - `POST /api/step`: aceita payload opcional `{"steps": int}` (default `1`, validado em `1 <= steps <= 50`), executa `step_epoch`/`run_simulation` e retorna o novo `WorldState`.
    - `POST /api/reset`: aceita parâmetros opcionais de configuração (`preset`, `seed`, `geometry_mode`, `target_cells` e flags individuais de `SimConfig`), recria o mundo via `generate_world` e retorna o `WorldState` em `epoch == 0`.
    - `POST /api/preset`: aceita `{"preset": "homeostatic" | "rigid_radial" | "japan_far_only", "seed": int | null, "geometry_mode": "hex_666" | "oct_488" | null}` (rejeitando preset inválido com HTTP `422`), aplica `get_preset_config` preservando `seed`/`geometry_mode` atuais quando omitidos, gera novo mundo e retorna o `WorldState`.
    - `POST /api/edges/{edge_id}/toggle`: inverte `edge.active` na aresta especificada (retornando HTTP `404` se `edge_id` não existir). Ao desativar uma aresta, zerar `passenger_flow`, `freight_flow`, `saturation` e `saturated_streak` dessa aresta para feedback visual imediato sem alterar `epoch` ou `history`.
  - Servir os arquivos estáticos de `web/` (`GET /` entregando `web/index.html` e montagem dos assets estáticos `styles.css` e `app.js` resolvidos por caminho relativo ao repositório, independentemente do diretório atual de trabalho).
- [x] Implementar o frontend estático minimalista em `web/index.html`, `web/styles.css` e `web/app.js` (HTML5 + CSS3 + Vanilla JS ES Modules + Canvas 2D nativo):
  - **Zero lógica urbana no cliente:** o JS apenas dispara chamadas `fetch` para `/api/*` e renderiza o snapshot `WorldState` retornado.
  - **Canvas 2D Principal:**
    - Renderizar polígonos das células (ajustando automaticamente escala/enquadramento a partir de `state.bounds`), traçado do rio (conforme contrato real de `WorldState`/`Cell`/`Edge` em `core/models.py`) e arestas do grafo dual.
    - Diferenciar visualmente tipos modais de passageiros (`local`, `brt`, `metro`), separação ferroviária de carga (`rail` vs. `road`), obras em andamento (`construction_queue`), travessias de rio (`crosses_river`) e arestas cortadas (`active === false`, em traço tracejado/vermelho).
    - Suportar clique diretamente sobre uma aresta no Canvas (hit-test por distância ponto-segmento) para acionar `POST /api/edges/{edge_id}/toggle`.
    - Suportar inspeção (clique ou hover em célula/aresta) exibindo um cartão compacto com os campos reais do snapshot (`id`, `role`, `population`, `jobs`, `far_max`, `brake_active`, `impedance`, `service_quality`, `pollution` ou `passenger_modal`, `freight_modal`, `saturation`, `passenger_flow`, `freight_flow`).
  - **3 Lentes Visuais selecionáveis:**
    1. **Uso do Solo & Homeostase:** preenchimento por `cell.role` (`center`, `subcenter`, `residential`, `rural`, `industrial`, `resource`, `port`, `buffer`, `plaza_service`), marcador de `brake_active` e destaque de âncoras/subcentros.
    2. **Fluxos & Saturação:** destaque das arestas por cor/espessura conforme `edge.saturation`, evidenciando upgrades `brt`/`metro`, segregação `rail` e ordens ativas em `construction_queue`.
    3. **Impedância & Serviços:** mapa de calor nas células baseado em `cell.impedance` (com indicador de `service_quality`), evidenciando colapso vs. estabilidade.
  - **Painel de Controles & Mini-Gráfico:**
    - Seletor de preset (`homeostatic`, `rigid_radial`, `japan_far_only`), seletor de geometria (`hex_666`, `oct_488`), input numérico de `seed`, checkboxes das 5 flags homeostáticas de `SimConfig` e botões `Step (+1)`, `Step (+5)`, `Play / Pause` (temporizador leve chamando `/api/step`) e `Reset`.
    - KPIs da época atual (`epoch`, `total_population`, `mean_impedance`, `mean_service_quality`, `max_saturation`, `subcenter_count`, `active_construction_orders`, `brake_active_cells`).
    - Mini-gráfico em Canvas 2D nativo plotando `mean_impedance` (e série secundária de `mean_service_quality`) ao longo de `state.history`, com legenda simples.
- [x] Implementar a suíte de testes `tests/test_api.py` usando `fastapi.testclient.TestClient`:
  - Validar `GET /` (HTML `200`) e entrega dos assets estáticos (`styles.css`, `app.js`).
  - Validar contratos JSON e códigos HTTP de `GET /api/state`, `POST /api/step` (1 passo, N passos e erro `422` para `steps <= 0`), `POST /api/reset` (mudança de `seed`, `geometry_mode` e flags), `POST /api/preset` (presets válidos e erro `422` para inválido) e `POST /api/edges/{edge_id}/toggle` (alternância de `active` e `404` para ID inexistente).
  - Validar determinismo ponta a ponta pela API (dois resets com mesma `seed`/preset seguidos de 5 passos produzem payloads idênticos).

## 3. Instruções de Implementação
1. Inspecionar `src/sim_urbano/core/models.py`, `src/sim_urbano/core/config.py` e `pyproject.toml` para alinhar exatamente os nomes dos campos serializados no JSON (ex.: vértices do polígono, geometria do rio, nomes das flags) e verificar se `httpx` está instalado para o `TestClient` (adicionar `httpx` às dependências de desenvolvimento em `pyproject.toml` se necessário).
2. Criar `src/sim_urbano/api/__init__.py` e `src/sim_urbano/api/app.py` com modelos Pydantic dedicados para os payloads de request (`StepRequest`, `ResetRequest`, `PresetRequest`), gerenciamento de estado em memória encapsulado na fábrica `create_app()` e serving estático de `web/`.
3. Criar `web/index.html`, `web/styles.css` e `web/app.js` sem nenhuma dependência externa (sem CDN, sem npm, sem bundler). Garantir responsividade limpa em telas desktop, legendas claras para cada uma das 3 lentes e proteção contra cliques concorrentes durante `Play`/requisições em voo.
4. Criar `tests/test_api.py` cobrindo todos os endpoints, validações de erro, determinismo e serving estático.
5. Executar a suíte completa `pytest` (`test_generator.py`, `test_routing.py`, `test_homeostasis.py`, `test_api.py`) e realizar um smoke test de inicialização da aplicação FastAPI para garantir zero regressões.

## 4. Restrições Invioláveis
- Respeitar estritamente as regras de `AGENTS.md` e as diretrizes de `docs/ARCHITECTURE.md`.
- **Zero duplicação de regras no frontend ou na API:** não recalcular demanda, Dijkstra, saturação, impedância ou regras homeostáticas em `web/app.js` ou `api/app.py`.
- **Sem toolchain JS:** proibido introduzir `package.json`, Node.js, bundler, framework SPA ou bibliotecas externas via CDN.
- **Preservar o motor headless:** não alterar `core/` nem `rules/` para importar ou depender de `api/`.
- Executar a Agent Skill `/start-task` antes de iniciar a alteração de código.
- Executar a Agent Skill `/finish-task` e atualizar o `STATE.md` ao concluir.

## 5. Critérios de Aceite
- [x] Aplicação sobe localmente via `uvicorn sim_urbano.api.app:app` servindo a interface funcional em `http://127.0.0.1:8000/`.
- [x] Todos os comandos (`reset`, `step`, `toggle_edge`, `set_preset`), as 3 lentes visuais e o mini-gráfico de impedância funcionam corretamente sobre os snapshots JSON da API.
- [x] Toda a suíte `pytest` (incluindo `tests/test_api.py` e o teste de desacoplamento em `tests/test_homeostasis.py`) passa sem falhas ou regressões.
- [x] `STATE.md` devidamente atualizado refletindo a conclusão da `TASK-003`.
