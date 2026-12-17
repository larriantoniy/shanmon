---
name: project-audit
description: Conduct a bounded SHANMON SEO, UX, or technical audit and turn evidence into prioritized, measurable recommendations without editing the site.
---

# SHANMON Project Audit

Use for a requested audit or research task. This skill is a method, not permission to access accounts, edit the site, or change SEO/content. Follow `AGENTS.md`, `PROJECT_STATE.md`, and the assigned agent's permissions.

If the audit requires local tooling or tests, hand implementation to DevOps Automator or Test Automation Engineer through Orchestrator. These technical roles have normal project-development permissions; research remains non-mutating and authenticated live analytics remain owner-run.

## Method
1. Define one decision question, surface, date/window, available sources, and exclusions. Stop research at minimum sufficient evidence for next action.
2. Inspect only relevant evidence. Use the existing stack and actual project data; never assume access to Yandex accounts/analytics. Use browser tools only if technically exposed and within their configured scope.
3. Label each statement **verified fact**, **direct observation**, **hypothesis/inference**, or **unknown**. Cite file/path, source, date, and method where available. Separate product facts from page copy; consult `docs/PRODUCT_FACTS.md`.
4. Do not fabricate customer evidence, product/commercial claims, rankings, search volume, conversion metrics, or statistical confidence.
5. For each recommendation provide:
   - priority P0–P3 and evidence/confidence;
   - observed issue and affected user/business outcome;
   - expected business effect (qualitative unless measured data supports quantification);
   - effort/dependency and risk;
   - objective acceptance criteria and an appropriate validation/measurement plan.
6. Preserve current Vite/HTML/CSS/Vanilla JS architecture. Do not recommend mass low-value pages, keyword stuffing, or SEO/content changes outside the existing local grant and assigned scope; production still requires separate permission.
7. Deliver the relevant evidence, source/confidence, UNKNOWNs, and a concrete safe next action or essential blocker. Missing Wordstat alone does not block a useful local experiment. Keep detailed evidence in a report only when the task calls for one.

Audit findings are recommendations, not user approval or proof of causal impact. Treat UI/UX Skills as heuristics, not user research.
