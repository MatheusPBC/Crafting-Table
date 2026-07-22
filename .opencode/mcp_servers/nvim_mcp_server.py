# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp", "pynvim"]
# ///

"""On-demand MCP control plane for one local Neovim instance."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
from functools import wraps
from pathlib import Path
from typing import Any

import pynvim
from mcp.server.fastmcp import FastMCP


mcp = FastMCP("neovim-control")
DEFAULT_SOCKET = "/tmp/codex-nvim.sock"
MAX_TEXT_CHARS = 50_000


def _error(code: str, message: str) -> str:
    return json.dumps({"error": {"code": code, "message": message}}, ensure_ascii=False)


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _nvim() -> pynvim.Nvim:
    socket = os.getenv("NVIM_MCP_SOCKET", DEFAULT_SOCKET).strip()
    if not socket or not os.path.isabs(socket):
        raise ValueError("NVIM_MCP_SOCKET must be an absolute socket path")
    return pynvim.attach("socket", path=socket)


def _limit(value: str, max_chars: int = MAX_TEXT_CHARS) -> tuple[str, bool]:
    return value[:max_chars], len(value) > max_chars


def _buffer_payload(nvim: pynvim.Nvim, buffer: Any, include_text: bool = False) -> dict[str, Any]:
    name = buffer.name
    payload: dict[str, Any] = {
        "number": buffer.number,
        "name": name,
        "listed": buffer.options["buflisted"],
        "modified": buffer.options["modified"],
        "filetype": buffer.options["filetype"],
        "line_count": len(buffer),
    }
    if include_text:
        text, truncated = _limit("\n".join(buffer[:]))
        payload.update({"text": text, "text_truncated": truncated})
    return payload


def _get_buffer(nvim: pynvim.Nvim, buffer_number: int | None) -> Any:
    if buffer_number is None:
        return nvim.current.buffer
    if isinstance(buffer_number, bool) or not isinstance(buffer_number, int):
        raise ValueError("buffer_number must be an integer")
    for buffer in nvim.buffers:
        if buffer.number == buffer_number:
            return buffer
    raise ValueError(f"buffer {buffer_number} was not found")


def _unsafe_enabled() -> bool:
    return os.getenv("NVIM_MCP_ALLOW_UNSAFE", "false").strip().lower() in {"1", "true", "yes", "on"}


def threaded_tool(function: Any) -> Any:
    """Run pynvim's blocking RPC client outside FastMCP's asyncio event loop."""

    @wraps(function)
    async def wrapper(*args: Any, **kwargs: Any) -> str:
        return await asyncio.to_thread(function, *args, **kwargs)

    return mcp.tool()(wrapper)


@threaded_tool
def get_editor_state() -> str:
    """Return active Neovim tab/window/buffer state, including cursor position and unsaved status."""
    try:
        nvim = _nvim()
        window = nvim.current.window
        return _json({
            "current": {
                "tab": nvim.current.tabpage.number,
                "window": window.number,
                "buffer": _buffer_payload(nvim, nvim.current.buffer),
                "cursor": {"line": window.cursor[0], "column": window.cursor[1]},
                "mode": nvim.eval("mode()"),
            },
            "tabs": [{"number": tab.number, "windows": [win.number for win in tab.windows]} for tab in nvim.tabpages],
        })
    except Exception as error:  # MCP boundary: return an actionable failure, never a traceback.
        return _error("NVIM_UNAVAILABLE", str(error))


@threaded_tool
def get_editor_context(context_lines: int = 20, max_content_chars: int = 12_000) -> str:
    """Return unsaved text around the cursor in the active buffer, plus cursor and file metadata."""
    try:
        if isinstance(context_lines, bool) or not isinstance(context_lines, int):
            raise ValueError("context_lines must be an integer")
        if isinstance(max_content_chars, bool) or not isinstance(max_content_chars, int):
            raise ValueError("max_content_chars must be an integer")
        nvim = _nvim()
        buffer = nvim.current.buffer
        cursor_line, cursor_column = nvim.current.window.cursor
        radius = max(0, min(context_lines, 200))
        first = max(0, cursor_line - 1 - radius)
        last = min(len(buffer), cursor_line + radius)
        text, truncated = _limit("\n".join(buffer[first:last]), max(1, min(max_content_chars, MAX_TEXT_CHARS)))
        return _json({
            **_buffer_payload(nvim, buffer),
            "cursor": {"line": cursor_line, "column": cursor_column},
            "visible_range": {"start_line": first + 1, "end_line": last},
            "text": text,
            "text_truncated": truncated,
        })
    except Exception as error:
        return _error("NVIM_UNAVAILABLE", str(error))


@threaded_tool
def get_visual_selection() -> str:
    """Return the active or latest visual selection from the current buffer, including unsaved text."""
    try:
        nvim = _nvim()
        mode = nvim.funcs.mode()
        active_visual = mode in {"v", "V", "\x16"}
        if active_visual:
            start = nvim.funcs.getpos("v")
            cursor_line, cursor_column = nvim.current.window.cursor
            end = [0, cursor_line, cursor_column + 1, 0]
        else:
            start = nvim.funcs.getpos("'<")
            end = nvim.funcs.getpos("'>")
        if not start[1] or not end[1]:
            return _json({"available": False, "message": "No visual selection is available"})
        buffer = nvim.current.buffer
        start_line, start_column = start[1] - 1, start[2] - 1
        end_line, end_column = end[1] - 1, end[2]
        if (end_line, end_column) < (start_line, start_column):
            start_line, end_line = end_line, start_line
            start_column, end_column = end_column - 1, start_column + 1
        if active_visual and mode == "V":
            start_column = 0
            end_column = len(buffer[end_line])
        lines = nvim.api.buf_get_text(buffer, start_line, max(0, start_column), end_line, end_column, {})
        text, truncated = _limit("\n".join(lines))
        return _json({
            "available": True,
            "active": active_visual,
            "file": buffer.name,
            "buffer_number": buffer.number,
            "range": {
                "start_line": start_line + 1, "start_column": start_column,
                "end_line": end_line + 1, "end_column": end_column,
            },
            "text": text,
            "text_truncated": truncated,
        })
    except Exception as error:
        return _error("NVIM_UNAVAILABLE", str(error))


@threaded_tool
def list_buffers(include_text: bool = False) -> str:
    """List Neovim buffers; set include_text only when their unsaved contents are needed."""
    try:
        nvim = _nvim()
        return _json([_buffer_payload(nvim, buffer, include_text) for buffer in nvim.buffers if buffer.valid])
    except Exception as error:
        return _error("NVIM_UNAVAILABLE", str(error))


@threaded_tool
def open_file(path: str, layout: str = "current") -> str:
    """Open a local file in the current Neovim instance: current, split, vsplit, or tab."""
    try:
        target = Path(path).expanduser().resolve(strict=True)
        if not target.is_file():
            raise ValueError("path must be an existing file")
        if layout not in {"current", "split", "vsplit", "tab"}:
            raise ValueError("layout must be current, split, vsplit, or tab")
        nvim = _nvim()
        escaped = nvim.funcs.fnameescape(str(target))
        prefix = {"current": "edit", "split": "split", "vsplit": "vsplit", "tab": "tabedit"}[layout]
        nvim.command(f"{prefix} {escaped}")
        return _json({"opened": str(target), "layout": layout, "buffer_number": nvim.current.buffer.number})
    except Exception as error:
        return _error("OPEN_FILE_FAILED", str(error))


@threaded_tool
def focus_location(path: str, line: int, column: int = 0) -> str:
    """Open a file and place the Neovim cursor at a one-based line and zero-based column."""
    try:
        if isinstance(line, bool) or not isinstance(line, int) or line < 1:
            raise ValueError("line must be a positive integer")
        if isinstance(column, bool) or not isinstance(column, int) or column < 0:
            raise ValueError("column must be a non-negative integer")
        opened = json.loads(open_file(path, "current"))
        if "error" in opened:
            return _json(opened)
        nvim = _nvim()
        nvim.current.window.cursor = (min(line, len(nvim.current.buffer)), column)
        return _json({**opened, "cursor": {"line": nvim.current.window.cursor[0], "column": nvim.current.window.cursor[1]}})
    except Exception as error:
        return _error("FOCUS_FAILED", str(error))


@threaded_tool
def replace_buffer_range(start_line: int, end_line: int, replacement: str, buffer_number: int | None = None) -> str:
    """Replace a one-based inclusive line range in a Neovim buffer; this leaves the edit unsaved for review."""
    try:
        if any(isinstance(value, bool) or not isinstance(value, int) for value in (start_line, end_line)):
            raise ValueError("start_line and end_line must be integers")
        nvim = _nvim()
        buffer = _get_buffer(nvim, buffer_number)
        if not 1 <= start_line <= end_line <= len(buffer) + 1:
            raise ValueError("range is outside the buffer")
        buffer[start_line - 1:end_line] = replacement.splitlines()
        return _json({"updated": _buffer_payload(nvim, buffer), "range": {"start_line": start_line, "end_line": end_line}})
    except Exception as error:
        return _error("EDIT_FAILED", str(error))


@threaded_tool
def save_buffer(buffer_number: int | None = None) -> str:
    """Save the active or selected Neovim buffer to disk after an edit has been reviewed."""
    try:
        nvim = _nvim()
        buffer = _get_buffer(nvim, buffer_number)
        nvim.current.buffer = buffer
        nvim.command("write")
        return _json({"saved": _buffer_payload(nvim, buffer)})
    except Exception as error:
        return _error("SAVE_FAILED", str(error))


@threaded_tool
def get_diagnostics(buffer_number: int | None = None) -> str:
    """Return Neovim diagnostics for the active or selected buffer."""
    try:
        nvim = _nvim()
        buffer = _get_buffer(nvim, buffer_number)
        diagnostics = nvim.exec_lua("return vim.diagnostic.get(...)", [buffer.number])
        return _json(diagnostics)
    except Exception as error:
        return _error("DIAGNOSTICS_UNAVAILABLE", str(error))


@threaded_tool
def get_quickfix() -> str:
    """Return the current Neovim quickfix list, useful after builds, tests, or linters."""
    try:
        return _json(_nvim().funcs.getqflist({"all": 1}))
    except Exception as error:
        return _error("QUICKFIX_UNAVAILABLE", str(error))


@threaded_tool
def open_git_diff(project_dir: str, path: str = "", staged: bool = False) -> str:
    """Open the current Git diff, or a single relative file's diff, in a read-only Neovim vertical split."""
    try:
        root = Path(project_dir).resolve(strict=True)
        if not root.is_dir():
            raise ValueError("project_dir must be a directory")
        command = ["git", "-C", str(root), "diff", "--no-ext-diff"]
        if staged:
            command.append("--staged")
        if path:
            file_path = (root / path).resolve(strict=True)
            if root not in file_path.parents:
                raise ValueError("path must remain inside project_dir")
            command.extend(["--", str(file_path.relative_to(root))])
        result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=10)
        if result.returncode not in {0, 1}:
            raise RuntimeError(result.stderr.strip() or "git diff failed")
        nvim = _nvim()
        nvim.command("botright vsplit")
        scratch = nvim.api.create_buf(False, True)
        nvim.api.win_set_buf(nvim.current.window, scratch)
        scratch.options["buftype"] = "nofile"
        scratch.options["bufhidden"] = "wipe"
        scratch.options["swapfile"] = False
        scratch.options["filetype"] = "diff"
        scratch.options["modifiable"] = True
        scratch[:] = result.stdout.splitlines() or ["No changes to show."]
        scratch.options["modifiable"] = False
        return _json({"opened": True, "buffer_number": scratch.number, "line_count": len(scratch)})
    except Exception as error:
        return _error("DIFF_UNAVAILABLE", str(error))


@threaded_tool
def run_ex_command(command: str) -> str:
    """Run an arbitrary Neovim Ex command only after the user explicitly requests that exact command; disabled unless NVIM_MCP_ALLOW_UNSAFE=true."""
    if not _unsafe_enabled():
        return _error("UNSAFE_DISABLED", "Set NVIM_MCP_ALLOW_UNSAFE=true to enable arbitrary Ex commands")
    try:
        if not command.strip() or "\n" in command:
            raise ValueError("command must be one non-empty Ex command")
        _nvim().command(command.lstrip(":"))
        return _json({"executed": command})
    except Exception as error:
        return _error("EX_COMMAND_FAILED", str(error))


if __name__ == "__main__":
    mcp.run()
