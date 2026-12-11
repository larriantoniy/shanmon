# Commercial Knowledge Base — architecture proposal

**Scope:** project-local, evidence-first knowledge model for commercial/product claims. This is a working repository document, not production copy, public policy, global agent configuration, or an automated publication gate. No global infrastructure or production content is changed.

## Purpose and isolation

Keep each fact attached to its exact legal entity, seller, manufacturer, brand, model, configuration, market, and channel. Never inherit a claim from a different supplier, brand, model, market, configuration, or date without explicit evidence that covers that scope. A SHANMON manufacturer statement does not establish a Russian seller's inventory, local warranty, delivery terms, financing, dealer status, or service capability.

`docs/PRODUCT_FACTS.md` remains the current project fact register and owner instructions remain authoritative. The claim ledger is a traceable review layer; it must not silently override that register or be presented as a general verified catalog. Synchronize approved changes into the fact register only after owner evidence/decision.

## Record model (future implementation)

Each claim record should contain:

| Field | Meaning |
|---|---|
| `claim_id` | Stable, unique ID; never reuse for a materially different claim. |
| `subject` | Separate identifiers for `site`, `legal_entity`, `seller`, `manufacturer`, `brand`, `model`, `configuration`, `market`, and `channel`; use explicit `unknown`, not a guessed relation. |
| `claim` | Exact published wording and language; a normalized proposition may be stored separately. |
| `claim_type` | Product spec, identity, price, stock, payment, delivery, warranty, financing, parts/service, compatibility, performance, legal, etc. |
| `status` | `VERIFIED`, `OWNER_CONFIRMED`, `UNVERIFIED`, `CONTRADICTED`, or `EXPIRED`; status is about the evidence and scope, not a truth/falsehood shorthand. |
| `scope` | Exact products/configurations/regions/conditions covered and explicit exclusions. |
| `sources[]` | Source ID, issuer, title, URL or internal path/document ID, source type, exact excerpt/page/section, retrieval/issue date, integrity/reference details, and source reliability/authority. |
| `confirmed_at`, `valid_from`, `valid_until`, `review_due` | Dates as known; unknown dates remain null. Time-sensitive claims need a review date or expiry rule. |
| `approved_wording` | Exact allowed language, language/market, and constraints; null until supported/approved. |
| `owner_decision` | Owner, date, exact decision/evidence pointer; do not infer owner approval from legacy copy. |
| `publication_uses[]` | Site/route/component/metadata/schema/advertising destination and last observed date. |
| `risks` | SEO, commercial, legal/reputational, operational risk; severity and rationale. |
| `history[]` | Append-only events: created, evidence added, scope/status/wording changed, challenged, expired, superseded; actor/date/reason and previous/new values. Never erase conflicting evidence. |
| `relations[]` | Explicit supersedes, supports, conflicts-with, or related-to IDs; relation never merges separate suppliers. |

Use an append-only event history and immutable source snapshots or checksums where lawful and available. Never store personal data, credentials, or unnecessary private business documents in the repository. Restrict sensitive internal evidence to the owner's approved storage; the public project record should contain only appropriate references and excerpts.

## Status semantics

- **VERIFIED** — supported by a reliable primary or authoritative source whose date, wording, and scope match the claim. Does not imply owner-approved marketing copy unless that approval is separately recorded.
- **OWNER_CONFIRMED** — explicitly confirmed by the owner for a stated scope/date. Preserve the confirmation exactly; do not extend it to new values, terms, products, or wording.
- **UNVERIFIED** — evidence is insufficient, mismatched, secondary, self-asserted only, stale-unknown, or missing. This is not a finding that the claim is false. Do not remove content solely due to this status.
- **CONTRADICTED** — reliable sources for the same scope/time conflict materially. Record both; do not choose a convenient version or publish as settled.
- **EXPIRED** — previously supported claim is beyond its validity/review date or its conditions no longer hold. Retain the history; require refreshed evidence.

Where evidence conflicts across different configurations or markets, do not mark `CONTRADICTED` until scope equivalence is established. Prefer `UNVERIFIED` with a scope-mismatch note.

## Evidence and publication workflow

1. Extract the exact proposed/published text and every use, including title/description, visible copy, form/CTA claims, image alt, FAQ, structured data and ads.
2. Resolve the subject/entity and product scope; if identity is ambiguous, ask for a registration identifier rather than guessing.
3. Seek primary sources first: signed/dated offer, current policy/contract, stock export with timestamp, manufacturer manual/specification for a named configuration, official public register, or explicit dated owner confirmation. Public competitor/seller copy is not evidence for another company.
4. Record source date, exact excerpt, scope, limitations, and conflicts. A page's own published statement is evidence that it was published, not independent proof that it is currently true.
5. Assign status, freshness/review date, and allowed wording. Preserve `UNVERIFIED` copy in the ledger without automatically removing it from the site.
6. Require owner approval for material production changes, publication of new claims, sensitive/legal statements, changes in offer/intent/URL/schema, or resolving conflicting evidence.
7. Before publication, validate the exact rendered claim against its record and destination; check SEO snippet/schema consistency and ensure not to leak internal review status, source ledger references, or process notes into commercial UI.
8. Append the decision/change event and retain prior wording/evidence.

## Future cross-agent adoption (proposal only)

Future agent instructions may point to this project-local KB after owner approval. Implementers may use only `approved_wording` within matching scope. Researchers may add evidence/findings but cannot turn claims into owner-approved wording. Reviewers independently check scope, status, freshness, and rendered use. Until separately approved, this architecture is advisory and does not change `.opencode/`, global Skills, agent permissions, deployment tooling, or publication workflow.

## Current inventory

See [`claims-register-2026-12-10.md`](claims-register-2026-12-10.md). It is a dated source snapshot of claims found in the repository and public pages consulted on that date, not a live feed.
