# ASD-STE100 Issue 9 Internal Installation Manual

This manual gives instructions to install and configure the ASD-STE100 Issue 9 skill and MCP server.

For the hosted server, read [CONNECT.md](./CONNECT.md) and [hosted/README.md](./hosted/README.md).

## 1. Prerequisites

- Install Python 3.10 or newer (`python3` on macOS and Ubuntu, or `python` on Windows).
- Install the Python `mcp` package (or `uv`) for `mcp_server.py`:
  ```bash
  pip install mcp
  ```
- Install `pdfplumber` only if you parse `ASD-STE100_ISSUE9.pdf` locally:
  ```bash
  pip install pdfplumber
  ```
- `scripts/validate_ste.py` uses only the Python standard library.

## 2. Copyright Notice and Dictionary Data

- Do not include `ASD-STE100_ISSUE9.pdf` in internal zip bundles or repositories.
- By default, `dist/asd-ste100-mcp-bundle.zip` does not include `data/ste-dict.json` for ASD copyright protection.
- Build `data/ste-dict.json` locally from your licensed copy of `ASD-STE100_ISSUE9.pdf`:
  ```bash
  python3 scripts/parse_ste.py --pdf /path/to/ASD-STE100_ISSUE9.pdf
  ```
- If your organization has ASD internal supply approval, run `python3 scripts/build_bundle.py --include-dict` for internal teams.

## 3. Sandbox Configuration

- `mcp_server.py` gives document access only to paths in `STE_ALLOWED_DIRS`.
- On macOS and Ubuntu, divide multiple paths in `STE_ALLOWED_DIRS` with `:`.
- On Windows, divide multiple paths in `STE_ALLOWED_DIRS` with `;` and set `"command"` to `"python"`.
- If `STE_ALLOWED_DIRS` is empty, `mcp_server.py` gives access only in `<PATH_TO_SKILL>`.

## 4. Client Setup

### Claude Code
1. Put the bundle contents in `<PATH_TO_SKILL>`.
2. Connect `<PATH_TO_SKILL>` to `~/.claude/skills/asd-ste100-issue9` for automatic skill discovery.
3. Put a copy of `examples/mcp/claude-code.mcp.json` in `.mcp.json` at your project root.
4. Replace `<PATH_TO_SKILL>` and `<PATH_TO_ALLOWED_DOCS>` with absolute paths.

### Gemini and Antigravity
1. Put a copy of `<PATH_TO_SKILL>` in `~/.gemini/config/skills/asd-ste100-issue9` (or `.agents/skills/asd-ste100-issue9`).
2. Merge `examples/mcp/agy-antigravity.mcp.json` into `~/.gemini/config/mcp_config.json`.
3. Replace `<PATH_TO_SKILL>` and `<PATH_TO_ALLOWED_DOCS>` with absolute paths.

### ChatGPT and Codex
1. Put a copy of the rules from `examples/mcp/codex-agents-snippet.md` in your repository `AGENTS.md`.
2. If you use the Codex CLI, add the `[mcp_servers.asd-ste100]` section to `~/.codex/config.toml`.
3. Replace `<PATH_TO_SKILL>` and `<PATH_TO_ALLOWED_DOCS>` with absolute paths.

### LM Studio
1. Open LM Studio and open `~/.lmstudio/mcp.json` in the MCP configuration menu.
2. Merge `examples/mcp/lm-studio.mcp.json` into `mcpServers`.
3. Replace `<PATH_TO_SKILL>` and `<PATH_TO_ALLOWED_DOCS>` with absolute paths.

## 5. Smoke Tests

1. Run the CLI validator on `tests/sample.md` (gives JSON output and exit code `1`):
   ```bash
   python3 scripts/validate_ste.py tests/sample.md --json
   ```
2. Run a disk-free check from standard input (`stdin`):
   ```bash
   printf "Click Save.\n" | python3 scripts/validate_ste.py - --mode procedure --json
   ```
3. Run the MCP `initialize` and `tools/list` check with `stdio`:
   ```bash
   printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"test","version":"1.0"}}}\n{"jsonrpc":"2.0","method":"notifications/initialized","params":{}}\n{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}\n' | python3 mcp_server.py
   ```
   Make sure that `stdout` contains only correct JSON-RPC lines.
