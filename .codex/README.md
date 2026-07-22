# Camada portável do Codex

Esta pasta documenta o estado global do Codex sem versionar credenciais, sessões, caches, bancos locais ou caminhos secretos.

## Conteúdo

- `AGENTS.md`: regras globais portáveis. O Superpowers usa descoberta nativa de skills; não existe comando manual de bootstrap.
- `config.example.toml`: preferências seguras e exemplos de MCPs que podem ser adaptados para outra máquina.
- `hooks.example.json`: hooks opcionais com caminhos baseados em `${HOME}`.
- `inventory.json`: inventário sanitizado gerado a partir do ambiente global atual.

Os skills vendorizados ficam em `.agent/skills/` e são espelhados em `.kilocode/skills/` e `.opencode/skills/`. MCPs autorais ficam em `.opencode/mcp_servers/`, com espelho legado em `.mcp_servers/`.

## Restaurar em outra máquina

1. Instale o Codex e autentique normalmente; nunca copie `auth.json`.
2. Instale ou vincule os skills desejados em `~/.agents/skills/`.
3. Copie apenas as preferências necessárias de `config.example.toml` para `~/.codex/config.toml`.
4. Registre MCPs com `codex mcp add`, resolvendo os placeholders para caminhos e endpoints da máquina.
5. Se usar a ponte Neovim, inicie o editor com `nvim --listen /tmp/codex-nvim.sock`.

Atualize o inventário com:

```bash
python platform/scripts/build_codex_inventory.py
```

O inventário registra nomes, status e chaves de ambiente, mas nunca os valores dessas chaves.
