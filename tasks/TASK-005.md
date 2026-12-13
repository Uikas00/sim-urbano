# TASK-005: Linguagem Visual, Legendas Dinâmicas e Observabilidade no Frontend (`web/`)

## 1. Contexto & Motivação
Com os novos contratos de telemetria (`map_occupancy`, `unmet_demand`, `SimulationEvent`), verticalização progressiva e nucleação híbrida de Lösch ($K=3$ + $K=4$) entregues pela `TASK-004`, a camada visual em `web/` precisa traduzir esses sinais de forma imediata para o usuário. Esta tarefa implementa legendas dinâmicas sensíveis à lente ativa, diferenciação visual entre subcentros $K=3$ e $K=4$, gráfico temporal enriquecido com ocupação e marcadores de eventos estruturais, inspetor traduzido em português e mini-feed da época — preservando rigorosamente o princípio de frontend "burro" e sem toolchain JavaScript definido em `docs/ARCHITECTURE.md`.

## 2. Escopo & Requisitos
- [x] **Controles e KPIs Atualizados (`web/index.html`, `web/app.js`, `web/styles.css`):**
  - Adicionar seletor de **Modo de Nucleação** (`losch_hybrid`, `k3_only`, `k4_corridor`) no painel de controles, sincronizado a partir de `state.config.nucleation_mode` e enviado em `/api/reset` e `/api/preset`.
  - Adicionar nos KPIs da época:
    - **Ocupação do Mapa** (`(map_occupancy * 100).toFixed(1)%`, usando o último `EpochMetrics` ou fallback seguro em época 0).
    - **Demanda Reprimida** (`unmet_demand.toFixed(1)`), destacando visualmente o card em alerta (âmbar/vermelho) sempre que `unmet_demand > 0`.
    - **Subcentros** exibindo total e quebra explícita (`K3 / K4`) a partir de `k3_subcenter_count` e `k4_subcenter_count`.
- [x] **Diferenciação Visual no Canvas 2D (`web/app.js`):**
  - Diferenciar visualmente no mapa:
    - **Centro (`C`)**, **Subcentro K3 (`K3` — isolamento/bolsão)** e **Subcentro K4 (`K4` — corredor/TOD)** por cor/borda e rótulo claro.
    - **Freio FAR ativo (`cell.brake_active === true`):** marcador visual inequívoco (ex.: anel duplo/tracejado âmbar ou ícone de bloqueio visível tanto na lente de Uso do Solo quanto na de Impedância).
    - **Arestas:** estilos distintos e legíveis para `local`, `brt`, `metro`, `freight_modal === "rail"` (linha paralela tracejada), `crosses_river` (ponte), `active === false` (via cortada) e badge circular de obra em andamento mostrando `remaining_epochs`.
- [x] **Legenda Dinâmica Sensível à Lente Ativa (`web/app.js`, `web/styles.css`):**
  - Renderizar exclusivamente os símbolos e escalas relevantes para a lente selecionada, consumindo os limiares diretamente de `state.config` (zero constantes mágicas duplicadas):
    1. **Lente 1 (Uso do Solo & Homeostase):** cores dos papéis de célula + amostras explícitas de `Centro (C)`, `Subcentro K3`, `Subcentro K4`, `Freio FAR ativo`, `Buffer` e `Rio`.
    2. **Lente 2 (Fluxos & Saturação):** amostras reais de linha (espessura/estilo) para `Local`, `BRT`, `Metrô`, `Ferrovia de Carga`, `Via Cortada`, `Badge de Obra (k épocas)` e faixas de saturação indicando o limiar de upgrade (`state.config.saturation_upgrade_threshold`).
    3. **Lente 3 (Impedância & Serviços):** barra de gradiente contínuo de impedância com marcadores posicionados dinamicamente nos limiares `state.config.far_brake_impedance_threshold` (Freio FAR) e `state.config.subcenter_nucleation_impedance` (Nucleação K3), além de indicação visual de `Freio FAR ativo`.
- [x] **Gráfico Temporal Enriquecido (`web/app.js`, `web/index.html`):**
  - Plotar simultaneamente no Canvas 2D do histórico:
    - `mean_impedance` (eixo normalizado com rótulo do máximo),
    - `mean_service_quality` (escala 0–1),
    - `map_occupancy` (escala 0–100%, em curva/área sutil para distinguir homeostase real de mapa lotado).
  - Desenhar marcadores verticais sutis nos ticks do eixo X onde `EpochMetrics.event_kinds` contiver eventos estruturais (`subcenter_k3`, `subcenter_k4`, `construction_completed`), com legenda compacta abaixo do gráfico.
- [x] **Inspetor Traduzido em Português + Mini-Feed de Eventos (`web/index.html`, `web/app.js`, `web/styles.css`):**
  - **Inspetor de Célula:** exibir, além dos valores numéricos, diagnósticos curtos derivados apenas da leitura do snapshot:
    - Ocupação física (`population / (far_max * 50)` em `X / Y hab (Z%)` para células habitáveis).
    - Tipo de subcentro (`K3 — Isolamento` ou `K4 — Corredor/TOD`) quando aplicável, e fluxo de passagem (`through_flow`).
    - Motivo direto do freio (`cell.brake_reason`) quando `cell.brake_active === true`.
  - **Inspetor de Aresta:** exibir classificação legível de carga (`Compartilhada 2,5× (Rodoviária)` vs. `Segregada (Ferrovia)`), estado frente ao limiar `state.config.saturation_upgrade_threshold` e eventual obra em andamento para aquela aresta localizada em `state.construction_queue` (`target_modal` e `remaining_epochs`).
  - **Mini-Feed da Última Época:** adicionar painel compacto listando os 3 a 5 eventos mais recentes de `state.events` em ordem cronológica reversa, exibindo época (`E{epoch}`), etiqueta colorida por `kind` e o texto `summary` emitido pelo backend.
- [x] **Correção da Auditoria v1 em `web/app.js`:**
  - Corrigir `apiRequest()` para que uma falha HTTP/rede preserve a mensagem de erro visível em `statusPill` (sem ser sobrescrita por `"Pronto"` no bloco `finally`), limpando o estado de erro somente na próxima requisição bem-sucedida.
- [x] **Validação em `tests/test_api.py`:**
  - Garantir nos testes de serving estático que `web/index.html` e `web/app.js` entregam os novos controles (`select-nucleation-mode`), feed de eventos e KPIs sem erros de sintaxe ou rotas quebradas.

## 3. Instruções de Implementação
1. Inspecionar os contratos finais entregues na `TASK-004` em `src/sim_urbano/core/models.py`, `src/sim_urbano/core/config.py` e `src/sim_urbano/api/app.py` para garantir correspondência exata de nomes de campos JSON.
2. Atualizar `web/index.html` e `web/styles.css` mantendo layout limpo, responsivo em desktop e zero dependências externas (sem CDN, sem npm, sem bundler).
3. Atualizar `web/app.js` preservando proteção contra requisições concorrentes (`isBusy`), renderização HiDPI (`devicePixelRatio`), hit-test preciso de arestas/células e correção do fluxo de erro de `statusPill`.
4. Atualizar `tests/test_api.py`, rodar a suíte completa `pytest` e fazer um smoke test visual subindo `uvicorn sim_urbano.api.app:app` e testando os 3 presets, os 3 modos de nucleação e as 3 lentes no navegador.

## 4. Restrições Invioláveis
- Respeitar estritamente as regras de `AGENTS.md` e `docs/ARCHITECTURE.md` (v1.1).
- **Frontend estritamente "burro":** proibido recalcular saturação, impedância, regras de freio, critérios de nucleação ou gerar lógica de eventos em `web/app.js`; a UI apenas formata e exibe os dados e limiares fornecidos no snapshot JSON.
- **Zero toolchain JS:** proibido adicionar `package.json`, Node.js, bundler, framework SPA ou scripts externos via CDN.
- **Não** alterar lógica de domínio em `core/` ou `rules/` nesta tarefa.
- Executar a Agent Skill `/start-task` antes de iniciar a alteração de código.
- Executar a Agent Skill `/finish-task` e atualizar o `STATE.md` ao concluir.

## 5. Critérios de Aceite
- [x] As 3 lentes exibem legendas dinâmicas coerentes com os limiares reais de `state.config`, diferenciando claramente `K3`, `K4`, `Local/BRT/Metrô/Ferrovia`, obras e `Freio FAR`.
- [x] O gráfico temporal plota `mean_impedance`, `mean_service_quality` e `map_occupancy` com marcadores verticais de eventos estruturais.
- [x] O inspetor exibe diagnósticos curtos em português e o mini-feed renderiza os eventos recentes emitidos pelo backend; erros HTTP permanecem visíveis em `statusPill`.
- [x] Toda a suíte `pytest` passa sem falhas ou regressões e `STATE.md` está atualizado.
