#!/usr/bin/env python3
"""Enforce code hygiene across CLI --check, Antigravity PreToolUse, and Claude Code PostToolUse."""

from __future__ import annotations

import ast
import json
import os
import pathlib
import re
import sys

TODO_RE = re.compile(r"\b(TODO|FIXME|XXX)\b")
DOC_REF_RE = re.compile(r"\b(?:docs|wiki)/[\w.-]+\.md\b|\bBOARD\.md\b")
EXCLUDED_DIRS = {".claude", ".agents"}


def _repo_root(payload: dict[str, object] | None = None) -> pathlib.Path:
    if env_dir := os.environ.get("CLAUDE_PROJECT_DIR"):
        return pathlib.Path(env_dir).resolve()
    if payload:
        if isinstance(cwd := payload.get("cwd"), str) and cwd:
            return pathlib.Path(cwd).resolve()
        workspaces = payload.get("workspacePaths")
        if isinstance(workspaces, list) and workspaces and isinstance(workspaces[0], str):
            return pathlib.Path(workspaces[0]).resolve()
    return pathlib.Path(__file__).resolve().parents[2]


def _is_guarded_py(path: pathlib.Path, root: pathlib.Path) -> bool:
    if path.suffix != ".py":
        return False
    resolved = path.resolve()
    if not resolved.is_relative_to(root):
        return False
    rel_parts = resolved.relative_to(root).parts
    return not any(part in EXCLUDED_DIRS for part in rel_parts)


def _check_text(label: str, text: str) -> list[str]:
    violations: list[str] = []
    lines = text.splitlines()
    comment_run = 0
    comment_start = 0

    for lineno, line in enumerate(lines, 1):
        if TODO_RE.search(line):
            violations.append(f"{label}:{lineno}: TODO/FIXME/XXX marker not allowed")
        if DOC_REF_RE.search(line):
            violations.append(f"{label}:{lineno}: code must not point back to docs/ or BOARD.md")
        if line.lstrip().startswith("#"):
            if comment_run == 0:
                comment_start = lineno
            comment_run += 1
            if comment_run == 3:
                violations.append(
                    f"{label}:{comment_start}: comment block exceeds 2 consecutive lines"
                )
        else:
            comment_run = 0

    try:
        tree = ast.parse(text)
    except SyntaxError:
        return violations

    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if not node.body:
                continue
            first = node.body[0]
            if (
                isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)
            ):
                end = first.end_lineno or first.lineno
                if (end - first.lineno + 1) > 2 or len(first.value.value.splitlines()) > 2:
                    violations.append(f"{label}:{first.lineno}: docstring exceeds 2 lines")
    return violations


def _run_cli_check() -> int:
    root = _repo_root()
    violations: list[str] = []
    for folder in ("src", "tests", "scripts"):
        base = root / folder
        if not base.is_dir():
            continue
        for py_file in sorted(base.rglob("*.py")):
            if _is_guarded_py(py_file, root):
                rel = py_file.relative_to(root)
                violations.extend(_check_text(str(rel), py_file.read_text(encoding="utf-8")))
    if violations:
        print("\n".join(violations), file=sys.stderr)
        return 1
    return 0


def _prospective_text(tool_name: str, args: dict[str, object], path: pathlib.Path) -> str | None:
    if tool_name == "write_file":
        content = args.get("Content")
        if not isinstance(content, str):
            return None
        if args.get("Append") and path.is_file():
            return path.read_text(encoding="utf-8") + content
        return content
    if tool_name == "edit_file":
        if not path.is_file():
            return None
        target = args.get("Target")
        replacement = args.get("Replacement")
        if not isinstance(target, str) or not isinstance(replacement, str):
            return None
        current = path.read_text(encoding="utf-8")
        return current.replace(target, replacement) if target in current else current
    return None


def _run_antigravity(payload: dict[str, object]) -> int:
    root = _repo_root(payload)
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        print(json.dumps({"decision": "allow"}))
        return 0
    tool_name = tool_call.get("name")
    args = tool_call.get("args")
    if not isinstance(tool_name, str) or not isinstance(args, dict):
        print(json.dumps({"decision": "allow"}))
        return 0
    raw_path = args.get("Path")
    if not isinstance(raw_path, str) or not raw_path:
        print(json.dumps({"decision": "allow"}))
        return 0
    path = pathlib.Path(raw_path)
    if not path.is_absolute():
        path = root / path
    if not _is_guarded_py(path, root):
        print(json.dumps({"decision": "allow"}))
        return 0
    text = _prospective_text(tool_name, args, path)
    if text is None:
        print(json.dumps({"decision": "allow"}))
        return 0
    rel = path.resolve().relative_to(root)
    violations = _check_text(str(rel), text)
    if violations:
        reason = "Edit violates code hygiene rules (docs/principles.md#code):\n" + "\n".join(
            violations[:8]
        )
        print(json.dumps({"decision": "deny", "reason": reason}))
        return 0
    print(json.dumps({"decision": "allow"}))
    return 0


def _run_claude(payload: dict[str, object]) -> int:
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return 0
    raw_path = tool_input.get("file_path")
    if not isinstance(raw_path, str) or not raw_path:
        return 0
    root = _repo_root(payload)
    path = pathlib.Path(raw_path)
    if not path.is_absolute():
        path = root / path
    if not path.is_file() or not _is_guarded_py(path, root):
        return 0
    rel = path.resolve().relative_to(root)
    violations = _check_text(str(rel), path.read_text(encoding="utf-8"))
    if violations:
        print(
            "Code hygiene violation (docs/principles.md#code):\n" + "\n".join(violations[:8]),
            file=sys.stderr,
        )
        return 2
    if "tests" in rel.parts or path.name.startswith("test_") or path.name == "conftest.py":
        context = (
            f"Test file touched: {rel}. Be able to name the docs/ claim it traces to. "
            "Weakening or removing an assertion is an egress finding unless a docs/-declared "
            "behaviour changed in the same diff (or /upkeep curates a redundant test)."
        )
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PostToolUse",
                        "additionalContext": context,
                    }
                }
            )
        )
    return 0


def main() -> int:
    if "--check" in sys.argv[1:]:
        return _run_cli_check()
    raw = sys.stdin.read().strip()
    if not raw:
        return 0
    try:
        payload = json.loads(raw)
    except ValueError:
        return 0
    if not isinstance(payload, dict):
        return 0
    if payload.get("hookEventName") == "PreToolUse":
        return _run_antigravity(payload)
    if "tool_input" in payload:
        return _run_claude(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
