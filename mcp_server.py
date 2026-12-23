#!/usr/bin/env python3
"""Sandboxed stdio FastMCP server for ASD-STE100 Issue 9 validation.

Exposes:
  - validate_ste(file_path, mode="procedure", vocab_path=None)
  - validate_ste_text(text, mode="procedure", vocab_path=None)

Environment Variables:
  - STE_ALLOWED_DIRS: OS-pathsep-delimited list of directories permitted for
    file_path and vocab_path access (defaults to this skill folder).
  - STE_MAX_TEXT_BYTES: Maximum UTF-8 payload/file size in bytes (default: 262144).

All logging goes strictly to stderr so stdout remains pure JSON-RPC.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Any

# Force all Python and third-party logging onto stderr before importing MCP
logging.basicConfig(
    level=logging.WARNING,
    format="[asd-ste100-mcp] %(levelname)s: %(message)s",
    stream=sys.stderr,
    force=True,
)
logger = logging.getLogger("asd-ste100-mcp")

SKILL_ROOT = Path(__file__).resolve().parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import validate_ste as ste_validator  # noqa: E402

# Support mcp v1.x (FastMCP), mcp v2.x (MCPServer), and standalone fastmcp
try:
    from mcp.server.fastmcp import FastMCP  # type: ignore[import-not-found]
except ImportError:
    try:
        from mcp.server.mcpserver import MCPServer as FastMCP  # type: ignore[import-not-found]
    except ImportError:
        try:
            from fastmcp import FastMCP  # type: ignore[import-not-found]
        except ImportError as exc:
            sys.stderr.write(
                "Error: Python 'mcp' package is required. Install with: pip install mcp\n"
            )
            raise SystemExit(1) from exc

VALID_MODES = ("procedure", "descriptive")
DEFAULT_MAX_TEXT_BYTES = 262_144  # 256 KiB
DICT_PATH = SKILL_ROOT / "data" / "ste-dict.json"
DEFAULT_VOCAB_PATH = SKILL_ROOT / "project-terms.yaml"

# Lazy-loaded dictionary cache so startup and tool calls stay fast
_DICT_CACHE: tuple[
    dict[str, dict],
    set[str],
    list[tuple[tuple[str, ...], str]],
    dict[str, dict[str, str]],
] | None = None


def _get_max_text_bytes() -> int:
    raw = os.environ.get("STE_MAX_TEXT_BYTES", "").strip()
    if not raw:
        return DEFAULT_MAX_TEXT_BYTES
    try:
        val = int(raw)
        return val if val > 0 else DEFAULT_MAX_TEXT_BYTES
    except ValueError:
        logger.warning("Invalid STE_MAX_TEXT_BYTES=%r; using default %d", raw, DEFAULT_MAX_TEXT_BYTES)
        return DEFAULT_MAX_TEXT_BYTES


def _get_allowed_dirs() -> list[Path]:
    """Resolve STE_ALLOWED_DIRS (or default to SKILL_ROOT)."""
    raw = os.environ.get("STE_ALLOWED_DIRS", "").strip()
    if not raw:
        return [SKILL_ROOT.resolve(strict=True)]

    dirs: list[Path] = []
    for part in raw.split(os.pathsep):
        cleaned = part.strip()
        if not cleaned:
            continue
        try:
            resolved_dir = Path(cleaned).expanduser().resolve(strict=True)
            if resolved_dir.is_dir():
                dirs.append(resolved_dir)
            else:
                logger.warning("STE_ALLOWED_DIRS entry is not a directory: %s", cleaned)
        except OSError:
            logger.warning("STE_ALLOWED_DIRS entry does not exist: %s", cleaned)
    return dirs


def _reject(error_code: str, message: str) -> dict[str, Any]:
    return {
        "ok": False,
        "error": error_code,
        "message": message,
    }


def _resolve_sandboxed_file(
    raw_path: str,
    param_name: str,
    allowed_dirs: list[Path],
    max_bytes: int,
) -> tuple[Path | None, dict[str, Any] | None]:
    """Resolve raw_path strictly and enforce containment inside allowed_dirs."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None, _reject("invalid_path", f"Rejected: {param_name} must be a non-empty path.")
    if "\x00" in raw_path:
        return None, _reject("invalid_path", f"Rejected: {param_name} contains a null byte.")
    if not allowed_dirs:
        return None, _reject(
            "no_allowed_dirs",
            "Rejected: STE_ALLOWED_DIRS contains no valid existing directories.",
        )

    candidate = Path(raw_path).expanduser()
    # Non-strict check prevents leaking file existence outside STE_ALLOWED_DIRS
    pre_resolved = candidate.resolve(strict=False)
    pre_inside = any(pre_resolved.is_relative_to(base) for base in allowed_dirs)

    try:
        resolved = candidate.resolve(strict=True)
    except FileNotFoundError:
        if not pre_inside:
            return None, _reject(
                "path_not_allowed",
                f"Rejected: {param_name} is outside STE_ALLOWED_DIRS.",
            )
        return None, _reject("file_not_found", f"Rejected: {param_name} does not exist.")
    except OSError as exc:
        return None, _reject("invalid_path", f"Rejected: cannot resolve {param_name} ({exc}).")

    if not any(resolved.is_relative_to(base) for base in allowed_dirs):
        return None, _reject(
            "path_not_allowed",
            f"Rejected: {param_name} resolves outside STE_ALLOWED_DIRS.",
        )

    if not resolved.is_file():
        return None, _reject("not_a_file", f"Rejected: {param_name} must point to a regular file.")

    try:
        size = resolved.stat().st_size
    except OSError as exc:
        return None, _reject("io_error", f"Rejected: cannot stat {param_name} ({exc}).")

    if size > max_bytes:
        return None, _reject(
            "payload_too_large",
            f"Rejected: {param_name} size ({size} bytes) exceeds limit ({max_bytes} bytes).",
        )

    return resolved, None


def _get_dictionary() -> tuple[
    dict[str, dict],
    set[str],
    list[tuple[tuple[str, ...], str]],
    dict[str, dict[str, str]],
]:
    global _DICT_CACHE
    if _DICT_CACHE is None:
        if not DICT_PATH.exists():
            raise FileNotFoundError(
                f"STE dictionary not found at {DICT_PATH}. Run scripts/parse_ste.py first."
            )
        _DICT_CACHE = ste_validator.load_ste_dictionary(DICT_PATH)
    return _DICT_CACHE


def _resolve_vocab(
    vocab_path: str | None,
    allowed_dirs: list[Path],
    max_bytes: int,
) -> tuple[Path | None, dict[str, Any] | None]:
    if vocab_path is None or vocab_path == "":
        return (DEFAULT_VOCAB_PATH if DEFAULT_VOCAB_PATH.exists() else None), None
    return _resolve_sandboxed_file(vocab_path, "vocab_path", allowed_dirs, max_bytes)


mcp = FastMCP("asd-ste100-issue9")


@mcp.tool()
def validate_ste(
    file_path: str,
    mode: str = "procedure",
    vocab_path: str | None = None,
) -> dict[str, Any]:
    """Validate a Markdown or text file inside STE_ALLOWED_DIRS against ASD-STE100 Issue 9."""
    if mode not in VALID_MODES:
        return _reject("invalid_mode", f"Rejected: mode must be one of {VALID_MODES}.")

    max_bytes = _get_max_text_bytes()
    allowed_dirs = _get_allowed_dirs()

    target, err = _resolve_sandboxed_file(file_path, "file_path", allowed_dirs, max_bytes)
    if err is not None or target is None:
        return err or _reject("invalid_path", "Rejected: invalid file_path.")

    resolved_vocab, vocab_err = _resolve_vocab(vocab_path, allowed_dirs, max_bytes)
    if vocab_err is not None:
        return vocab_err

    try:
        raw_text = target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return _reject("encoding_error", "Rejected: file_path must be valid UTF-8 text.")
    except OSError as exc:
        return _reject("io_error", f"Rejected: failed to read file_path ({exc}).")

    try:
        ste_dict, approved_forms, multiword_unapproved, mixed_pos_map = _get_dictionary()
    except FileNotFoundError as exc:
        return _reject("dictionary_missing", str(exc))

    allowed_words, noun_terms, multiword_terms = ste_validator.parse_simple_yaml_vocab(resolved_vocab)
    violations = ste_validator.validate_content(
        raw_text=raw_text,
        ste_dict=ste_dict,
        approved_forms=approved_forms,
        multiword_unapproved=multiword_unapproved,
        mixed_pos_map=mixed_pos_map,
        allowed_words=allowed_words,
        noun_terms=noun_terms,
        multiword_terms=multiword_terms,
        mode=mode,
    )
    return ste_validator.build_report(
        source_label=str(target),
        mode=mode,
        vocab_path=resolved_vocab,
        violations=violations,
    )


@mcp.tool()
def validate_ste_text(
    text: str,
    mode: str = "procedure",
    vocab_path: str | None = None,
) -> dict[str, Any]:
    """Validate an in-memory Markdown or plain-text snippet against ASD-STE100 Issue 9 without touching disk."""
    if mode not in VALID_MODES:
        return _reject("invalid_mode", f"Rejected: mode must be one of {VALID_MODES}.")

    if not isinstance(text, str) or not text.strip():
        return _reject("empty_text", "Rejected: text payload must not be empty or whitespace-only.")

    max_bytes = _get_max_text_bytes()
    encoded_len = len(text.encode("utf-8"))
    if encoded_len > max_bytes:
        return _reject(
            "payload_too_large",
            f"Rejected: text size ({encoded_len} bytes) exceeds limit ({max_bytes} bytes).",
        )

    allowed_dirs = _get_allowed_dirs()
    resolved_vocab, vocab_err = _resolve_vocab(vocab_path, allowed_dirs, max_bytes)
    if vocab_err is not None:
        return vocab_err

    try:
        ste_dict, approved_forms, multiword_unapproved, mixed_pos_map = _get_dictionary()
    except FileNotFoundError as exc:
        return _reject("dictionary_missing", str(exc))

    allowed_words, noun_terms, multiword_terms = ste_validator.parse_simple_yaml_vocab(resolved_vocab)
    violations = ste_validator.validate_content(
        raw_text=text,
        ste_dict=ste_dict,
        approved_forms=approved_forms,
        multiword_unapproved=multiword_unapproved,
        mixed_pos_map=mixed_pos_map,
        allowed_words=allowed_words,
        noun_terms=noun_terms,
        multiword_terms=multiword_terms,
        mode=mode,
    )
    return ste_validator.build_report(
        source_label="<text>",
        mode=mode,
        vocab_path=resolved_vocab,
        violations=violations,
    )


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
