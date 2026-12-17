---
name: quality-gate
description: Independently verify a SHANMON task against its acceptance criteria, permissions, factual evidence, executed checks, and regressions; report an evidence-based verdict.
---

# SHANMON Quality Gate

Use as an independent, read-only check after material work or when asked to verify a claim. This skill does not authorize edits, broader access, or production approval. Follow `AGENTS.md`, the active state, and the reviewer's configured permissions.

## Review
1. Restate the bounded scope and acceptance criteria; inspect the actual changed files and relevant baseline.
2. Verify each material claim against primary evidence. Check product/commercial claims only against owner-confirmed sources in `docs/PRODUCT_FACTS.md`; flag unknowns and conflicts.
3. Verify commands and test output actually executed. Distinguish passed, failed, blocked, and not run. A build alone is not proof of runtime quality or release readiness.
4. Check scope discipline, security/permission boundaries, sensitive-data exposure, relevant SEO/UX/accessibility/performance risks, and regressions. Do not claim exhaustive coverage unless tested.
5. Return findings first, with P0/P1/P2/P3 per root `AGENTS.md`. For P0/P1 include defect, file/URL/function, evidence, reproduction, violated acceptance criterion and minimal correction. P2/P3 do not require rework; optional UNKNOWN is not a failure. State untested scope and any owner decision needed.

## Verdict
Use root `AGENTS.md` status definitions: PASS, PASS WITH NOTES, EXPERIMENT READY, PARTIAL (useful independent part delivered), BLOCKED (essential dependency), FAIL (required criterion unmet). Do not use PARTIAL for any optional unknown or P2/P3 alone.

Do not upgrade a verdict because a report sounds confident or logs are quiet. Never change files during this review.
