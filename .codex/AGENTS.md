# Regras globais portáveis do Codex

## Skills

Use a descoberta nativa de skills do Codex em `~/.agents/skills/` e nos plugins instalados. Não execute CLIs antigas de bootstrap do Superpowers.

## Nodeterm: contexto conectado

Quando `NODETERM_NODE_ID` estiver definido, consulte nós ligados somente sob demanda:

```bash
sh "${HOME}/.config/node-terminal/context-links/context.sh" list
sh "${HOME}/.config/node-terminal/context-links/context.sh" summary --node <id|title>
sh "${HOME}/.config/node-terminal/context-links/context.sh" transcript --node <id|title>
sh "${HOME}/.config/node-terminal/context-links/context.sh" terminal --node <id|title>
```

Se a CLI responder que não é uma sessão Nodeterm ou que não existem nós ligados, não tente novamente.

## Nodeterm: canvas

Quando o usuário pedir para abrir, organizar ou delegar trabalho em nós do canvas, use:

```bash
sh "${HOME}/.config/node-terminal/canvas-control/nodeterm.sh" <verb> [args]
```

Consulte `list` antes de operações que dependam de IDs. Operações que escrevem ou fecham nós devem manter a confirmação do usuário fornecida pelo Nodeterm.
