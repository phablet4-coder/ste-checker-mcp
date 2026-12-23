---
name: asd-ste100-issue9
description: Write and audit technical documentation in ASD-STE100 Simplified Technical English (Issue 9, January 2025). Use when drafting or rewriting SOPs, runbooks, OPPM guides, API docs, or user instructions.
---

# ASD-STE100 Issue 9 Writing Rules

Follow these rules whenever you draft or rewrite technical documentation.

## Core Rules (Part 1 Summary)

1. **Sentence Length**
   - Procedures (instructions): maximum **20 words** per sentence.
   - Descriptive text (explanations): maximum **25 words** per sentence.
   - Paragraphs: maximum **6 sentences** per paragraph.

2. **Voice and Tense**
   - Use **active voice** in all procedures.
   - Use **imperative verbs** for instructions ("Click Save.", not "You should click Save.").
   - Use simple tenses only (present, past, future). Avoid complex tenses ("has been completed", "will be running").
   - Do not use `-ing` words (gerunds/participles) unless part of an approved technical noun.

3. **One Idea Per Sentence**
   - Put only **one instruction** in each procedure sentence.
   - If two actions happen together, put them in separate sentences or connect clearly with "and" only when truly simultaneous.

4. **Words and Vocabulary**
   - Use **one word for one meaning**. Do not use synonyms for variety.
   - Use **approved words** from `data/ste-dict.json` with their approved part of speech.
   - Allowed domain exceptions: **technical nouns** and **technical verbs** listed in `project-terms.yaml`.
   - Avoid phrasal verbs when a single verb works (use "stop", not "shut down"; use "find", not "figure out").

5. **Noun Clusters**
   - Use a maximum of **3 nouns** in a row (for example, "network switch port").
   - Break longer clusters with prepositions ("the port configuration on the network switch").

6. **Punctuation and Formatting**
   - **No semicolons.** Split into two sentences.
   - **No contractions** ("do not", not "don't").
   - **No parentheses** for extra instructions.
   - Use **vertical lists** for 3 or more items or steps.
   - Put **Safety Warnings/Cautions** *before* the step they apply to.

## Mandatory Workflow

1. **Draft** the text following the rules above.
2. **Validate** using the local checker (run from this skill directory or prefix paths with the skill folder). On Windows, use `python` as the command, not `python3`:
   ```bash
   python3 scripts/validate_ste.py <target-file> --vocab project-terms.yaml
   ```
