#!/usr/bin/env python3
"""Build a clean internal developer distribution zip bundle in dist/asd-ste100-mcp-bundle.zip.

Never includes ASD-STE100_ISSUE9.pdf, .git, __pycache__, or virtual environments.
Excludes data/ste-dict.json by default unless --include-dict is explicitly passed.
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

FORBIDDEN_NAMES = {"ASD-STE100_ISSUE9.pdf", ".git", "__pycache__", ".venv", "venv"}

SAFE_FILES = [
    "SKILL.md",
    "AGENTS.md",
    "INSTALL-INTERNAL.md",
    "project-terms.yaml",
    "mcp_server.py",
    "scripts/validate_ste.py",
    "scripts/parse_ste.py",
    "examples/mcp/claude-code.mcp.json",
    "examples/mcp/agy-antigravity.mcp.json",
    "examples/mcp/codex-agents-snippet.md",
    "examples/mcp/lm-studio.mcp.json",
    "tests/sample.md",
]


def build_bundle(repo_root: Path, out_zip: Path, include_dict: bool = False) -> list[str]:
    rel_paths = list(SAFE_FILES)
    if include_dict:
        dict_rel = "data/ste-dict.json"
        if not (repo_root / dict_rel).exists():
            sys.exit(f"Error: {dict_rel} not found. Run scripts/parse_ste.py first.")
        rel_paths.append(dict_rel)

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    added: list[str] = []

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in rel_paths:
            p = repo_root / rel
            if any(part in FORBIDDEN_NAMES for part in Path(rel).parts):
                sys.exit(f"Refusing to package forbidden path: {rel}")
            if not p.is_file():
                sys.exit(f"Error: Expected bundle file missing: {p}")
            zf.write(p, arcname=rel)
            added.append(rel)

    return added


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Build dist/asd-ste100-mcp-bundle.zip")
    parser.add_argument(
        "--out",
        type=Path,
        default=repo_root / "dist" / "asd-ste100-mcp-bundle.zip",
        help="Output zip path (default: dist/asd-ste100-mcp-bundle.zip)",
    )
    parser.add_argument(
        "--include-dict",
        action="store_true",
        help="Include data/ste-dict.json (use only when approved for internal ASD Special Usage Rights)",
    )
    args = parser.parse_args()

    added = build_bundle(repo_root, args.out, include_dict=args.include_dict)
    print(f"Built {args.out} ({len(added)} files, include_dict={args.include_dict}):")
    for item in added:
        print(f"  {item}")


if __name__ == "__main__":
    main()
