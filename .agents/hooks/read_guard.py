"""PreToolUse guard for Antigravity (runs outside the model, 0 tokens).

Denies the agent's own reads of:
- secrets: .env and .env.*
- paths listed in <workspace>/.antigravityignore (gitignore-like; later lines win; "!path" re-allows)
- any file over MAX_BYTES read without a line range (search first, then read a range)
Covers the file tools (read_file, older builds: view_file). Shell pagers are not hooked: see the\ndeny rules in settings for cat/less on heavy folders.
Scripts the agent runs (python3 -I tools/...) are not affected.
agy requires a decision on every reply; an empty {} is treated as a deny with no reason.
So: blocked -> "deny"; a read inside the workspace -> "allow" (file reads in the workspace are
low risk); anything else (outside the workspace, other tools, internal error) -> "ask", which
falls back to the normal permission prompt.
Test: echo '{"toolCall":{"name":"read_file","args":{"Path":".env"}},"workspacePaths":["/abs/project"]}' | python3 -I read_guard.py
"""
import json
import os
import shlex
import sys
from fnmatch import fnmatch

MAX_BYTES = 100_000
FILE_TOOLS = {"read_file", "view_file"}
PATH_KEYS = ("Path", "AbsolutePath", "TargetFile", "File", "path", "file_path")
RANGE_KEYS = ("StartLine", "EndLine", "ByteOffset", "Offset", "Limit", "start_line", "end_line")
PAGERS = {"cat", "less", "more", "bat", "tac", "nl"}


def load_rules(root):
    try:
        with open(os.path.join(root, ".antigravityignore"), encoding="utf-8") as fh:
            lines = [ln.strip() for ln in fh]
    except OSError:
        return [(False, ".env"), (False, ".env.*")]
    rules = []
    for ln in lines:
        if not ln or ln.startswith("#"):
            continue
        rules.append((True, ln[1:]) if ln.startswith("!") else (False, ln))
    return rules


def hits(rel_parts, pattern):
    pat = pattern.rstrip("/")
    if pat.startswith("**/"):
        pat = pat[3:]
    anchored = "/" in pat
    starts = [0] if anchored else range(len(rel_parts))
    for i in starts:
        for j in range(i + 1, len(rel_parts) + 1):
            if fnmatch("/".join(rel_parts[i:j]), pat):
                return True
    return False


def ignored(rel, rules):
    parts = rel.split("/")
    blocked = False
    for negate, pat in rules:
        if hits(parts, pat):
            blocked = not negate
    return blocked


def check(path, root, ranged):
    full = path if os.path.isabs(path) else os.path.join(root, path)
    name = os.path.basename(full)
    if name == ".env" or name.startswith(".env."):
        return "secrets file"
    real = os.path.realpath(full)
    rel = os.path.relpath(real, os.path.realpath(root))
    if not rel.startswith("..") and ignored(rel, load_rules(root)):
        return "listed in .antigravityignore (heavy, generated or private); use the project script named in AGENTS.md"
    if not ranged and os.path.isfile(real) and os.path.getsize(real) > MAX_BYTES:
        return f"file over {MAX_BYTES // 1000} KB; grep for the lines you need, then read a line range"
    return None


def inside(path, root):
    full = path if os.path.isabs(path) else os.path.join(root, path)
    rel = os.path.relpath(os.path.realpath(full), os.path.realpath(root))
    return not (rel == ".." or rel.startswith("../"))


def decide(payload):
    """Return (decision, reason)."""
    call = payload.get("toolCall") or {}
    args = call.get("args") or {}
    root = (payload.get("workspacePaths") or [payload.get("cwd") or os.getcwd()])[0]
    name = call.get("name", "")
    if name in FILE_TOOLS:
        path = next((args[k] for k in PATH_KEYS if isinstance(args.get(k), str) and args[k]), None)
        if not path:
            return "ask", None
        path = path[7:] if path.startswith("file://") else path
        ranged = any(args.get(k) not in (None, "", 0) for k in RANGE_KEYS)
        reason = check(path, root, ranged)
        if reason:
            return "deny", reason
        return ("allow", None) if inside(path, root) else ("ask", None)
    return "ask", None


def main():
    decision, reason = decide(json.load(sys.stdin))
    out = {"decision": decision}
    if reason:
        out["reason"] = "read_guard: " + reason
    print(json.dumps(out))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print(json.dumps({"decision": "ask"}))
