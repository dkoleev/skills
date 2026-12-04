---
name: to-doc
description: Distill the current conversation into verified, sanitized project documentation in English, updating an existing doc or creating a new one under docs/.
disable-model-invocation: true
---

# To Doc

Turn the current conversation into durable, verified project documentation in English.

## 1. Resolve target file

1. If a file path argument is provided, use it.
2. Otherwise scan existing repository documentation (`docs/`, `README.md`, and other Markdown docs) to find a document that already covers this topic.
3. If a single existing document clearly matches, update it in place without asking.
4. If no document matches (propose `docs/<kebab-case-topic>.md`) or multiple documents could fit, propose the path(s) and wait for user confirmation before writing.
5. Keep scope to guides, runbooks, and reference docs (`docs/`, `README.md`). Leave `GLOSSARY.md` and `docs/adr/` untouched; flag any architectural decisions or new domain terms in the final report instead.

## 2. Extract and verify

1. Distill the final working state from the conversation: setup steps, commands, configuration, workflows, verification checklists, and real gotchas encountered. Omit dead-end attempts and conversational filler.
2. Cross-check every command, script name, file path, flag, and config value against the actual repository (`package.json`, config files, source tree) so stale intermediate attempts from chat never leak into the doc.
3. Read `GLOSSARY.md`, `AGENTS.md`, `CLAUDE.md`, and relevant `docs/adr/` if present, and use the project's canonical terminology and conventions.
4. Keep every claim grounded in the conversation and repository; state only verified commands, flags, and guarantees.

## 3. Sanitize secrets and local specifics

- Replace all passwords, tokens, API keys, private keys, certificates, encryption keys, and machine-local usernames or paths from the conversation with clear generic placeholders (for example `<your-password>`, `<path-to-keystore>`, `<app-encryption-key>`).
- Re-scan the draft before writing to verify zero real credentials or personal paths remain.

## 4. Write the documentation

- Always write the documentation in **English**, regardless of the conversation language.
- When updating an existing document: preserve its structure, co-locate new material under the appropriate headings, and update stale values in place rather than appending a chronological log.
- When creating a new document: keep it concise and scannable (purpose, prerequisites, ordered steps, gotchas, verification).
- Treat the repository as the single source of truth: reference config files and scripts rather than duplicating long listings that drift.
- Write the file directly. Never commit.

## 5. Report

Write a short report in English:

- **Target:** file created or updated, plus `git diff <path>` if tracked by Git.
- **Documented:** brief bullet list of what was added or updated.
- **Sanitized:** categories of secrets or local specifics replaced with placeholders (never echo original values).
- **Follow-ups:** any chat items that could not be verified against the repository, and any architectural decisions or new domain terms that belong in an ADR or `GLOSSARY.md`.
