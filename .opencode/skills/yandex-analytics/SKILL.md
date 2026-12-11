---
name: yandex-analytics
description: Safely collect and interpret owner-provided Yandex Metrica and Webmaster exports for SEO analysis. Use for the local Yandex collector, normalized output, fixture mode, and evidence limitations.
---

# Yandex Analytics

Use this Skill only to guide authorized, read-only local collection and analysis. Consult `tools/yandex/README.md` for current scope, endpoint caveats, output and tests; `docs/LOCAL_ARCHIVE.md` describes private historical evidence. Analyze only SHANMON-only reviewed outputs; never commit raw analytics or require archived reports for active tests.

Tool and adapter implementation routes to DevOps Automator, automated tests to Test Automation Engineer, and independent verification to Reality Checker. Orchestrator coordinates within root AGENTS.md; no separate Build-only handoff is required for ordinary local collector work.

## Safety and evidence

- Never ask for or echo OAuth tokens, client secrets, authorization codes, or account credentials in chat. Do not inspect `.env` or secret files.
- Never create or run an authorization flow without owner participation and explicit scope review. Metrica `metrika:read` is the documented read scope in the current research.
- Webmaster authorization is unresolved: `webmaster:hostinfo` / `webmaster:verify` mapping and read-only properties are unconfirmed. Stop and ask the owner before authorizing those scopes.
- Do not use production writes, change site source, send forms, create an MCP server, or expand agent permissions.
- Fixture output is synthetic and proves normalization behavior only. Never describe fixture data as real analytics.
- Preserve source, requested period, API-reported available period, schema version, and `completeness` in any downstream summary. Treat `complete: false`, sampling, request caps, page errors, or deduplicated overlaps as limitations.
- CTR is derived only when impressions are non-zero; label it as derived, not as a confirmed API field.
- Metrica pagination follows the documented `offset` (starts at 1) and `total_rows` contract, bounded to 10 requests of 1,000 rows. Webmaster popular-query pagination uses `offset` (starts at 0), up to 500 rows/request, and a six-request TOP-3000 cap. These controls are fixture-tested, not live-validated.
- Webmaster reports the actual `date_from/date_to` available; do not imply 30/90-day coverage. No synthetic Webmaster history may be used to fill missing periods.

## YAN-002 suite

Use [`tools/yandex/README.md`](../../../tools/yandex/README.md) from the project root
for commands and the schema-2.0 contract (the link is relative to this Skill file).
`--adapter metrica-suite --to YYYY-MM-DD --fixture tools/yandex/fixtures/suite.json`
is synthetic/offline only; `--snapshot` saves minimized gitignored dated attempts
under `tools/yandex/output`. The alternative `--owner-input` CLI binds the real
GET adapter using the existing protected token transport and explicit owner
counter/history/existing-goal inputs with evidence. **Owner-only execution;
agents may test it under mocks but must not run live API/OAuth/Keychain.**
No goal discovery or Keychain runner was added. Legacy schema-1.1
Metrica/Webmaster entrypoints remain separate.

- 7/30/90-day current and adjacent equal preceding windows require explicit
  evidenced history bounds. Echoed API dates and the first nonzero visit do not
  prove installation/history. Unknown history, clipped periods, sample/partial/
  errors/empty reports produce `INSUFFICIENT_DATA`, never a complete comparison.
- Sources, organic/search engines, landing/popular paths, devices, country/region,
  daily and existing-goal reaches are normalized. Supply existing goal IDs only;
  absent evidence differs from confirmed no goals. Never create goals. Goals
  batch at ≤20 metrics/request, merge by date/goal identity, and retain missing
  values as null. Partial/error/sample/period or date-set mismatch is incomplete.
- Tiny source totals (<10 visits) remain visible but are insufficient for SEO
  conclusions; the threshold is not statistical proof. No causal inference.
- No URL parameters/fragments/hosts or arbitrary paths, raw responses, goal names
  or visitor IDs in suite snapshots. Legacy stdout is not privacy-minimized.
- Failed/partial/empty/sampled/unknown-history attempts cannot replace atomic
  last-success, namespaced by canonical source/dataset/counter; mixed counters,
  unknown provenance and fixture relabeling are rejected. Old unnamespaced files
  are not migrated or overwritten. Malformed nested API responses are isolated
  into incomplete reports/dated attempts rather than aborting the whole suite.
  Single writer only; no schedule. Output still needs owner privacy review.

## Future SEO-audit handoff

Consume normalized JSON as an input artifact, not as a conclusion. Check exact dates, source, partial/missing data, query sensitivity, and whether the dataset is live or fixture before drawing recommendations. Separate observations from hypotheses and do not infer ranking changes or causality from one snapshot.
