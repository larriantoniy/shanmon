# Yandex collector — local, fixture-first

Tool implementation routes to **DevOps Automator**, tests/browser tooling to Test
Automation Engineer, independent verification to Reality Checker; Orchestrator
coordinates. No separate Build-only handoff is needed for collector work.

## Safe offline commands

From the project root (Python standard library only):

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tools/yandex -p 'test_*.py' -v
python3 tools/yandex/collector.py --adapter metrica-suite --to 2026-12-08 --fixture tools/yandex/fixtures/suite.json --snapshot
git check-ignore tools/yandex/output/last-success-yandex_metrica-synthetic_fixture-synthetic.json
git diff --check
```

Without `--snapshot`, the suite prints normalized JSON. With it, stdout is only
a small receipt; data goes to `tools/yandex/output/`, locally gitignored.
Exit codes: **0** complete bundle, **3** insufficient/partial bundle
(still saved when requested), **2** input/collection/write failure.
Never use synthetic fixtures as analytics or forecasts.

## Bundle contract (schema 2.0)

`collect_metrica_suite` accepts optional evidenced history and existing goals.
The CLI supports offline `--fixture`, direct owner `--counter-id` mode, and
legacy optional `--owner-input`. Goal discovery is not implemented; unknown
goals are skipped. No goal creation/settings API exists.

- Inclusive **7/30/90 calendar-day** windows end on `--to`; immediately preceding
  nonoverlapping windows have the same nominal length. For reliable data use a
  closed day in the counter's timezone, not today's incomplete day. DST hours
  and weekday composition are not normalized; this is not an experiment.
- Intersect requests with explicit evidenced history when supplied. Without it,
  issue bounded requests for nominal ranges but keep `history.status=UNKNOWN`
  and coverage `INSUFFICIENT_DATA`. Retain returned rows; they do not prove
  historical coverage. Never infer counter installation,
  history, or missing zero-visit days from the first observed visit. API
  `query.date1/date2` is only an echoed query range, not history evidence.
- A comparison is `OK` only if both entire nominal windows and every required
  report are complete and nonempty. Otherwise `INSUFFICIENT_DATA`,
  `matched_days=null`; never compare a clipped current period to a full previous
  one. A full 90-day comparison requires **180 days** of evidenced history;
  without that evidence, collection still runs and returned observations can be
  inspected, but comparison/coverage stays insufficient.
- Sources, filtered organic search engines, landing paths, popular page paths,
  devices, country/region (not city), daily visits/users/pageviews, and existing
  goal reaches by date. Popular pages use pageview dimensions/metrics; users
  are not additive across dimension rows. Goals use `ym:s:goal<ID>reaches`,
  not invented conversion definitions. Goal names/details are discarded.
  Confirmed `goals=[]` → `NO_EXISTING_GOALS` (not an error); absent/invalid goals
  → `UNKNOWN`, goals request is skipped, other reports still run. The optional
  legacy `--owner-input` can supply evidenced goal IDs; the direct owner MVP
  does not require manual goal discovery or confirmation.
- Goal requests use **≤20 metrics/batch**, locally bounded to 50 batches (1,000
  IDs). Each batch uses the same dates and paginates independently. Merge by date
  and goal ID; missing batch/date values remain **null**, never invented zero.
  Different date sets, periods, sample/partial/error batches prevent completeness
  while preserving returned values and individual batch completeness. The local
  cap is a safety bound, not an assertion about actual counter/quotas.
- `sources` visits below **10** retain totals but mark the period insufficient.
  This is a conservative evidence floor, **not statistical significance**;
  larger totals alone do not prove SEO/conversion effects.
- API errors, sampling, rounding, changed totals/periods, duplicate overlaps,
  request caps, invalid metrics/dates and empty reports cannot become a complete
  baseline. Empty organic/goals can be legitimate; promotion is intentionally
  conservative. Per-report errors do not discard other useful reports.
- YAN-001 pagination retained: Metrica 1-based offset, 1,000 rows/request,
  max 10 per report/goal batch. Bundle request cap:
  `6 × 10 × (7 + ceil(existing_goal_count / 20))` (max 3,420).
  Malformed nested API fields produce isolated incomplete reports, not a whole
  suite crash. Webmaster remains
  independent, max six 500-row pages/TOP-3000, requested ranges ≤7 days,
  actual returned period exposed; no invented 30/90-day Webmaster history.

## Baseline renderer

After collection, use the `snapshot` filename from the command's JSON receipt
to render a compact diagnostic baseline. For example, assign its actual path to
`SNAPSHOT` (do not type the placeholder literally), then run:

```sh
SNAPSHOT='tools/yandex/output/<exact snapshot value from receipt>'
python3 tools/yandex/baseline.py --bundle "$SNAPSHOT" \
  --out reports/seo/METRICA-BASELINE-2026-12-09.md
```

The renderer creates parent directories automatically. Keep rendered analytics
in gitignored `reports/seo/`, not versioned documentation; do not commit snapshots
or derived raw-data baselines. Historical provenance is described in
[`LOCAL_ARCHIVE.md`](../../docs/LOCAL_ARCHIVE.md).

The renderer refuses non-`owner_provided` datasets (unless `--allow-synthetic`
for tooling tests), wrong schema/source, and existing output without `--force`.
Partial bundles are rendered as diagnostic reports, visibly marked
`INSUFFICIENT_DATA` or `UNKNOWN`; returned rows do not imply full coverage.
Dated attempt snapshots are valid inputs.
Never use `--force` to replace an immutable baseline. It copies values from the bundle, keeps nulls as `null`, and
never turns missing data into zero. It does not create hypotheses, claims or an
experiment. Output includes provenance and the bundle SHA-256.

Safe offline check:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tools/yandex -p 'test_*.py'
```

## Privacy and snapshots

Only normalized aggregates are persisted: no raw API responses, auth, goal
names, visitor IDs, URL query/fragment/hostname, or city detail. Page paths use
a small existing-project-route allowlist; other paths are `/[redacted-path]`.
Review any owner export before sharing: aggregate geography,
small counts and other dimension labels still deserve privacy review.
Legacy adapters retain their original contract; their stdout is **not** covered
by the new suite's path minimization. Do not share raw legacy output.

Each attempt has a unique UTC-dated JSON filename. Writes use mode-0600 temporary
files, flush/fsync and same-directory atomic rename. Only an entirely complete
bundle replaces `last-success-<source>-<dataset>-<counter>.json`.
Canonical source is `yandex_metrica`; accepted datasets are `synthetic_fixture`
and `owner_provided` (the real owner GET path). Owner counters must be positive
decimal ID strings. Dated attempts include the same namespace. Unknown
source/dataset, mixed report counters or fixture relabeling are rejected.
Collector checks every successful report's identity against the bundle.
Old unnamespaced success files are **not migrated, read or overwritten**.
Partial, empty, sampled, failed and unknown-history
attempts leave the previous success byte-for-byte unchanged. No good baseline
yet means no last-success file. A write failure exits 2 and does not truncate
the previous success. The pair of files is not a multi-file transaction.
Single-writer use only; no scheduler or locking/orchestration is installed.
Snapshots accumulate locally; owner controls retention and must not commit them.
Directory restriction is an accidental-output guard, not an OS security sandbox.

## Owner-only live entrypoint — NOT run by agents

**Do not run these commands through an agent.** In your own terminal, provide
`YANDEX_OAUTH_TOKEN` through the existing protected owner environment/Keychain
procedure. No new secret acquisition/refresh or Keychain runner was added.
Preferred owner command (no owner-input file needed):

As of 2026-12-10, the single copyable command (the 9th is the last closed day)
is:

```sh
python3 tools/yandex/collector.py --adapter metrica-suite --counter-id 107081419 --to 2026-12-09 --snapshot
```

For later runs, replace the date with the last closed day in the counter timezone. Existing
`YANDEX_OAUTH_TOKEN` transport is unchanged. History/goals remain unknown absent
evidence. The older `--owner-input` mode remains optional/legacy.

`--owner-input` remains as an optional evidenced-history/goals mode for precise
comparisons; it is not required for available Metrica statistics. The existing
single-report entrypoint remains backward-compatible, but collects sources
only rather than the full suite:

```sh
python3 tools/yandex/collector.py --adapter metrica --counter-id 107081419 --from 2026-12-01 --to 2026-12-09
```

Only the owner may supply `YANDEX_OAUTH_TOKEN` through their local protected
environment/Keychain procedure; see the
[owner-only combined workflow](#combined-metrica--webmaster-snapshot-owner-only).
Never put tokens in CLI arguments, reports, fixtures, Git or agent context.
Agents exercised this path only under mocks and did not execute Keychain commands
or live analytics requests. This does not deny the owner's actual supplied
baseline; its historical provenance is recorded in
[`LOCAL_ARCHIVE.md`](../../docs/LOCAL_ARCHIVE.md).

Validation of the cleaned-up collector against live services, genuine
history/goals evidence, real quotas/auth/timezone and data accuracy remain
owner-run follow-up; mocked tests prove code behavior only.
### Combined Metrica + Webmaster snapshot (owner only)

The combined command independently attempts both sources for **`shanmon74.ru`
only**. Metrica uses
`YANDEX_OAUTH_TOKEN`; Webmaster uses the separate
`YANDEX_WEBMASTER_OAUTH_TOKEN`. Only the Shanmon counter is configured;
Webmaster endpoint failures are isolated
and represented by safe error codes.

Webmaster OAuth scopes `webmaster:hostinfo` and `webmaster:verify` are owner
approved per official setup documentation. To authorize Webmaster, create an
OAuth app at [Yandex OAuth](https://oauth.yandex.ru/client/new), choose
**Веб-сервисы**, set redirect URI to
`https://oauth.yandex.ru/verification_code`, and select only
`webmaster:hostinfo` and `webmaster:verify`. Use the app's ClientID in
`https://oauth.yandex.ru/authorize?response_type=token&client_id=<CLIENT_ID>`,
review consent as the account owner, then store the resulting token in macOS
Keychain Access as a **Generic Password** with service
`shanmon-yandex-webmaster`, account `$USER`. Keep it separate from Metrica's
`shanmon-yandex-metrica`; never paste either token into chat, files, CLI
arguments, reports, or Git. Yandex documents a six-month token lifetime.
The known Metrica counter defaults only for SHANMON (`107081419`); the owner may
override it with `YANDEX_METRICA_COUNTER_ID`. Never infer a counter ID from a domain.

Owner-only collection workflow (paste into the owner's terminal; no agent runs
this):

```sh
set +x
YANDEX_OAUTH_TOKEN="$(security find-generic-password -a "$USER" -s shanmon-yandex-metrica -w)" || exit 1
YANDEX_WEBMASTER_OAUTH_TOKEN="$(security find-generic-password -a "$USER" -s shanmon-yandex-webmaster -w)" || { unset YANDEX_OAUTH_TOKEN; exit 1; }
export YANDEX_OAUTH_TOKEN YANDEX_WEBMASTER_OAUTH_TOKEN
python3 tools/yandex/collector.py --adapter combined --to 2026-12-09 --snapshot
status=$?
unset YANDEX_OAUTH_TOKEN YANDEX_WEBMASTER_OAUTH_TOKEN
exit "$status"
```

Agents must not execute it or inspect Keychain. This cleanup was tested offline only.
Replace the date with the last fully closed day in the counter timezone.
Exit `0` means at least one source's discovery/collection completed (inspect
per-site/per-report statuses); `3` means neither source yielded a usable
collection but a partial snapshot was still saved; `2` means collection or
write failure. The command's
JSON receipt names the dated snapshot in `tools/yandex/output/`.
Webmaster query analytics is documented as a rolling last-two-weeks view; the
request body does not set date bounds. Coverage comes only from dates in
returned daily statistics (otherwise unknown). Popular-query responses expose
date bounds and use offset pagination, capped at six 500-row pages; analytics
also pages by returned count, preserving partial rows on failure/cap. Regional
requests cover all regions and Russia region id 225. Only `/query-analytics/list`
uses documented read-only POST with documented request fields; every other
operation is GET. A missing target host is `NOT_AVAILABLE`; Metrica without its
protected token is `NOT_CONFIGURED`. The offline router
is explicit via `--fixture`; no real endpoint is used in fixture mode.
Each query's complementary URL (and each URL's complementary query) is the
API's documented popular counterpart, not an exhaustive many-to-many mapping.

Future combined snapshots omit Webmaster account/host IDs, account-wide host
discovery and duplicate nested site sections. Only explicitly targeted sites are
retained; default collection and rendering input contain SHANMON only. Schema 3.0
reports still contain aggregate search terms and paths: owner privacy review is
required, and legacy adapters are not fully privacy-minimized.

The reusable Python functions accept explicit `target_hosts` and `counters` for
independent per-site collection. There is no second-site CLI default or operator
workflow. Offline isolation tests use fictional `example.invalid` and synthetic
IDs. Unkeyed Metrica fixtures apply to SHANMON only, never every requested site.
The renderer respects explicit site sections without mixing their derived data;
it does not inspect account-wide discovery or render account/host IDs.

Render the SHANMON combined snapshot:

```sh
SNAPSHOT='tools/yandex/output/<snapshot value from collector receipt>'
python3 tools/yandex/baseline.py --bundle "$SNAPSHOT" \
  --out reports/seo/YANDEX-COMBINED-2026-12-10.md
```
