#!/usr/bin/env python3
"""Build a deterministic, secret-free inventory of the active Codex setup."""

from __future__ import annotations

import argparse
import json
import tomllib
from pathlib import Path
from typing import Any


def load_toml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return tomllib.loads(path.read_text(encoding="utf-8"))


def skill_names(skills_root: Path) -> list[str]:
    if not skills_root.exists():
        return []
    return sorted(
        path.name
        for path in skills_root.iterdir()
        if path.is_dir() and (path / "SKILL.md").exists()
    )


def broken_skill_links(skills_root: Path) -> list[str]:
    if not skills_root.exists():
        return []
    return sorted(
        path.name
        for path in skills_root.iterdir()
        if path.is_symlink() and not path.exists()
    )


def mcp_inventory(config: dict[str, Any]) -> list[dict[str, Any]]:
    servers = config.get("mcp_servers", {})
    result = []
    for name, server in sorted(servers.items()):
        env_keys = sorted(server.get("env", {}))
        bearer_key = server.get("bearer_token_env_var")
        if bearer_key:
            env_keys.append(str(bearer_key))
        result.append(
            {
                "name": name,
                "transport": "http" if "url" in server else "stdio",
                "enabled": bool(server.get("enabled", True)),
                "credentialEnvironmentKeys": sorted(set(env_keys)),
            }
        )
    return result


def build_inventory(repo_root: Path, codex_home: Path) -> dict[str, Any]:
    config = load_toml(codex_home / "config.toml")
    plugins = config.get("plugins", {})
    marketplaces = config.get("marketplaces", {})
    return {
        "schemaVersion": "1.0.0",
        "credentialsIncluded": False,
        "preferences": {
            "model": config.get("model"),
            "modelReasoningEffort": config.get("model_reasoning_effort"),
            "personality": config.get("personality"),
            "enabledFeatures": sorted(
                name for name, enabled in config.get("features", {}).items() if enabled
            ),
        },
        "skills": {
            "vendored": skill_names(repo_root / ".agent" / "skills"),
            "brokenLegacyCodexLinks": broken_skill_links(codex_home / "skills"),
        },
        "mcpServers": mcp_inventory(config),
        "marketplaces": sorted(marketplaces),
        "plugins": sorted(plugins),
        "excluded": [
            "auth.json",
            "history.jsonl",
            "sessions/",
            "sqlite/",
            "cache/",
            "OAuth state and tokens",
            "hook trust hashes",
            "MCP environment values",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", default=None)
    parser.add_argument("--codex-home", default=str(Path.home() / ".codex"))
    args = parser.parse_args()

    repo_root = (
        Path(args.repo_root).resolve()
        if args.repo_root
        else Path(__file__).resolve().parents[2]
    )
    codex_home = Path(args.codex_home).expanduser().resolve()
    output = repo_root / ".codex" / "inventory.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(build_inventory(repo_root, codex_home), indent=2, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )
    print(f"Codex inventory written: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
