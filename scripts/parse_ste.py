#!/usr/bin/env python3
"""Parse Part 2 (Dictionary) of ASD-STE100_ISSUE9.pdf into data/ste-dict.json.

One-time extraction script using pdfplumber. Outputs lowercase headwords mapped to:
  {
    "status": "approved" | "unapproved",
    "pos": [...],
    "alternatives": [...],
    "note": "..."
  }
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

try:
    import pdfplumber
except ImportError:
    sys.exit("Error: pdfplumber is required for scripts/parse_ste.py. Install with: pip install pdfplumber")


DICT_START_PAGE = 149  # Page 2-1-A1 (1-based PDF page)
DICT_END_PAGE = 434    # Page 2-1-Y2 (1-based PDF page)

POS_PATTERN = re.compile(r"\((n|v|adj|adv|pron|art|prep|conj|con|prefix)\)")
HEAD_PARSE_RE = re.compile(
    r"^(?P<head>.*?)\s*\((?P<pos>n|v|adj|adv|pron|art|prep|conj|con|prefix)\)\s*,?\s*(?P<forms>.*)$"
)
# Soft hyphen wraps in long uppercase headwords in Column 1 (excludes DE-ENERGIZE which has no space)
SOFT_HYPHEN_RE = re.compile(r"\b([A-Z]{4,})-\s+([A-Z]{3,})\b")
SOFT_HYPHEN_TEXT_RE = re.compile(r"([A-Za-z]{3,})-\s+([a-z]{2,})\b")


def clean_spaces(text: str) -> str:
    text = text.replace("\ufffd", "-").replace("…", "...")
    text = SOFT_HYPHEN_RE.sub(r"\1\2", text)
    text = SOFT_HYPHEN_TEXT_RE.sub(r"\1\2", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_headwords(raw_head: str) -> tuple[list[str], bool]:
    """Return (lowercase_headwords, is_approved) from Column 1 headword text."""
    raw_head = clean_spaces(raw_head)
    letters = [ch for ch in raw_head if ch.isalpha()]
    # Exclude parenthetical "(or ...)" connector letters when checking uppercase approval
    main_part = re.sub(r"\(\s*or\s+", "(", raw_head)
    main_letters = [ch for ch in main_part if ch.isalpha()]
    is_approved = bool(letters) and all(ch.isupper() for ch in main_letters)

    # Handle "MATT (or MATTE)"
    m_or = re.match(r"^([A-Za-z-]+)\s*\(\s*or\s+([A-Za-z-]+)\s*\)$", raw_head, flags=re.IGNORECASE)
    if m_or:
        return [m_or.group(1).lower(), m_or.group(2).lower()], is_approved

    # Handle index-inverted phrases like "chance (by chance)" or "case (in case of)"
    # and optional-word entries like "prevent (from)", "provided (that)", "so (that)"
    m_paren = re.match(r"^([A-Za-z-]+)\s*\(\s*([^)]+?)\s*\)$", raw_head)
    if m_paren:
        base, inner = m_paren.group(1).strip().lower(), clean_spaces(m_paren.group(2)).lower()
        if " " in inner:
            # Multi-word phrase inside parens is the actual expression (e.g., "by chance", "at least")
            return [inner], is_approved
        # Single word in parens is a continuation word (e.g., "prevent (from)" -> "prevent from",
        # "provided (that)" -> "provided that", "so (that)" -> "so that")
        return [f"{base} {inner}"], is_approved

    return [raw_head.lower()], is_approved


def split_band_if_multiple_entries(band_words: list[dict], c1_max: float, y0: float, y1: float) -> list[tuple[float, float]]:
    """Split a vertical band if two entries lacked a Column-1 divider rect (e.g. page 303)."""
    c1_bold = [w for w in band_words if w["x0"] < c1_max and "Bold" in w["fontname"]]
    if not c1_bold:
        return [(y0, y1)]

    # Group c1_bold words into lines by top coordinate
    lines: list[list[dict]] = []
    for w in sorted(c1_bold, key=lambda x: (x["top"], x["x0"])):
        if not lines or abs(w["top"] - lines[-1][0]["top"]) > 3.0:
            lines.append([w])
        else:
            lines[-1].append(w)

    pos_line_indices = [
        idx for idx, ln in enumerate(lines)
        if POS_PATTERN.search(" ".join(w["text"] for w in ln))
    ]
    if len(pos_line_indices) <= 1:
        return [(y0, y1)]

    # Find start line of each subsequent entry after the first POS line
    boundaries = [y0]
    for second_pos_idx in pos_line_indices[1:]:
        # Walk backwards if headword wrapped onto the line immediately above its (pos) tag
        start_idx = second_pos_idx
        ln_txt = " ".join(w["text"] for w in lines[second_pos_idx]).strip()
        if POS_PATTERN.match(ln_txt) and start_idx > pos_line_indices[0] + 1:
            start_idx -= 1
        boundaries.append(lines[start_idx][0]["top"] - 1.0)
    boundaries.append(y1)
    return list(zip(boundaries[:-1], boundaries[1:]))


def extract_raw_rows(pdf_path: Path) -> list[dict]:
    """Extract all raw dictionary rows across Part 2 of ASD-STE100_ISSUE9.pdf."""
    raw_rows: list[dict] = []

    with pdfplumber.open(pdf_path) as pdf:
        for pno in range(DICT_START_PAGE, min(DICT_END_PAGE, len(pdf.pages)) + 1):
            page = pdf.pages[pno - 1]
            words = page.extract_words(extra_attrs=["fontname", "size"])
            full_text = " ".join(w["text"] for w in words)
            if "Blank Page" in full_text:
                continue

            hdr_word = next((w for w in words if w["text"] == "Word" and w["top"] < 85), None)
            hdr_app = next((w for w in words if w["text"] == "Approved" and w["top"] < 85), None)
            hdr_ste = next((w for w in words if w["text"] == "STE" and w["top"] < 85), None)
            hdr_non = next((w for w in words if w["text"] == "Non-STE" and w["top"] < 85), None)
            if not (hdr_word and hdr_app and hdr_ste and hdr_non):
                continue

            c1_max = hdr_app["x0"] - 3.0
            c2_x0 = hdr_app["x0"]
            c2_max = hdr_ste["x0"] - 3.0

            thin_rects = [
                r for r in page.rects
                if (r["bottom"] - r["top"]) < 2.5
                and (r["x1"] - r["x0"]) > 80.0
                and 85.0 <= r["top"] <= 720.0
            ]
            col1_rules = sorted(
                set([88.0] + [round(r["top"], 1) for r in thin_rects if r["x0"] < hdr_word["x0"] + 5] + [718.0])
            )
            all_sub_rules = sorted(set(round(r["top"], 1) for r in thin_rects))

            # Expand any band that contains more than one entry
            bands: list[tuple[float, float]] = []
            for by0, by1 in zip(col1_rules[:-1], col1_rules[1:]):
                b_words = [w for w in words if by0 - 0.5 <= w["top"] < by1 - 0.5 and 88.5 <= w["top"] <= 718.0]
                bands.extend(split_band_if_multiple_entries(b_words, c1_max, by0, by1))

            for y0, y1 in bands:
                bw = [w for w in words if y0 - 0.5 <= w["top"] < y1 - 0.5 and 88.5 <= w["top"] <= 718.0]
                if not bw:
                    continue

                c1_bold = [w for w in bw if w["x0"] < c1_max and "Bold" in w["fontname"]]
                c1_reg = [w for w in bw if w["x0"] < c1_max and "Bold" not in w["fontname"]]
                c2_words = [w for w in bw if c1_max <= w["x0"] < c2_max]

                # Split Column 2 into sub-cells using any horizontal rule in (y0, y1)
                sub_ys = [y0] + [ry for ry in all_sub_rules if y0 + 2.0 < ry < y1 - 2.0] + [y1]
                c2_cells: list[dict] = []
                for sy0, sy1 in zip(sub_ys[:-1], sub_ys[1:]):
                    cell_w = [w for w in c2_words if sy0 - 0.5 <= w["top"] < sy1 - 0.5]
                    if not cell_w:
                        continue
                    # Separate regular left-aligned lines from indented lightbulb help lines (indented > 20pt)
                    lines_map: list[list[dict]] = []
                    for w in sorted(cell_w, key=lambda x: (x["top"], x["x0"])):
                        if not lines_map or abs(w["top"] - lines_map[-1][0]["top"]) > 3.0:
                            lines_map.append([w])
                        else:
                            lines_map[-1].append(w)

                    main_lines: list[str] = []
                    help_lines: list[str] = []
                    for ln in lines_map:
                        ln_str = " ".join(w["text"] for w in ln)
                        if (ln[0]["x0"] - c2_x0) > 20.0:
                            help_lines.append(ln_str)
                        else:
                            main_lines.append(ln_str)
                    if main_lines:
                        c2_cells.append({"kind": "main", "text": clean_spaces(" ".join(main_lines))})
                    if help_lines:
                        c2_cells.append({"kind": "help", "text": clean_spaces(" ".join(help_lines))})

                c1_bold_txt = clean_spaces(" ".join(w["text"] for w in c1_bold))
                c1_reg_txt = clean_spaces(" ".join(w["text"] for w in c1_reg))

                if c1_bold_txt:
                    raw_rows.append({
                        "page": pno,
                        "c1_bold": c1_bold_txt,
                        "c1_help": c1_reg_txt,
                        "c2_cells": c2_cells,
                    })
                elif raw_rows:
                    if c1_reg_txt:
                        prev_help = raw_rows[-1]["c1_help"]
                        raw_rows[-1]["c1_help"] = f"{prev_help} {c1_reg_txt}".strip()
                    raw_rows[-1]["c2_cells"].extend(c2_cells)

    return raw_rows


def is_alternative_text(text: str) -> bool:
    """Check whether a Column-2 cell represents an STE alternative (predominantly uppercase)."""
    # Strip POS tags like (v), (adj), (prep), (conj), [TN], [TV]
    stripped = re.sub(r"\((?:n|v|adj|adv|pron|art|prep|conj|con|TN|TV)\)", "", text)
    stripped = re.sub(r"\[(?:TN|TV)\]", "", stripped)
    letters = [ch for ch in stripped if ch.isalpha()]
    if not letters:
        return False
    upper_ratio = sum(1 for ch in letters if ch.isupper()) / len(letters)
    return upper_ratio >= 0.75


def build_dictionary(raw_rows: list[dict]) -> tuple[dict[str, dict], dict[str, int]]:
    """Convert raw extracted rows into the lowercase-headword dictionary + stats."""
    parsed_items: list[dict] = []
    approved_row_count = 0
    unapproved_row_count = 0

    for row in raw_rows:
        c1 = row["c1_bold"]
        m = HEAD_PARSE_RE.match(c1)
        if m:
            raw_head = m.group("head").strip()
            pos = m.group("pos").lower()
            if pos == "con":
                pos = "conj"
            forms = clean_spaces(m.group("forms").strip(" ,"))
        else:
            raw_head = c1
            pos = "phrase"
            forms = ""

        headwords, is_approved = normalize_headwords(raw_head)
        if is_approved:
            approved_row_count += 1
        else:
            unapproved_row_count += 1

        alternatives: list[str] = []
        notes: list[str] = []

        if forms:
            notes.append(f"Forms: {forms}")
        if row["c1_help"]:
            notes.append(row["c1_help"])

        for cell in row["c2_cells"]:
            txt = cell["text"]
            if not txt:
                continue
            if cell["kind"] == "help":
                notes.append(txt)
            elif not is_approved:
                if is_alternative_text(txt):
                    if txt not in alternatives:
                        alternatives.append(txt)
                else:
                    notes.append(txt)
            else:
                # Approved entry: main cells are definitions, EXCEPT Category-2 restricted-meaning alternatives
                if is_alternative_text(txt):
                    if txt not in alternatives:
                        alternatives.append(txt)
                else:
                    notes.append(txt)

        for hw in headwords:
            parsed_items.append({
                "headword": hw,
                "status": "approved" if is_approved else "unapproved",
                "pos": pos,
                "alternatives": alternatives,
                "note": "; ".join(notes),
            })

    # Group by lowercase headword
    grouped: dict[str, list[dict]] = {}
    for item in parsed_items:
        grouped.setdefault(item["headword"], []).append(item)

    ste_dict: dict[str, dict] = {}
    for hw in sorted(grouped.keys()):
        items = grouped[hw]
        app_items = [it for it in items if it["status"] == "approved"]
        unapp_items = [it for it in items if it["status"] == "unapproved"]

        if app_items:
            status = "approved"
            pos_list = list(dict.fromkeys(it["pos"] for it in app_items))
            alts = list(dict.fromkeys(a for it in items for a in it["alternatives"]))
            note_parts = [f"({it['pos']}) {it['note']}" if len(items) > 1 and it["note"] else it["note"] for it in app_items if it["note"]]
            for uit in unapp_items:
                u_alt = ", ".join(uit["alternatives"]) if uit["alternatives"] else (uit["note"] or "avoid")
                note_parts.append(f"Unapproved as ({uit['pos']}): use {u_alt}")
            note = " | ".join(dict.fromkeys(p for p in note_parts if p))
        else:
            status = "unapproved"
            pos_list = list(dict.fromkeys(it["pos"] for it in unapp_items))
            alts = list(dict.fromkeys(a for it in unapp_items for a in it["alternatives"]))
            note_parts = [f"({it['pos']}) {it['note']}" if len(unapp_items) > 1 and it["note"] else it["note"] for it in unapp_items if it["note"]]
            note = " | ".join(dict.fromkeys(p for p in note_parts if p))

        ste_dict[hw] = {
            "status": status,
            "pos": pos_list,
            "alternatives": alts,
            "note": note,
        }

    stats = {
        "raw_total_rows": len(raw_rows),
        "raw_approved_rows": approved_row_count,
        "raw_unapproved_rows": unapproved_row_count,
        "total_headwords": len(ste_dict),
        "approved_headwords": sum(1 for v in ste_dict.values() if v["status"] == "approved"),
        "unapproved_headwords": sum(1 for v in ste_dict.values() if v["status"] == "unapproved"),
    }
    return ste_dict, stats


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Parse ASD-STE100 Issue 9 dictionary from PDF into JSON.")
    parser.add_argument(
        "--pdf",
        type=Path,
        default=repo_root / "ASD-STE100_ISSUE9.pdf",
        help="Path to ASD-STE100_ISSUE9.pdf",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=repo_root / "data" / "ste-dict.json",
        help="Output JSON path (default: data/ste-dict.json)",
    )
    args = parser.parse_args()

    if not args.pdf.exists():
        sys.exit(f"Error: PDF not found at {args.pdf}")

    raw_rows = extract_raw_rows(args.pdf)
    ste_dict, stats = build_dictionary(raw_rows)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as f:
        json.dump(ste_dict, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print("=== ASD-STE100 Issue 9 Dictionary Parse Summary ===")
    print(f"Output file          : {args.out}")
    print(f"Raw Part 2 table rows: {stats['raw_total_rows']} "
          f"(approved: {stats['raw_approved_rows']}, unapproved: {stats['raw_unapproved_rows']})")
    print(f"Unique JSON headwords: {stats['total_headwords']}")
    print(f"  Approved count     : {stats['approved_headwords']}")
    print(f"  Unapproved count   : {stats['unapproved_headwords']}")

    print("\n--- 5 Sample Approved Entries ---")
    sample_approved_keys = [k for k in ["activate", "abrasive", "give", "wide", "work"] if k in ste_dict]
    for k in sample_approved_keys[:5]:
        print(f"  {k!r}: {json.dumps(ste_dict[k], ensure_ascii=False)}")

    print("\n--- 5 Sample Unapproved Entries ---")
    sample_unapproved_keys = [k for k in ["abandon", "acceptable", "ensure", "utilize", "verify"] if k in ste_dict]
    for k in sample_unapproved_keys[:5]:
        print(f"  {k!r}: {json.dumps(ste_dict[k], ensure_ascii=False)}")


if __name__ == "__main__":
    main()
