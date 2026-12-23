#!/usr/bin/env python3
"""Cross-platform bootstrap installer for the asd-ste100-9 MCP server.

Detects Antigravity (Agy), Claude Code CLI, and Codex CLI on macOS, Linux,
and Windows, then registers mcp_server.py with each detected environment.

Uses only the Python 3 standard library.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

SERVER_NAME = "asd-ste100"
REPO_ROOT = Path(__file__).resolve().parent.parent
MCP_SERVER_PATH = REPO_ROOT / "mcp_server.py"
DICT_PATH = REPO_ROOT / "data" / "ste-dict.json"
AGY_MCP_CONFIG = Path.home() / ".gemini" / "config" / "mcp_config.json"


def _posix_str(path: Path) -> str:
    """Use forward slashes for clean cross-platform JSON/TOML/CLI paths."""
    return str(path.resolve()).replace("\\", "/")


def _check_python() -> bool:
    major, minor = sys.version_info[:2]
    ok = (major, minor) >= (3, 10)
    status = "OK" if ok else "ERROR"
    print(f"[{status}] Python {major}.{minor} ({sys.executable})")
    if not ok:
        print("       Python 3.10 or newer is required.")
    return ok


def _check_mcp_package(install_deps: bool, dry_run: bool) -> bool:
    if importlib.util.find_spec("mcp") is not None:
        print("[OK] Python package 'mcp' is installed.")
        return True

    if install_deps:
        cmd = [sys.executable, "-m", "pip", "install", "mcp"]
        print(f"[RUN] Installing 'mcp' package: {' '.join(cmd)}")
        if dry_run:
            return True
        res = subprocess.run(cmd)
        if res.returncode == 0:
            print("[OK] Installed Python package 'mcp'.")
            return True
        print("[ERROR] Failed to install 'mcp' package.")
        return False

    print("[WARN] Python package 'mcp' is not installed.")
    print("       Run: python -m pip install mcp  (or pass --install-deps)")
    return False


def _check_dictionary() -> None:
    if DICT_PATH.is_file():
        print(f"[OK] STE dictionary found at {_posix_str(DICT_PATH)}")
    else:
        print(f"[WARN] STE dictionary not found at {_posix_str(DICT_PATH)}")
        print("       Download ASD-STE100_ISSUE9.pdf from https://www.asd-ste100.org/")
        print("       and run: python scripts/parse_ste.py")


def _detect_agy() -> bool:
    gemini_dir = Path.home() / ".gemini"
    return shutil.which("agy") is not None or gemini_dir.exists()


def _install_agy(python_exe: str, server_path: str, allowed_dirs: str, dry_run: bool) -> bool:
    print(f"\n--- Antigravity (Agy): {_posix_str(AGY_MCP_CONFIG)} ---")
    existing: dict = {}
    if AGY_MCP_CONFIG.exists():
        try:
            raw = AGY_MCP_CONFIG.read_text(encoding="utf-8").strip()
        except OSError as exc:
            if dry_run:
                print(f"[DRY-RUN] Cannot read existing {AGY_MCP_CONFIG} ({exc}); showing new entry only.")
                raw = ""
            else:
                print(f"[ERROR] Cannot read {AGY_MCP_CONFIG}: {exc}")
                return False
        if raw:
            try:
                existing = json.loads(raw)
            except json.JSONDecodeError as exc:
                print(f"[ERROR] Invalid JSON in {AGY_MCP_CONFIG}: {exc}")
                return False

    if not isinstance(existing, dict):
        existing = {}
    servers = existing.setdefault("mcpServers", {})
    if not isinstance(servers, dict):
        print(f"[ERROR] 'mcpServers' in {AGY_MCP_CONFIG} is not a JSON object.")
        return False

    servers[SERVER_NAME] = {
        "command": python_exe,
        "args": [server_path],
        "env": {
            "STE_ALLOWED_DIRS": allowed_dirs,
        },
    }

    payload = json.dumps(existing, indent=2) + "\n"
    if dry_run:
        print(f"[DRY-RUN] Would write {AGY_MCP_CONFIG}:")
        print(payload.strip())
        return True

    AGY_MCP_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    AGY_MCP_CONFIG.write_text(payload, encoding="utf-8")
    print(f"[PASS] Registered '{SERVER_NAME}' in Antigravity mcp_config.json.")
    return True


def _run_cli_register(label: str, cmd: list[str], dry_run: bool) -> bool:
    print(f"\n--- {label} ---")
    print(f"[CMD] {' '.join(cmd)}")
    if dry_run:
        print(f"[DRY-RUN] Would register '{SERVER_NAME}' with {label}.")
        return True

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode == 0:
        print(f"[PASS] Registered '{SERVER_NAME}' with {label}.")
        return True

    combined = f"{res.stdout}\n{res.stderr}".strip()
    if "already exists" in combined.lower():
        print(f"[OK] '{SERVER_NAME}' is already registered with {label}.")
        return True

    print(f"[ERROR] {label} returned exit code {res.returncode}.")
    if combined:
        print(combined)
    return False


def _install_claude(python_exe: str, server_path: str, allowed_dirs: str, dry_run: bool) -> bool:
    claude_bin = shutil.which("claude")
    assert claude_bin is not None
    # Remove existing entry first only when updating is unnecessary? Check list or add directly.
    cmd = [
        claude_bin,
        "mcp",
        "add",
        "--scope",
        "user",
        SERVER_NAME,
        "-e",
        f"STE_ALLOWED_DIRS={allowed_dirs}",
        "--",
        python_exe,
        server_path,
    ]
    return _run_cli_register("Claude Code CLI", cmd, dry_run)


def _install_codex(python_exe: str, server_path: str, allowed_dirs: str, dry_run: bool) -> bool:
    codex_bin = shutil.which("codex")
    assert codex_bin is not None
    cmd = [
        codex_bin,
        "mcp",
        "add",
        SERVER_NAME,
        "--env",
        f"STE_ALLOWED_DIRS={allowed_dirs}",
        "--",
        python_exe,
        server_path,
    ]
    return _run_cli_register("Codex CLI", cmd, dry_run)


def _default_allowed_dirs() -> str:
    parent = REPO_ROOT.parent
    return _posix_str(parent if parent.exists() else REPO_ROOT)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Detect Agy, Claude Code, and Codex CLI and install the asd-ste100 MCP server."
    )
    parser.add_argument(
        "--allowed-dirs",
        type=str,
        default=None,
        help=(
            "Paths for STE_ALLOWED_DIRS separated by OS path separator "
            "(';' on Windows, ':' on macOS/Linux). Defaults to the parent folder of this repo."
        ),
    )
    parser.add_argument(
        "--install-deps",
        action="store_true",
        help="Run 'pip install mcp' automatically if the mcp package is missing.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show detected tools and planned changes without writing configs.",
    )
    args = parser.parse_args()

    print(f"=== asd-ste100-9 MCP Bootstrap ({platform.system()} {platform.release()}) ===")
    if not _check_python():
        return 1

    if not MCP_SERVER_PATH.is_file():
        print(f"[ERROR] mcp_server.py not found at {MCP_SERVER_PATH}")
        return 1

    _check_mcp_package(install_deps=args.install_deps, dry_run=args.dry_run)
    _check_dictionary()

    python_exe = _posix_str(Path(sys.executable))
    server_path = _posix_str(MCP_SERVER_PATH)
    allowed_dirs = args.allowed_dirs if args.allowed_dirs else _default_allowed_dirs()

    print(f"\nServer script   : {server_path}")
    print(f"STE_ALLOWED_DIRS: {allowed_dirs}")

    has_agy = _detect_agy()
    has_claude = shutil.which("claude") is not None
    has_codex = shutil.which("codex") is not None

    print("\nDetected environments:")
    print(f"  Antigravity (Agy) : {'FOUND' if has_agy else 'not found'}")
    print(f"  Claude Code CLI   : {'FOUND' if has_claude else 'not found'}")
    print(f"  Codex CLI         : {'FOUND' if has_codex else 'not found'}")

    if not (has_agy or has_claude or has_codex):
        print("\n[WARN] No supported environments were found.")
        print("       Install Antigravity, Claude Code CLI, or Codex CLI and run again.")
        return 0

    results: list[bool] = []
    if has_agy:
        results.append(_install_agy(python_exe, server_path, allowed_dirs, args.dry_run))
    if has_claude:
        results.append(_install_claude(python_exe, server_path, allowed_dirs, args.dry_run))
    if has_codex:
        results.append(_install_codex(python_exe, server_path, allowed_dirs, args.dry_run))

    print("\n=== Bootstrap Complete ===")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
