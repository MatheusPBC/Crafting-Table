# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "mcp",
# ]
# ///

from __future__ import annotations

import json
import logging
import os
import shlex
import subprocess
from dataclasses import dataclass
from typing import Any

from mcp.server.fastmcp import FastMCP


LOGGER = logging.getLogger("cocoindex_v1_rag_vps_mcp_server")
if not logging.getLogger().handlers:
    logging.basicConfig(
        level=getattr(
            logging,
            os.getenv("COCOINDEX_V1_RAG_MCP_LOG_LEVEL", "INFO").upper(),
            logging.INFO,
        ),
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )


@dataclass(frozen=True)
class Config:
    mcp_name: str
    ssh_target: str
    python_path: str
    app_dir: str
    cocoindex_db: str
    sqlite_path: str
    timeout_seconds: int
    max_limit: int


def _env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        value = int(raw_value)
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


CONFIG = Config(
    mcp_name=os.getenv("COCOINDEX_V1_RAG_MCP_NAME", "smartly-vps-rag-v1"),
    ssh_target=os.environ["COCOINDEX_V1_RAG_SSH_TARGET"],
    python_path=os.getenv(
        "COCOINDEX_V1_RAG_PYTHON_PATH",
        "/root/.local/share/uv/tools/cocoindex-code/bin/python",
    ),
    app_dir=os.getenv("COCOINDEX_V1_RAG_APP_DIR", "/root/smartly-rag-v1-poc"),
    cocoindex_db=os.getenv(
        "COCOINDEX_V1_RAG_DB", "/root/smartly-rag-v1-poc/cocoindex_state.sqlite"
    ),
    sqlite_path=os.getenv(
        "COCOINDEX_V1_RAG_SQLITE", "/root/smartly-rag-v1-poc/smartly_rag.sqlite"
    ),
    timeout_seconds=_env_int("COCOINDEX_V1_RAG_TIMEOUT_SECONDS", 180, 5, 900),
    max_limit=_env_int("COCOINDEX_V1_RAG_MAX_LIMIT", 20, 1, 100),
)


REMOTE_SCRIPT = r"""
import json
import os
import sqlite3
import subprocess
import sys

import sqlite_vec
from sentence_transformers import SentenceTransformer

payload = json.load(sys.stdin)
action = payload["action"]
app_dir = payload["app_dir"]
cocoindex_db = payload["cocoindex_db"]
sqlite_path = payload["sqlite_path"]

if action == "refresh_index":
    env = dict(os.environ)
    env["COCOINDEX_DB"] = cocoindex_db
    result = subprocess.run(
        ["/root/.local/share/uv/tools/cocoindex-code/bin/cocoindex", "update", "main.py"],
        cwd=app_dir,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=payload.get("timeout_seconds", 180),
    )
    print(json.dumps({
        "success": result.returncode == 0,
        "message": result.stdout.strip() or result.stderr.strip(),
    }))
    raise SystemExit(0)

if action == "status":
    conn = sqlite3.connect(sqlite_path)
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    chunks = conn.execute("select count(*) from rag_chunks").fetchone()[0]
    sources = conn.execute("select count(distinct source_path) from rag_chunks").fetchone()[0]
    languages = conn.execute(
        "select language, count(*) from rag_chunks group by language order by count(*) desc"
    ).fetchall()
    print(json.dumps({
        "success": True,
        "app_dir": app_dir,
        "sqlite_path": sqlite_path,
        "cocoindex_db": cocoindex_db,
        "chunks": chunks,
        "sources": sources,
        "languages": [{"language": row[0], "chunks": row[1]} for row in languages],
        "message": None,
    }))
    raise SystemExit(0)

if action != "search":
    print(json.dumps({"success": False, "message": f"unknown action: {action}"}))
    raise SystemExit(0)

if payload.get("refresh_index"):
    env = dict(os.environ)
    env["COCOINDEX_DB"] = cocoindex_db
    result = subprocess.run(
        ["/root/.local/share/uv/tools/cocoindex-code/bin/cocoindex", "update", "main.py"],
        cwd=app_dir,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=payload.get("timeout_seconds", 180),
    )
    if result.returncode != 0:
        print(json.dumps({
            "success": False,
            "results": [],
            "message": result.stderr.strip() or result.stdout.strip() or "refresh failed",
        }))
        raise SystemExit(0)

query = payload["query"]
limit = payload.get("limit", 5)
offset = payload.get("offset", 0)
language = payload.get("language")
k = max(limit + offset, 50 if language else limit + offset)

model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
vector = model.encode(query).astype("float32")

conn = sqlite3.connect(sqlite_path)
conn.enable_load_extension(True)
sqlite_vec.load(conn)
conn.enable_load_extension(False)

params = [sqlite_vec.serialize_float32(vector), k]
where = "embedding match ? and k = ?"

rows = conn.execute(
    "select source_path, language, start, end, distance, text "
    "from rag_chunks "
    f"where {where} "
    "order by distance",
    params,
).fetchall()
if language:
    rows = [row for row in rows if row[1] == language]
rows = rows[offset:]

print(json.dumps({
    "success": True,
    "results": [
        {
            "source_path": row[0],
            "language": row[1],
            "start": row[2],
            "end": row[3],
            "distance": row[4],
            "content": row[5],
        }
        for row in rows[:limit]
    ],
    "total_returned": len(rows[:limit]),
    "offset": offset,
    "message": None,
}))
"""


def _error_payload(code: str, message: str) -> str:
    return json.dumps(
        {
            "success": False,
            "results": [],
            "total_returned": 0,
            "offset": 0,
            "message": f"{code}: {message}",
        },
        ensure_ascii=False,
    )


def _run_remote(payload: dict[str, Any]) -> dict[str, Any]:
    remote_command = f"{shlex.quote(CONFIG.python_path)} -c {shlex.quote(REMOTE_SCRIPT)}"
    command = [
        "ssh",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=10",
        CONFIG.ssh_target,
        remote_command,
    ]
    full_payload = {
        "app_dir": CONFIG.app_dir,
        "cocoindex_db": CONFIG.cocoindex_db,
        "sqlite_path": CONFIG.sqlite_path,
        "timeout_seconds": CONFIG.timeout_seconds,
        **payload,
    }

    result = subprocess.run(
        command,
        input=json.dumps(full_payload),
        text=True,
        capture_output=True,
        timeout=CONFIG.timeout_seconds,
        check=False,
    )
    if result.returncode != 0:
        stderr = result.stderr.strip() or "remote command failed"
        raise RuntimeError(stderr)
    output = result.stdout.strip()
    if not output:
        raise RuntimeError("remote command returned empty output")
    return json.loads(output)


def _normalize_limit(limit: int) -> int:
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError("limit must be an integer")
    return max(1, min(limit, CONFIG.max_limit))


def _normalize_offset(offset: int) -> int:
    if isinstance(offset, bool) or not isinstance(offset, int):
        raise ValueError("offset must be an integer")
    return max(0, offset)


mcp = FastMCP(CONFIG.mcp_name)


@mcp.tool()
def search(
    query: str,
    limit: int = 5,
    offset: int = 0,
    refresh_index: bool = False,
    language: str | None = None,
) -> str:
    """Semantic RAG search over the CocoIndex v1 pipeline hosted on the Tailscale VPS."""
    try:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")
        payload = _run_remote(
            {
                "action": "search",
                "query": query.strip(),
                "limit": _normalize_limit(limit),
                "offset": _normalize_offset(offset),
                "refresh_index": bool(refresh_index),
                "language": language.strip() if isinstance(language, str) and language.strip() else None,
            }
        )
        return json.dumps(payload, ensure_ascii=False)
    except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        LOGGER.exception("VPS CocoIndex v1 RAG search failed")
        return _error_payload("VPS_COCOINDEX_V1_RAG_SEARCH_FAILED", str(exc))


@mcp.tool()
def refresh_index() -> str:
    """Refresh the CocoIndex v1 RAG pipeline on the Tailscale VPS."""
    try:
        payload = _run_remote({"action": "refresh_index"})
        return json.dumps(payload, ensure_ascii=False)
    except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        LOGGER.exception("VPS CocoIndex v1 RAG refresh failed")
        return _error_payload("VPS_COCOINDEX_V1_RAG_REFRESH_FAILED", str(exc))


@mcp.tool()
def status() -> str:
    """Return status and basic corpus statistics for the CocoIndex v1 RAG pipeline."""
    try:
        payload = _run_remote({"action": "status"})
        return json.dumps(payload, ensure_ascii=False)
    except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        LOGGER.exception("VPS CocoIndex v1 RAG status failed")
        return _error_payload("VPS_COCOINDEX_V1_RAG_STATUS_FAILED", str(exc))


if __name__ == "__main__":
    mcp.run()
