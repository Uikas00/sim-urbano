# AGENTS.md — Regras Invioláveis de Execução

Este repositório opera sob a **Arquitetura Anti-Drift**. Todo agente executor deve cumprir rigorosamente estas diretrizes antes, durante e após qualquer alteração.

## 1. Leitura Obrigatória Antes de Codificar
Antes de modificar ou criar código, o agente DEVE ler:
1. `STATE.md` (estado atual, tarefas ativas e dívidas técnicas).
2. `docs/ARCHITECTURE.md` (visão técnica, módulos, contratos e restrições invioláveis).
3. `docs/DECISIONS.md` (ADRs aprovadas).
4. O arquivo da tarefa ativa em `tasks/TASK-XXX.md`.

## 2. Protocolo de Skills
- Executar `.agents/skills/start-task/SKILL.md` (`/start-task`) antes de iniciar alterações de código.
- Executar `.agents/skills/finish-task/SKILL.md` (`/finish-task`) ao concluir a tarefa, atualizando `STATE.md` e os critérios de aceite.

## 3. Regras Arquiteturais Invioláveis
- **Desacoplamento Estrito (Headless-First):** `src/sim_urbano/core/` e `src/sim_urbano/rules/` NÃO podem importar nada de `api/` nem conhecer detalhes de renderização.
- **Estado Puro e Determinístico:** Toda simulação reside em `WorldState` (Pydantic serializável em JSON). Toda aleatoriedade deve usar `numpy.random.default_rng(config.seed)` sem efeitos colaterais globais.
- **Frontend "Burro":** Nenhuma regra de simulação urbana pode ser duplicada em `web/`.
- **Proibição de Desvio de Escopo:** Não implementar funcionalidades de tarefas futuras, não alterar a arquitetura e não adicionar dependências externas fora do definido em `docs/ARCHITECTURE.md` sem aprovação explícita do Conselho registrada em `docs/DECISIONS.md`.

## 4. Qualidade & Verificação
- Toda entrega deve incluir ou atualizar testes automatizados determinísticos em `tests/`.
- `pytest` deve passar com 100% de aprovação antes de encerrar qualquer tarefa.
- Nunca reportar testes como aprovados sem executá-los após a edição final.
