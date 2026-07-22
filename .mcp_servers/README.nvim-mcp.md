# Ponte MCP do Neovim

Este MCP conecta uma sessão Codex a uma instância já aberta de Neovim. Ele é uma ponte sob demanda: o agente consulta o editor quando precisa de contexto e só edita, salva ou abre painéis quando solicitado.

## Ativação

Inicie o Neovim com um socket conhecido:

```bash
nvim --listen /tmp/codex-nvim.sock
```

Ou, dentro de uma instância existente:

```vim
:call serverstart('/tmp/codex-nvim.sock')
```

Reinicie a sessão Codex após a alteração em `.mcp.json` para que ela descubra as ferramentas.

## Ferramentas disponíveis

- estado do editor, buffers, cursor, abas e janelas;
- contexto e seleção visual, inclusive texto não salvo;
- abrir arquivos e navegar para localizações;
- editar uma faixa de linhas no buffer e salvar após revisão;
- diagnósticos e quickfix;
- abrir o diff Git em um split nativo de Neovim.

`run_ex_command` está bloqueada por padrão porque comandos Ex podem acionar shell, terminais ou Lua arbitrário. Para liberá-la, acrescente `NVIM_MCP_ALLOW_UNSAFE=true` ao `env` do servidor em `.mcp.json`. Use-a somente após uma solicitação explícita do usuário para o comando exato.
