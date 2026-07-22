---
name: herdr
description: "Control herdr from inside it. Manage workspaces and tabs, split panes, spawn agents, read output, and wait for state changes — all via CLI commands that talk to the running herdr instance over a local unix socket. Use when running inside herdr (HERDR_ENV=1)."
---

# herdr — agent skill

Before using this skill, check that `HERDR_ENV=1`. If it is not set to `1`, say you are not running inside a herdr-managed pane and stop. Do not inspect or control the focused herdr pane from outside herdr.

You are running inside herdr, a terminal-native agent multiplexer. Herdr gives you workspaces, tabs, and panes — each pane is a real terminal with its own shell, agent, server, or log stream — and you can control all of it from the cli.

This means you can:

- See what other panes and agents are doing
- Create tabs for separate subcontexts inside one workspace
- Split panes and run commands in them
- Start servers, watch logs, and run tests in sibling panes
- Wait for specific output before continuing
- Wait for another agent to finish
- Spawn more agent instances

The `herdr` binary is available in your PATH. Its workspace, tab, pane, and wait commands talk to the running herdr instance over a local unix socket.

If you need the raw protocol or full api reference, read the [socket api docs](https://herdr.dev/docs/socket-api/).

## Concepts

**Workspaces** are project contexts. Each workspace has one or more tabs. Unless manually renamed, a workspace's label follows the first tab's root pane — usually the repo name, otherwise the root pane's current folder name.

**Tabs** are subcontexts inside a workspace. Each tab has one or more panes.

**Panes** are terminal splits inside a tab. Each pane runs its own process — a shell, an agent, a server, anything.

**Agent status** is detected automatically by herdr. The api exposes one public field for it:

- `agent_status` — `idle`, `working`, `blocked`, `done`, `unknown`

`done` means the agent finished, but you have not looked at that finished pane yet.

Plain shells still exist as panes, but herdr's sidebar agent section intentionally focuses on detected agents rather than listing every shell.

**Ids** — workspace ids look like `1`, `2`. Tab ids look like `1:1`, `1:2`, `2:1`. Pane ids look like `1-1`, `1-2`, `2-1`. These are compact public ids for the current live session.

Important: ids can compact when tabs, panes, or workspaces are closed. Do not treat them as durable ids. Re-read ids from `workspace list`, `tab list`, `pane list`, or create/split responses when you need a current id. Do not guess that an older `1-3` is still the same pane later.

## Discover yourself

See what panes exist and which one is focused:

```bash
herdr pane list
```

The focused pane is yours. Other panes are your neighbors.

List workspaces:

```bash
herdr workspace list
```

## Tab management

List tabs in the current workspace:

```bash
herdr tab list --workspace 1
```

Create a new tab:

```bash
herdr tab create --workspace 1
```

Without `--label`, the new tab keeps a default name. With `--label`, you can specify a custom name:
```bash
herdr tab create --workspace 1 --label "logs"
```
