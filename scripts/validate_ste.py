#!/usr/bin/env python3
"""ASD-STE100 Issue 9 Local Validator (Python 3 standard library only).

Usage:
  python3 scripts/validate_ste.py <file.md|file.txt|-> [--vocab project-terms.yaml] [--mode procedure|descriptive] [--ignore-examples] [--json]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SKIP_TOKEN = "__STE_SKIP__"

# Common contractions mapped to STE-compliant expansions
CONTRACTIONS: dict[str, str] = {
    "ain't": "is not / are not",
    "aren't": "are not",
    "can't": "cannot",
    "couldn't": "could not",
    "didn't": "did not",
    "doesn't": "does not",
    "don't": "do not",
    "hadn't": "had not",
    "hasn't": "has not",
    "haven't": "have not",
    "he'd": "he would / he had",
    "he'll": "he will",
    "he's": "he is",
    "here's": "here is",
    "how's": "how is",
    "i'd": "I would / I had",
    "i'll": "I will",
    "i'm": "I am",
    "i've": "I have",
    "isn't": "is not",
    "it'd": "it would",
    "it'll": "it will",
    "it's": "it is",
    "let's": "let us",
    "mightn't": "might not",
    "mustn't": "must not",
    "needn't": "need not",
    "shan't": "shall not",
    "she'd": "she would / she had",
    "she'll": "she will",
    "she's": "she is",
    "shouldn't": "should not",
    "that'll": "that will",
    "that's": "that is",
    "there'll": "there will",
    "there's": "there is",
    "they'd": "they would / they had",
    "they'll": "they will",
    "they're": "they are",
    "they've": "they have",
    "wasn't": "was not",
    "we'd": "we would / we had",
    "we'll": "we will",
    "we're": "we are",
    "we've": "we have",
    "weren't": "were not",
    "what's": "what is",
    "where's": "where is",
    "who's": "who is",
    "won't": "will not",
    "wouldn't": "would not",
    "you'd": "you would / you had",
    "you'll": "you will",
    "you're": "you are",
    "you've": "you have",
}

# Words ending in -ed/-en that are adjectives/nouns/adverbs rather than passive participles
NON_PARTICIPLE_ED_EN = {
    "bed", "between", "even", "fifteen", "fourteen", "garden", "golden", "green",
    "hundred", "keen", "linen", "men", "need", "nineteen", "often", "omen", "open",
    "oven", "pollen", "red", "screen", "seed", "seven", "seventeen", "shed", "sixteen",
    "sled", "speed", "specimen", "sudden", "teen", "ten", "then", "thirteen", "token",
    "unwanted", "weed", "when", "women", "wooden",
}

# Determiners, articles, possessives, and prepositions that introduce a noun phrase
NOUN_INTRODUCERS = {
    "a", "an", "the", "this", "that", "these", "those", "my", "your", "our", "their", "its",
    "his", "her", "each", "every", "any", "some", "no", "one", "two", "three", "four", "five",
    "six", "seven", "eight", "nine", "ten", "first", "second", "third",
    "of", "in", "on", "at", "for", "with", "from", "by", "into", "during", "after", "before",
    "without", "under", "over", "between", "through", "thru", "until", "per", "about", "around",
    "above", "below", "near", "behind", "against", "along", "across",
}

# Words that trigger a base-form verb immediately after them
VERB_TRIGGERS = {
    "to", "can", "cannot", "could", "will", "would", "must", "shall", "should", "may", "might",
    "do", "does", "did", "not", "never", "please", "always", "let",
}

SUBJECT_PRONOUNS = {"i", "you", "we", "they", "he", "she", "who"}

FINITE_AUX_AFTER_SUBJECT = {
    "is", "are", "was", "were", "be", "been", "has", "have", "had",
    "can", "cannot", "could", "will", "would", "must", "shall", "should", "may", "might",
    "does", "do", "did",
}

# Function words, determiners, modals, common verbs, and adjectives that break noun clusters
NON_NOUN_CLUSTER_WORDS = {
    # Articles & determiners
    "a", "an", "the", "this", "that", "these", "those", "my", "your", "our", "their", "its",
    "all", "any", "both", "each", "either", "every", "few", "many", "more", "most", "much",
    "neither", "no", "none", "one", "other", "another", "several", "some", "such", "two", "three",
    "four", "five", "six", "seven", "eight", "nine", "ten", "first", "second", "third",
    # Prepositions
    "about", "above", "across", "after", "against", "along", "among", "around", "as", "at",
    "before", "behind", "below", "beneath", "beside", "between", "beyond", "by", "down",
    "during", "except", "for", "from", "in", "inside", "into", "like", "near", "of", "off",
    "on", "onto", "out", "outside", "over", "past", "per", "plus", "since", "through", "thru",
    "throughout", "till", "to", "toward", "towards", "under", "underneath", "until", "up",
    "upon", "via", "with", "within", "without",
    # Conjunctions & relative words
    "although", "and", "because", "but", "how", "if", "nor", "or", "so", "than", "though",
    "unless", "when", "whenever", "where", "whereas", "wherever", "whether", "which", "while",
    "whilst", "who", "whom", "whose", "why", "yet",
    # Pronouns
    "he", "her", "hers", "him", "himself", "his", "i", "it", "itself", "me", "mine",
    "myself", "nothing", "ourselves", "she", "something", "them", "themselves", "there",
    "they", "us", "we", "what", "whatever", "whichever", "whoever", "you", "yours", "yourself",
    # Auxiliaries, modals & very common verbs
    "am", "are", "be", "been", "being", "can", "cannot", "could", "did", "do", "does",
    "doing", "done", "get", "gets", "got", "had", "has", "have", "having", "is", "keep",
    "keeps", "let", "make", "makes", "may", "might", "must", "need", "needs", "put", "puts",
    "run", "runs", "set", "sets", "shall", "should", "take", "takes", "use", "uses", "used",
    "using", "was", "were", "will", "would",
    # Common non-nominal adjectives/modifiers
    "active", "allowed", "applicable", "approved", "available", "bad", "big", "clean",
    "clear", "common", "complex", "consecutive", "consistent", "correct", "current", "custom",
    "default", "descriptive", "different", "direct", "domain", "empty", "exact", "extra",
    "false", "full", "general", "global", "good", "high", "hot", "human", "identical",
    "immediate", "imperative", "important", "incorrect", "initial", "inline", "intentional",
    "internal", "invalid", "large", "last", "latest", "left", "local", "logical", "long",
    "low", "main", "mandatory", "manual", "maximum", "minimum", "missing", "multiple",
    "necessary", "negative", "new", "next", "normal", "old", "only", "open", "optional",
    "original", "passive", "permitted", "physical", "plain", "positive", "possible",
    "previous", "primary", "private", "proper", "public", "quick", "raw", "ready", "real",
    "remaining", "remote", "required", "right", "safe", "same", "satisfactory", "secondary",
    "separate", "short", "simple", "simultaneous", "single", "slow", "small", "special",
    "specific", "specified", "stable", "standard", "static", "strong", "sufficient", "sure",
    "technical", "temporary", "total", "true", "typical", "unable", "unapproved", "unique",
    "unknown", "unusual", "upper", "usual", "valid", "vertical", "visible", "visual", "warm",
    "whole", "wide", "wrong",
}

FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
INLINE_CODE_RE = re.compile(r"(`+)([^`]+?)\1")
MD_LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)]+\)")
REF_DEF_RE = re.compile(r"^\s*\[[^\]]+\]:\s*\S+")
AUTOLINK_URL_RE = re.compile(r"<https?://[^>]+>")
BARE_URL_RE = re.compile(r"https?://[^\s)>\]\"']+")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->")
HTML_ENTITY_RE = re.compile(r"&[A-Za-z0-9#]+;")
QUOTED_EXAMPLE_RE = re.compile(r'(?:"[^"\n]+"|“[^”\n]+”)')
PAREN_QUOTED_GROUP_RE = re.compile(r'\([^)\n]*(?:"[^"\n]+"|“[^”\n]+”)[^)\n]*\)')
PAREN_EXAMPLE_RE = re.compile(r"\((?:for example\b|e\.g\.\b|not\s+)[^)\n]*\)", flags=re.IGNORECASE)
ANTI_EXAMPLE_LINE_RE = re.compile(r"^\s*(?:[-*+]\s+)?(?:Non-STE|Do not write|Bad|Incorrect)\s*:", flags=re.IGNORECASE)
BLOCK_START_RE = re.compile(r"^\s*(?:#{1,6}\s+|[-*+]\s+|\d+[.)]\s+|>\s+|\|)")
LIST_OR_HEADING_PREFIX_RE = re.compile(r"^\s*(?:#{1,6}\s+|>\s+|(?:[-*+]|\d+[.)])\s+)+")
WORD_TOKEN_RE = re.compile(
    rf"{SKIP_TOKEN}|[A-Za-z0-9]+(?:[-'’][A-Za-z0-9]+)*|[.;:!?(),/]"
)
UNAPPROVED_POS_NOTE_RE = re.compile(r"Unapproved as \(([^)]+)\):\s*use\s*([^|]+)")


def parse_simple_yaml_vocab(vocab_path: Path | None) -> tuple[set[str], set[str], list[tuple[str, ...]]]:
    """Parse project-terms.yaml using only Python stdlib.

    Returns:
      allowed_words: lowercase single-word terms (including basic inflections)
      noun_terms: lowercase single-word technical nouns
      multiword_terms: list of lowercase word tuples for multi-word terms (longest first)
    """
    allowed_words: set[str] = set()
    noun_terms: set[str] = set()
    multiword_terms: list[tuple[str, ...]] = []

    if not vocab_path or not vocab_path.exists():
        return allowed_words, noun_terms, multiword_terms

    current_section = ""
    for raw_line in vocab_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line in ("---", "..."):
            continue
        if line.startswith("```"):
            continue
        if not line.startswith("-") and ":" in line:
            current_section = line.split(":", 1)[0].strip().lower()
            continue
        if line.startswith("-"):
            item = line[1:].strip()
            if " #" in item:
                item = item.split(" #", 1)[0].strip()
            if (item.startswith('"') and item.endswith('"')) or (item.startswith("'") and item.endswith("'")):
                item = item[1:-1].strip()
            if not item:
                continue
            low = item.lower()
            parts = tuple(re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", low))
            if len(parts) > 1:
                multiword_terms.append(parts)
            elif len(parts) == 1:
                w = parts[0]
                allowed_words.add(w)
                if "verb" in current_section:
                    allowed_words.update(_regular_verb_forms(w))
                else:
                    noun_terms.add(w)
                    allowed_words.update(_regular_noun_plurals(w))

    multiword_terms.sort(key=len, reverse=True)
    return allowed_words, noun_terms, multiword_terms


def _regular_noun_plurals(word: str) -> set[str]:
    forms = {word, word + "s"}
    if word.endswith(("s", "x", "z", "ch", "sh")):
        forms.add(word + "es")
    elif word.endswith("y") and len(word) > 2 and word[-2] not in "aeiou":
        forms.add(word[:-1] + "ies")
    return forms


def _regular_verb_forms(word: str) -> set[str]:
    forms = {word, word + "s", word + "ed", word + "ing"}
    if word.endswith("e"):
        forms.update({word + "d", word[:-1] + "ing"})
    elif word.endswith("y") and len(word) > 2 and word[-2] not in "aeiou":
        forms.update({word[:-1] + "ies", word[:-1] + "ied"})
    elif word.endswith(("s", "x", "z", "ch", "sh")):
        forms.add(word + "es")
    elif len(word) >= 3 and word[-1] in "bdgmnprt" and word[-2] in "aeiou" and word[-3] not in "aeiou":
        forms.update({word + word[-1] + "ed", word + word[-1] + "ing"})
    return forms


def extract_mixed_pos_map(ste_dict: dict[str, dict]) -> dict[str, dict[str, str]]:
    """Return {headword: {unapproved_pos: alternatives_str}} for mixed-POS headwords."""
    mixed_map: dict[str, dict[str, str]] = {}
    for hw, entry in ste_dict.items():
        if entry.get("status") != "approved":
            continue
        unapp_pos: dict[str, str] = {}
        explicit = entry.get("unapproved_pos")
        if isinstance(explicit, dict):
            for k, v in explicit.items():
                unapp_pos[str(k)] = ", ".join(v) if isinstance(v, list) else str(v)
        note = entry.get("note", "")
        for m in UNAPPROVED_POS_NOTE_RE.finditer(note):
            unapp_pos[m.group(1).strip().lower()] = m.group(2).strip().rstrip(".")
        if unapp_pos:
            mixed_map[hw] = unapp_pos
    return mixed_map


def load_ste_dictionary(
    dict_path: Path,
) -> tuple[dict[str, dict], set[str], list[tuple[tuple[str, ...], str]], dict[str, dict[str, str]]]:
    """Load ste-dict.json and derive approved inflected forms, multi-word phrases, and mixed-POS rules."""
    if not dict_path.exists():
        sys.exit(
            f"Error: STE dictionary not found at {dict_path}. "
            "Run `python3 scripts/parse_ste.py` first."
        )
    ste_dict: dict[str, dict] = json.loads(dict_path.read_text(encoding="utf-8"))
    mixed_pos_map = extract_mixed_pos_map(ste_dict)
    approved_forms: set[str] = set()
    multiword_unapproved: list[tuple[tuple[str, ...], str]] = []

    forms_re = re.compile(r"Forms:\s*([^;|]+)")
    for hw, entry in ste_dict.items():
        if entry["status"] == "approved":
            approved_forms.add(hw)
            pos_list = entry.get("pos", [])
            if "n" in pos_list:
                approved_forms.update(_regular_noun_plurals(hw))
            if "v" in pos_list and " " not in hw:
                approved_forms.update({hw + "s", hw + "ed", hw + "d" if hw.endswith("e") else hw + "ed"})
            note = entry.get("note", "")
            for fm in forms_re.findall(note):
                for tok in re.findall(r"[A-Z][A-Z-]+", fm):
                    approved_forms.add(tok.lower())
            for tok in re.findall(r"\b[A-Z]{2,}(?:-[A-Z]{2,})?\b", note.split("|")[0]):
                approved_forms.add(tok.lower())
        else:
            if " " in hw and "..." not in hw:
                parts = tuple(re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", hw))
                if len(parts) > 1:
                    multiword_unapproved.append((parts, hw))

    multiword_unapproved.sort(key=lambda x: len(x[0]), reverse=True)
    return ste_dict, approved_forms, multiword_unapproved, mixed_pos_map


def candidate_lemmas(word: str) -> list[str]:
    """Generate conservative base-form candidates for an inflected lowercase English word."""
    cands: list[str] = []
    if len(word) <= 3:
        return cands
    if word.endswith("ies") and len(word) > 4:
        cands.append(word[:-3] + "y")
    if word.endswith("ied") and len(word) > 4:
        cands.append(word[:-3] + "y")
    if word.endswith("es") and len(word) > 4:
        cands.extend([word[:-2], word[:-1]])
    elif word.endswith("s") and not word.endswith(("ss", "us", "is")):
        cands.append(word[:-1])
    if word.endswith("ed") and len(word) > 4:
        base = word[:-2]
        cands.extend([base, base + "e"])
        if len(base) >= 3 and base[-1] == base[-2]:
            cands.append(base[:-1])
    if word.endswith("ing") and len(word) > 5:
        base = word[:-3]
        cands.extend([base, base + "e"])
        if len(base) >= 3 and base[-1] == base[-2]:
            cands.append(base[:-1])
    return list(dict.fromkeys(cands))


def preprocess_lines(raw_lines: list[str], ignore_examples: bool = False) -> list[tuple[int, str, bool]]:
    """Strip frontmatter, fenced code, inline code, and URLs while preserving 1-based line numbers.

    When ignore_examples=True, also strips quoted inline examples ("...") and Non-STE example lines
    for meta-documentation files such as SKILL.md.
    """
    processed: list[tuple[int, str, bool]] = []
    n = len(raw_lines)
    idx = 0

    # Skip YAML frontmatter on line 1
    if n > 0 and raw_lines[0].strip() == "---":
        idx = 1
        while idx < n:
            if raw_lines[idx].strip() in ("---", "..."):
                idx += 1
                break
            idx += 1

    in_fence = False
    fence_char = ""
    fence_len = 0

    while idx < n:
        line_no = idx + 1
        raw = raw_lines[idx]
        idx += 1

        fm = FENCE_RE.match(raw)
        if fm:
            marker = fm.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
                continue
            elif marker[0] == fence_char and len(marker) >= fence_len and raw.strip() == marker:
                in_fence = False
                continue

        if in_fence:
            continue

        if REF_DEF_RE.match(raw) or re.match(r"^\s*(?:---+|===+|\*\*\*+)\s*$", raw):
            processed.append((line_no, "", True))
            continue

        if ignore_examples and ANTI_EXAMPLE_LINE_RE.match(raw):
            processed.append((line_no, "", True))
            continue

        text = HTML_COMMENT_RE.sub(" ", raw)
        text = INLINE_CODE_RE.sub(f" {SKIP_TOKEN} ", text)
        text = AUTOLINK_URL_RE.sub(f" {SKIP_TOKEN} ", text)
        text = MD_LINK_RE.sub(r"\1", text)
        text = BARE_URL_RE.sub(f" {SKIP_TOKEN} ", text)

        if ignore_examples:
            text = PAREN_QUOTED_GROUP_RE.sub(f" {SKIP_TOKEN} ", text)
            text = PAREN_EXAMPLE_RE.sub(f" {SKIP_TOKEN} ", text)
            text = QUOTED_EXAMPLE_RE.sub(f" {SKIP_TOKEN} ", text)

        text = re.sub(r"(\*{1,3})(?=\S)(.+?)(?<=\S)\1", r"\2", text)

        is_blank = not text.strip()
        is_block_start = is_blank or bool(BLOCK_START_RE.match(raw))
        processed.append((line_no, text, is_block_start))

    return processed


def check_mixed_pos_violation(
    orig: str,
    lookup: str,
    prev_tok: str | None,
    next_tok: str | None,
    is_clause_initial: bool,
    ste_dict: dict[str, dict],
    approved_forms: set[str],
    mixed_pos_map: dict[str, dict[str, str]],
) -> str | None:
    """Check if a word matching a mixed-POS entry is used in an unapproved part of speech.

    Returns a violation message string if unapproved/ambiguous POS usage is detected, else None.
    """
    # 1. Check if lookup is an inflected verb-only form (-ed / -ing) of a mixed-POS word where 'v' is unapproved
    if lookup not in ste_dict and lookup not in approved_forms:
        for lemma in candidate_lemmas(lookup):
            if lemma in mixed_pos_map and "v" in mixed_pos_map[lemma]:
                app_pos = ", ".join(ste_dict[lemma].get("pos", []))
                alts = mixed_pos_map[lemma]["v"]
                return (
                    f"Word '{orig}' uses '{lemma}' as (v), which is not approved "
                    f"(approved only as ({app_pos})); alternatives: {alts}."
                )
        return None

    # Resolve base mixed-POS headword (handles plural noun vs 3rd-person singular -s as well)
    hw: str | None = None
    if lookup in mixed_pos_map:
        hw = lookup
    elif lookup.endswith("s") and not lookup.endswith("ss"):
        for cand in candidate_lemmas(lookup):
            if cand in mixed_pos_map:
                hw = cand
                break

    if not hw:
        return None

    entry = ste_dict[hw]
    app_pos = set(entry.get("pos", []))
    unapp_map = mixed_pos_map[hw]
    prev_low = prev_tok.lower().replace("’", "'") if prev_tok and prev_tok != SKIP_TOKEN else None
    next_low = next_tok.lower().replace("’", "'") if next_tok and next_tok != SKIP_TOKEN else None
    next_is_punct = next_tok is None or (len(next_tok) == 1 and next_tok in ".;:!?(),/")

    # Case 1: 'v' is unapproved (e.g., click [n], check [n], work [n], damage [n], clear [adj])
    if "v" in unapp_map and "v" not in app_pos:
        alts = unapp_map["v"]
        app_str = ", ".join(entry.get("pos", []))
        # Preceded by verb triggers ("to damage", "can check", "do not click", "please check")
        if prev_low in VERB_TRIGGERS:
            return f"Word '{orig}' is approved only as ({app_str}), not as (v); alternatives: {alts}."
        # Preceded by subject pronoun ("you work", "they check", "we test")
        if prev_low in SUBJECT_PRONOUNS:
            return f"Word '{orig}' is approved only as ({app_str}), not as (v); alternatives: {alts}."
        # Clause-initial imperative ("Click Save.", "Check the status.", "Clear the screen.")
        # Exclude headings, numbered labels ("Part 1"), and subject nouns before finite auxiliaries ("Work is complete.")
        next_is_number = bool(next_low and next_low[0].isdigit())
        if is_clause_initial and not next_is_number and next_low not in FINITE_AUX_AFTER_SUBJECT and not next_is_punct:
            return f"Word '{orig}' is approved only as ({app_str}), not as (v); alternatives: {alts}."

    # Case 2: 'n' is unapproved (e.g., use [v], help [v], decrease [v], break [v], back [adv])
    if "n" in unapp_map and "n" not in app_pos:
        alts = unapp_map["n"]
        app_str = ", ".join(entry.get("pos", []))
        if prev_low in NOUN_INTRODUCERS and "adj" not in app_pos:
            # If followed by preposition/punctuation ("the use of", "with the help of", "a break in", "the back of")
            if next_is_punct or next_low in NOUN_INTRODUCERS or prev_low in {"a", "an", "the", "this", "that", "your", "its", "our", "their"}:
                return f"Word '{orig}' is approved only as ({app_str}), not as (n); alternatives: {alts}."

    # Case 3: 'adj' is unapproved (e.g., close [v], complete [v], back [adv])
    if "adj" in unapp_map and "adj" not in app_pos:
        alts = unapp_map["adj"]
        app_str = ", ".join(entry.get("pos", []))
        # Determiner + adj + noun ("the complete system", "a close fit", "the back panel")
        if prev_low in {"a", "an", "the", "this", "that", "these", "those", "very", "too"} and next_low and not next_is_punct and next_low not in NOUN_INTRODUCERS:
            return f"Word '{orig}' is approved only as ({app_str}), not as (adj); alternatives: {alts}."
        # Copula + predicate adj ("is complete", "are close")
        if prev_low in {"is", "are", "was", "were", "be", "become", "becomes"} and lookup == hw:
            return f"Word '{orig}' is approved only as ({app_str}), not as (adj); alternatives: {alts}."

    # Case 4: 'adv' is unapproved while 'prep' is approved (e.g., below [prep])
    if "adv" in unapp_map and "adv" not in app_pos and "prep" in app_pos:
        alts = unapp_map["adv"]
        app_str = ", ".join(entry.get("pos", []))
        if next_is_punct:
            return f"Word '{orig}' is approved only as ({app_str}), not as (adv); alternatives: {alts}."

    # Case 5: 'conj' is unapproved while 'prep' is approved (e.g., as [prep])
    if "conj" in unapp_map and "conj" not in app_pos and hw == "as":
        # Skip approved STE idioms: "as follows", "as necessary", "as shown", "as ... as"
        if next_low in SUBJECT_PRONOUNS or next_low in {"it", "there"}:
            alts = unapp_map["conj"]
            return f"Word '{orig}' is approved only as (prep), not as (conj); alternatives: {alts}."

    return None


def is_candidate_cluster_noun(
    low: str,
    is_clause_initial: bool,
    ste_dict: dict[str, dict],
    noun_terms: set[str],
    allowed_words: set[str],
) -> bool:
    """Best-effort heuristic for whether a word behaves as a noun inside a multi-word noun cluster."""
    if low == SKIP_TOKEN.lower() or not re.match(r"^[a-z][a-z0-9-]*$", low):
        return False
    if any(ch.isdigit() for ch in low):
        return False
    if low in NON_NOUN_CLUSTER_WORDS or low.endswith("ly"):
        return False
    if low in CONTRACTIONS:
        return False
    if low in noun_terms:
        return True

    entry = ste_dict.get(low)
    if not entry and low.endswith("s") and not low.endswith("ss"):
        entry = ste_dict.get(low[:-1]) or (ste_dict.get(low[:-3] + "y") if low.endswith("ies") else None)

    if entry:
        pos_list = entry.get("pos", [])
        if is_clause_initial and "v" in pos_list:
            return False
        if "n" in pos_list:
            return True
        return False

    if low in allowed_words:
        return False

    if low.endswith(("ed", "ing", "ous", "ive", "able", "ible", "ful", "less", "ic", "al")):
        return False
    return True


def validate_content(
    raw_text: str,
    ste_dict: dict[str, dict],
    approved_forms: set[str],
    multiword_unapproved: list[tuple[tuple[str, ...], str]],
    mixed_pos_map: dict[str, dict[str, str]],
    allowed_words: set[str],
    noun_terms: set[str],
    multiword_terms: list[tuple[str, ...]],
    mode: str = "procedure",
    ignore_examples: bool = False,
) -> list[dict[str, Any]]:
    """Run all ASD-STE100 Issue 9 checks on raw_text and return sorted violation dicts."""
    raw_lines = raw_text.splitlines()
    cleaned_lines = preprocess_lines(raw_lines, ignore_examples=ignore_examples)
    max_words = 20 if mode == "procedure" else 25
    violations: list[dict[str, Any]] = []

    # 1. Line-level checks: semicolons, contractions, unapproved words, mixed-POS words, noun clusters
    for line_no, text, _ in cleaned_lines:
        if not text.strip():
            continue

        is_heading = raw_lines[line_no - 1].lstrip().startswith("#")
        prose = LIST_OR_HEADING_PREFIX_RE.sub("", text)
        if re.match(r"^\s*\|?[\s:-]+\|[\s|:-]*$", prose):
            continue

        no_entities = HTML_ENTITY_RE.sub(lambda m: " " * len(m.group(0)), prose)
        if ";" in no_entities:
            violations.append({
                "line": line_no,
                "rule": "semicolon",
                "severity": "error",
                "message": "Semicolon ';' is not permitted in STE; split into separate sentences.",
            })

        raw_tokens = WORD_TOKEN_RE.findall(prose)

        norm_words: list[tuple[int, str, str]] = []
        for tidx, tok in enumerate(raw_tokens):
            if tok == SKIP_TOKEN or (len(tok) == 1 and tok in ".;:!?(),/"):
                continue
            norm_low = tok.lower().replace("’", "'")
            norm_words.append((tidx, tok, norm_low))

        for _, orig, low in norm_words:
            if low in CONTRACTIONS:
                violations.append({
                    "line": line_no,
                    "rule": "contraction",
                    "severity": "error",
                    "message": f"Contraction '{orig}' is not permitted; use '{CONTRACTIONS[low]}'.",
                })

        consumed_word_indices: set[int] = set()
        word_lows = [w[2] for w in norm_words]
        for mw in multiword_terms:
            mlen = len(mw)
            for i in range(len(word_lows) - mlen + 1):
                if tuple(word_lows[i : i + mlen]) == mw:
                    if norm_words[i + mlen - 1][0] - norm_words[i][0] == mlen - 1:
                        consumed_word_indices.update(range(i, i + mlen))

        for mw_parts, hw_key in multiword_unapproved:
            mlen = len(mw_parts)
            for i in range(len(word_lows) - mlen + 1):
                if any(k in consumed_word_indices for k in range(i, i + mlen)):
                    continue
                if tuple(word_lows[i : i + mlen]) == mw_parts:
                    if norm_words[i + mlen - 1][0] - norm_words[i][0] == mlen - 1:
                        entry = ste_dict[hw_key]
                        alts = (", ".join(entry["alternatives"]) if entry["alternatives"] else (entry["note"] or "rewrite sentence")).rstrip(".")
                        orig_phrase = " ".join(norm_words[k][1] for k in range(i, i + mlen))
                        violations.append({
                            "line": line_no,
                            "rule": "unapproved-word",
                            "severity": "error",
                            "message": f"Unapproved phrase '{orig_phrase}'; alternatives: {alts}.",
                        })
                        consumed_word_indices.update(range(i, i + mlen))

        # Single-word unapproved & mixed-POS checks
        for i, (tidx, orig, low) in enumerate(norm_words):
            if i in consumed_word_indices or low in CONTRACTIONS:
                continue
            lookup = low[:-2] if low.endswith("'s") else low
            if not re.match(r"^[a-z][a-z-]*$", lookup):
                continue
            if lookup in allowed_words:
                continue

            prev_tok = raw_tokens[tidx - 1] if tidx > 0 else None
            next_tok = raw_tokens[tidx + 1] if tidx + 1 < len(raw_tokens) else None
            is_clause_init = (not is_heading) and (
                tidx == 0 or (prev_tok is not None and prev_tok in (".", ";", "!", "?", ":"))
            )

            mixed_msg = check_mixed_pos_violation(
                orig=orig,
                lookup=lookup,
                prev_tok=prev_tok,
                next_tok=next_tok,
                is_clause_initial=is_clause_init,
                ste_dict=ste_dict,
                approved_forms=approved_forms,
                mixed_pos_map=mixed_pos_map,
            )
            if mixed_msg:
                violations.append({
                    "line": line_no,
                    "rule": "mixed-pos",
                    "severity": "error",
                    "message": mixed_msg,
                })
                continue

            matched_unapproved_key: str | None = None
            if lookup in ste_dict:
                if ste_dict[lookup]["status"] == "unapproved":
                    matched_unapproved_key = lookup
            elif lookup not in approved_forms:
                cands = candidate_lemmas(lookup)
                if not any(
                    c in allowed_words or c in approved_forms or (c in ste_dict and ste_dict[c]["status"] == "approved")
                    for c in cands
                ):
                    for c in cands:
                        if c in ste_dict and ste_dict[c]["status"] == "unapproved":
                            matched_unapproved_key = c
                            break

            if matched_unapproved_key:
                entry = ste_dict[matched_unapproved_key]
                alts = (", ".join(entry["alternatives"]) if entry["alternatives"] else (entry["note"] or "use a different construction")).rstrip(".")
                base_hint = f" (from '{matched_unapproved_key}')" if matched_unapproved_key != lookup else ""
                violations.append({
                    "line": line_no,
                    "rule": "unapproved-word",
                    "severity": "error",
                    "message": f"Unapproved word '{orig}'{base_hint}; alternatives: {alts}.",
                })

        # Noun cluster check (> 3 consecutive nouns within a clause on the line)
        cluster: list[str] = []
        clause_initial = True
        for tok in raw_tokens:
            if tok == SKIP_TOKEN or (len(tok) == 1 and tok in ".;:!?(),/"):
                if len(cluster) > 3:
                    violations.append({
                        "line": line_no,
                        "rule": "noun-cluster",
                        "severity": "warning",
                        "message": f"Noun cluster of {len(cluster)} words ('{' '.join(cluster)}') exceeds max 3 consecutive nouns.",
                    })
                cluster = []
                clause_initial = tok in (".", ";", "!", "?", ":")
                continue

            low = tok.lower().replace("’", "'")
            if low.endswith("'s"):
                if len(cluster) > 3:
                    violations.append({
                        "line": line_no,
                        "rule": "noun-cluster",
                        "severity": "warning",
                        "message": f"Noun cluster of {len(cluster)} words ('{' '.join(cluster)}') exceeds max 3 consecutive nouns.",
                    })
                cluster = []
                clause_initial = False
                continue

            if is_candidate_cluster_noun(low, clause_initial, ste_dict, noun_terms, allowed_words):
                cluster.append(tok)
            else:
                if len(cluster) > 3:
                    violations.append({
                        "line": line_no,
                        "rule": "noun-cluster",
                        "severity": "warning",
                        "message": f"Noun cluster of {len(cluster)} words ('{' '.join(cluster)}') exceeds max 3 consecutive nouns.",
                    })
                cluster = []
            clause_initial = False

        if len(cluster) > 3:
            violations.append({
                "line": line_no,
                "rule": "noun-cluster",
                "severity": "warning",
                "message": f"Noun cluster of {len(cluster)} words ('{' '.join(cluster)}') exceeds max 3 consecutive nouns.",
            })

    # 2. Block/Sentence-level checks: Sentence length and Passive voice
    blocks: list[list[tuple[int, str]]] = []
    for line_no, text, is_block_start in cleaned_lines:
        if not text.strip():
            blocks.append([])
            continue
        is_heading = raw_lines[line_no - 1].lstrip().startswith("#")
        prose = LIST_OR_HEADING_PREFIX_RE.sub("", text).strip()
        if not prose or re.match(r"^\|?[\s:-]+\|[\s|:-]*$", prose):
            blocks.append([])
            continue
        if text.lstrip().startswith("|"):
            blocks.append([(line_no, prose)])
            blocks.append([])
            continue
        if is_block_start or not blocks:
            blocks.append([(line_no, prose)])
        else:
            blocks[-1].append((line_no, prose))

    for blk in blocks:
        if not blk:
            continue

        word_stream: list[tuple[int, str]] = []
        for lno, ltxt in blk:
            for m in re.finditer(rf"{SKIP_TOKEN}|[A-Za-z]+(?:[-'’][A-Za-z]+)*|[.;:!?(),]", ltxt):
                word_stream.append((lno, m.group(0)))

        i = 0
        while i < len(word_stream) - 1:
            lno, w1 = word_stream[i]
            w1_low = w1.lower()
            if w1_low in {"is", "are", "was", "were", "be", "been"}:
                nxt_idx = i + 1
                adv_str = ""
                if (
                    nxt_idx + 1 < len(word_stream)
                    and word_stream[nxt_idx][1].lower().endswith("ly")
                    and word_stream[nxt_idx][1] != SKIP_TOKEN
                ):
                    adv_str = word_stream[nxt_idx][1] + " "
                    nxt_idx += 1
                cand = word_stream[nxt_idx][1]
                cand_low = cand.lower()
                if (
                    cand != SKIP_TOKEN
                    and len(cand_low) >= 4
                    and cand_low.endswith(("ed", "en"))
                    and cand_low not in NON_PARTICIPLE_ED_EN
                    and re.match(r"^[a-z]+(?:-[a-z]+)*$", cand_low)
                ):
                    phrase = f"{w1} {adv_str}{cand}"
                    violations.append({
                        "line": lno,
                        "rule": "passive-voice",
                        "severity": "error",
                        "message": f"Possible passive voice '{phrase}'; rewrite in active voice.",
                    })
                    i = nxt_idx + 1
                    continue
            i += 1

        cur_words: list[str] = []
        cur_start_line: int | None = None

        for lno, ltxt in blk:
            for m in re.finditer(rf"{SKIP_TOKEN}|[A-Za-z0-9]+(?:[.'’-][A-Za-z0-9]+)*|[.!?]", ltxt):
                tok = m.group(0)
                if tok in (".", "!", "?"):
                    if cur_words and cur_start_line is not None and len(cur_words) > max_words:
                        preview = " ".join(cur_words[:8]) + ("..." if len(cur_words) > 8 else "")
                        violations.append({
                            "line": cur_start_line,
                            "rule": "sentence-length",
                            "severity": "error",
                            "message": (
                                f"Sentence has {len(cur_words)} words (max {max_words} in {mode} mode): "
                                f"\"{preview}\""
                            ),
                        })
                    cur_words = []
                    cur_start_line = None
                elif tok != SKIP_TOKEN:
                    if cur_start_line is None:
                        cur_start_line = lno
                    cur_words.append(tok)

        if cur_words and cur_start_line is not None and len(cur_words) > max_words:
            preview = " ".join(cur_words[:8]) + ("..." if len(cur_words) > 8 else "")
            violations.append({
                "line": cur_start_line,
                "rule": "sentence-length",
                "severity": "error",
                "message": (
                    f"Sentence has {len(cur_words)} words (max {max_words} in {mode} mode): "
                    f"\"{preview}\""
                ),
            })

    rule_order = {
        "sentence-length": 0,
        "unapproved-word": 1,
        "mixed-pos": 2,
        "semicolon": 3,
        "contraction": 4,
        "passive-voice": 5,
        "noun-cluster": 6,
    }
    violations.sort(key=lambda v: (v["line"], rule_order.get(v["rule"], 99)))
    return violations


def build_report(
    source_label: str,
    mode: str,
    vocab_path: Path | None,
    violations: list[dict[str, Any]],
    ignore_examples: bool = False,
) -> dict[str, Any]:
    errors = sum(1 for v in violations if v["severity"] == "error")
    warnings = sum(1 for v in violations if v["severity"] == "warning")
    report: dict[str, Any] = {
        "ok": True,
        "file": source_label,
        "mode": mode,
        "vocab": str(vocab_path) if vocab_path and vocab_path.exists() else None,
        "summary": {
            "total": len(violations),
            "errors": errors,
            "warnings": warnings,
            "passed": len(violations) == 0,
        },
        "violations": violations,
    }
    if ignore_examples:
        report["ignore_examples"] = True
    return report


def resolve_vocab_path(vocab_arg: str | None, skill_root: Path) -> Path | None:
    if not vocab_arg:
        default_cwd = Path("project-terms.yaml")
        if default_cwd.exists():
            return default_cwd
        default_skill = skill_root / "project-terms.yaml"
        return default_skill if default_skill.exists() else None
    p = Path(vocab_arg)
    if p.exists():
        return p
    fallback = skill_root / vocab_arg
    return fallback if fallback.exists() else p


def main() -> None:
    skill_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(
        description="Validate Markdown, plain-text files, or stdin ('-') against ASD-STE100 Issue 9 rules."
    )
    parser.add_argument(
        "file",
        type=str,
        help="Target .md/.txt file path, or '-' to read raw text from stdin",
    )
    parser.add_argument(
        "--vocab",
        type=str,
        default="project-terms.yaml",
        help="Path to project-terms.yaml (default: project-terms.yaml)",
    )
    parser.add_argument(
        "--mode",
        choices=["procedure", "descriptive"],
        default="procedure",
        help="Sentence length limit mode: procedure (20 words) or descriptive (25 words)",
    )
    parser.add_argument(
        "--dict",
        type=Path,
        default=skill_root / "data" / "ste-dict.json",
        help="Path to parsed STE dictionary JSON (default: <skill-root>/data/ste-dict.json)",
    )
    parser.add_argument(
        "--ignore-examples",
        action="store_true",
        help="Skip quoted inline examples (\"...\") and Non-STE lines for meta-docs such as SKILL.md",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON output (exit 0 when clean, 1 when violations exist)",
    )
    args = parser.parse_args()

    if args.file == "-":
        raw_text = sys.stdin.read()
        source_label = "<stdin>"
    else:
        target_path = Path(args.file)
        if not target_path.exists():
            if args.as_json:
                print(json.dumps({
                    "ok": False,
                    "error": "file_not_found",
                    "message": f"Target file not found: {args.file}",
                }, indent=2))
                sys.exit(1)
            sys.exit(f"Error: Target file not found: {args.file}")
        raw_text = target_path.read_text(encoding="utf-8")
        source_label = str(target_path)

    vocab_path = resolve_vocab_path(args.vocab, skill_root)
    allowed_words, noun_terms, multiword_terms = parse_simple_yaml_vocab(vocab_path)
    ste_dict, approved_forms, multiword_unapproved, mixed_pos_map = load_ste_dictionary(args.dict)

    violations = validate_content(
        raw_text=raw_text,
        ste_dict=ste_dict,
        approved_forms=approved_forms,
        multiword_unapproved=multiword_unapproved,
        mixed_pos_map=mixed_pos_map,
        allowed_words=allowed_words,
        noun_terms=noun_terms,
        multiword_terms=multiword_terms,
        mode=args.mode,
        ignore_examples=args.ignore_examples,
    )

    report = build_report(
        source_label=source_label,
        mode=args.mode,
        vocab_path=vocab_path,
        violations=violations,
        ignore_examples=args.ignore_examples,
    )

    if args.as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        if not violations:
            print(f"PASS: {source_label} (0 violations in {args.mode} mode)")
        else:
            print(f"ASD-STE100 Issue 9 report for {source_label} ({args.mode} mode):")
            for v in violations:
                tag = "WARN" if v["severity"] == "warning" else "ERR "
                print(f"  Line {v['line']:>3} [{tag}] ({v['rule']}): {v['message']}")
            errors = report["summary"]["errors"]
            warnings = report["summary"]["warnings"]
            print(f"\nSummary: {errors} error(s), {warnings} warning(s) ({len(violations)} total).")

    sys.exit(0 if len(violations) == 0 else 1)


if __name__ == "__main__":
    main()
