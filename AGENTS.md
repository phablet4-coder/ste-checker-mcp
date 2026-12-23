# Technical Documentation Standard (ASD-STE100 Issue 9)

When you write or audit technical documentation (SOPs, runbooks, OPPM manuals, or API docs), obey [SKILL.md](./SKILL.md).

## Core Constraints
- **Sentence limits**: maximum 20 words in procedures (`--mode procedure`), maximum 25 words in explanations (`--mode descriptive`).
- **Grammar and style**: active voice, imperative verbs, simple tenses only, maximum 3-word noun clusters, no semicolons, and no contractions.
- **Vocabulary**: use STE-approved words plus permitted domain terms in [project-terms.yaml](./project-terms.yaml).

## Mandatory Validation
Run the local zero-dependency validator on each changed documentation document and correct all reported line violations:

On Windows, use `python` as the command, not `python3`.

```bash
python3 scripts/validate_ste.py <file.md|file.txt> --vocab project-terms.yaml --mode procedure
```
