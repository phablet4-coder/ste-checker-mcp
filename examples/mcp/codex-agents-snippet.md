# ASD-STE100 Issue 9 Documentation Rule (Codex and ChatGPT)

When you write or change technical documentation, obey `<PATH_TO_SKILL>/SKILL.md`.

## Core Constraints
- Maximum 20 words in each procedure sentence (`--mode procedure`).
- Maximum 25 words in each descriptive sentence (`--mode descriptive`).
- Use active voice, imperative verbs, simple tenses, and maximum 3-word noun clusters.
- Do not use semicolons or contractions.
- Use STE-approved words or permitted terms in `<PATH_TO_SKILL>/project-terms.yaml`.

## Mandatory Validation
Run the validator on each changed document in `<PATH_TO_ALLOWED_DOCS>` and correct all errors:

```bash
python3 <PATH_TO_SKILL>/scripts/validate_ste.py <target-doc.md> --vocab <PATH_TO_SKILL>/project-terms.yaml --mode procedure --json
```

For raw text checks without temporary documents on disk, pipe text to `-`:

```bash
printf "Open the configuration.\n" | python3 <PATH_TO_SKILL>/scripts/validate_ste.py - --vocab <PATH_TO_SKILL>/project-terms.yaml --mode procedure --json
```

## Optional Codex MCP Server (`~/.codex/config.toml`)

```toml
[mcp_servers.asd-ste100]
command = "python3"
args = ["<PATH_TO_SKILL>/mcp_server.py"]
env = { STE_ALLOWED_DIRS = "<PATH_TO_SKILL>:<PATH_TO_ALLOWED_DOCS>" }
```
