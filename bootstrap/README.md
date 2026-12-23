# Cross-Platform Bootstrap Installer for MCP

This folder installs the `asd-ste100` MCP server on macOS, Linux, and Windows.
It finds Antigravity, Claude Code CLI, and Codex CLI automatically.

## Start Installation

### Windows (PowerShell)
```powershell
.\bootstrap\install.ps1 --install-deps
```

### macOS and Linux (Bash)
```bash
chmod +x bootstrap/install.sh
./bootstrap/install.sh --install-deps
```

## Optional Flags

- `--dry-run`: Show found tools and planned changes without changes to configs.
- `--install-deps`: Run `pip install mcp` if the `mcp` package is missing.
- `--allowed-dirs "<paths>"`: Set `STE_ALLOWED_DIRS` (`;` on Windows, `:` on macOS and Linux).

## After Installation

1. If `data/ste-dict.json` is missing, download `ASD-STE100_ISSUE9.pdf` from https://www.asd-ste100.org/.
2. Run `python3 scripts/parse_ste.py` to build `data/ste-dict.json` locally.
3. Restart Antigravity or run `claude mcp list` and `codex mcp list` to make sure that installation succeeded.
