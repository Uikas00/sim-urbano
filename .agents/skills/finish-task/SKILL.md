---
name: finish-task
description: Protocolo obrigatório ao concluir uma tarefa para validar testes, atualizar critérios de aceite e sincronizar o STATE.md.
---

# Skill: `/finish-task`

Execute este protocolo ao concluir a implementação de uma tarefa:

1. **Verificação Automatizada:**
   - Execute a suíte de testes completa (`pytest`) após a edição final e confirme 100% de aprovação.
   - Valide manualmente se alguma restrição arquitetural de `docs/ARCHITECTURE.md` ou `AGENTS.md` foi violada (ex.: imports proibidos entre `core/`/`rules/` e `api/`).
2. **Atualização da Tarefa:**
   - Marque os requisitos e critérios de aceite concluídos em `tasks/TASK-XXX.md` (`- [x]`).
3. **Sincronização da Fonte Única da Verdade (`STATE.md`):**
   - Mova a tarefa para **Funcionalidades Concluídas** com resumo objetivo do que foi entregue e testado.
   - Atualize **Tasks Ativas / Backlog Inicial** e **Dívidas Técnicas / Riscos** caso tenha surgido algum ponto de atenção.
4. **Inspeção Final:**
   - Execute `git status` para revisar os arquivos modificados/criados.
   - Informe ao usuário os arquivos alterados, resultados exatos dos testes e próximos passos sugeridos.
