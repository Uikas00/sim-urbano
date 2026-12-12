---
name: start-task
description: Protocolo obrigatório antes de iniciar qualquer implementação ou alteração de código em uma tarefa do projeto.
---

# Skill: `/start-task`

Execute este protocolo antes de criar ou editar qualquer arquivo de código-fonte:

1. **Ler a Fonte Única da Verdade e Contratos:**
   - Leia `STATE.md`.
   - Leia `docs/ARCHITECTURE.md`.
   - Leia `docs/DECISIONS.md`.
   - Leia integralmente o arquivo da tarefa em `tasks/TASK-XXX.md`.
2. **Verificar Estado do Repositório:**
   - Execute `git status` para garantir visibilidade sobre alterações pendentes.
   - Verifique o ambiente Python/virtual environment e dependências existentes.
3. **Alinhar Escopo & Restrições:**
   - Confirme explicitamente quais arquivos podem ser criados/editados e quais módulos estão fora de escopo na tarefa atual.
   - Registre em `STATE.md` (se necessário) que a tarefa está em andamento antes de iniciar a implementação.
