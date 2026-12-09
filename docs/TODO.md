# TODO — parked / deferred work

Durable, version-controlled list of intentionally-deferred work (the
counterpart to the ephemeral in-app task chips). Bugs and flaky tests live in
[`ISSUES.md`](ISSUES.md).

## Billing
- **Activate Stripe billing.** The service is built + mounted
  (`/api/v1/customer/billing{,/checkout,/portal,/webhook}`) but returns 503
  `billing_not_configured` until configured. To activate: set `STRIPE_*` +
  `BILLING_*` env vars (`.env.example`), `IDENTITY_DATABASE_URL` +
  `AUTH_ENABLED=true`, start the identity Postgres + run its migrations, then
  verify the endpoints for an authed session. Code: `app/services/billing/`,
  `app/api/auth_dependencies.py::get_billing_service`.

## Research page — premium screener (spec: [`research_page_spec.md`](research_page_spec.md))
**P1 shipped** (PR #27, 2026-11-05): EOD preset rankings (momentum / gainers /
losers / most-active / streaks) over the top-1000 `ohlcv_daily` universe,
guarded against ticker-reuse garbage; `GET /api/v1/research/rankings` + the
research page with preset tabs and row actions. Verified sane against live data.
Remaining phases, in order:
- **P2 — Custom builder.** Criteria UI (return / $-vol / streak / RSI / %-from-
  52w-high / above-below SMA) + extend `app/services/screener` + the
  `POST /api/v1/research/screen` endpoint (declared in the spec, **not built**).
- **P3 — Live Movers tab.** Intraday movers from streamed `ohlcv_1m` resample +
  `/movers` provider fallback.
- **P4 — Save screens.** Per-user `saved_screens` table in identity Postgres +
  save/load/manage.
- **Gating for production.** The route sits behind `require_subscription`
  (no-op in dev). A paid launch needs **Stripe billing activated** (see Billing
  above) — otherwise the premium screener is open to all.

## News → Alerts + Economic hub (design: [`product/news_alerts.md`](product/news_alerts.md))
Shipped + **activated 2026-06-28** (`NEWS_INGEST_ENABLED=true`): EDGAR filings
(relevance-filtered, AI-summarized) + FOMC (Fed RSS) + BLS (CPI/jobs/unemployment)
+ BEA (GDP/PCE) → CH `news_items` / `economic_data`, served to the News feed +
daily digest, the Economic page, and the AI via the `get_news` / `get_economic_data`
MCP tools. Free sources only; licensing-clean (link, never republish).
Deferred next steps:
- **Per-user scoping + tiering.** Today the feed/digest are global. Add per-user
  watchlist scoping (the relevance filter already resolves the active universe;
  extend to a customer's watchlist) + per-user alert state (read/unread, dedup)
  in Postgres, and plan-tier entitlements (watchlist-only vs all-markets, alerts/
  day, AI-summary access, real-time vs digest). Ties into Stripe billing above.
  The natural next step toward monetization.
- **Delivery channels.** v1 digest is in-app only. Add push/email/webhook
  delivery of the daily digest + high-materiality alerts (reuse
  `ALERT_WEBHOOK_URL` for a Slack/Discord-style post; email needs a provider).
- **More macro (optional).** Same `EconService` pattern: BLS PPI/retail sales,
  BEA personal income. Add a series to the catalog + (BEA) a NIPA table/line.
- **Phase 2 (optional).** RSS media headlines (link + AI summary, terms-checked
  sources only — no scraping); embedding-based dedup; sentiment surfaced in the
  News UI; earnings (needs a free/robust source — see calendar 2c).
- **Ops:** BLS is keyless (25 req/day) — add a free `BLS_API_KEY` for 500/day if
  polling more often. `BEA_API_KEY` required for GDP/PCE (set in `.env`).

## Market calendar — events (design: [`data/market_calendar.md` §12a](data/market_calendar.md))
Shipped (Phase 2a): computed OPEX/quad-witching + seeded FOMC on the calendar.
Free + production-robust only (no runtime HTML scraping).
- **2b — dividend/split ex-dates.** Sync corp-action ex-dates from the lake
  into the CH `market_events` table (already created): dividends from
  `equities.market_corp_actions` scoped to the active stream universe (avoid
  flooding the grid), splits from `equities.market_splits` market-wide.
  Idempotent sync (mirror `ch_reconcile`) + a CLI backfill. The read path
  (`app/services/market_events.py::ch_events`) + frontend already pick these
  up — additive, no API/UI change.
- **2c — earnings.** Deferred: no free + robust source (Schwab exposes none;
  Polygon earnings = paid Benzinga). The `market_events` model already
  supports `event_type='earnings'`. Revisit when a free source exists or
  billing funds a paid one (Finnhub / FMP).
- **Annual seed refresh.** `data/market_events_seed.json` holds FOMC decision
  dates (sourced to federalreserve.gov). Verify/extend annually; CPI/NFP/GDP/
  PCE can be added with the same shape once verified against BLS/BEA. Optional:
  a reviewed dev-time scrape-to-seed script (never a runtime dependency).

## Data / lake (ops)
- **Polygon flat-files subscription renewal.** `equities.polygon_raw` is
  frozen at 2026-06-12 until the (expired) Polygon/Massive flat-files
  entitlement is renewed; once renewed, re-run the equities Polygon nightly to
  fill the gap. Cold tier only — does not affect ClickHouse freshness (Schwab
  feeds the hot tier).
- **`ohlcv_daily` grouped-daily nightly runs ~2–3 days behind.** The top-1000
  daily feed (Polygon grouped-daily REST → `polygon_daily_raw` → `ohlcv_daily`)
  IS refreshing again — 1,050 symbols through last close 2026-11-02 as of
  2026-11-05 — but it lags the current trading day by a few sessions. This is
  the freshness source for the **Research page** (premium screener), which
  labels results "as of {last close}", so the lag is cosmetic, not a blocker.
  Confirm the nightly is scheduled and keeping pace in the AWS deployment (same
  question as the other hardcoded-path scheduled jobs below).

## GEX / dealer-flow research (chapter opened 2026-07-02 — GEX-0 in research/findings.md)
Collection flywheel is LIVE: `OPTIONS_SNAPSHOT_ENABLED=true`, 40-name
pre-registered universe, 15-min cadence, 30 strikes → `options.*` lake
(first cycle verified: 34/40 underlyings, 23,777 GEX rows; per-symbol
transient fetch errors self-heal next cycle). Snapshots collect ONLY while
uvicorn runs — weekday uptime = sample completeness. Historical backfill is
impossible honestly (no OI outside Polygon's 403 tier); the forward dataset
IS the moat.

Next steps, in order:
1. **Methodology validation (before ANY study reads the numbers):** audit
   sign conventions (dealer-long-call assumption), greeks source (Schwab vs
   computed), flip-point/wall math in `app/services/options/` against raw
   chains; add golden tests. The EXP-34 lesson applied preemptively —
   validate the instrument first.
2. **Collection health check (~daily for the first week):** ingestion_runs
   `options_snapshot_refresh` + per-cycle underlying counts; confirm all 40
   names appear across cycles; watch OPEX-week (monthly expiry) captures.
3. **GEX-1 wall-pinning study (~2 weeks of data):** cross-sectional — does
   |spot − nearest wall| predict intraday range compression near walls?
   Cross-section over 40 names substitutes for calendar depth.
4. **GEX-2 regime study (~2-3 months of data):** net-GEX sign vs next-day
   realized vol + trend-vs-chop; OPEX-week effects. Pre-register criteria
   before running.
5. **GEX-3:** GEX-regime conditioning of the swing system + alerts; fold
   into the paper falsification loop.
Related standing item: Schwab stream expansion (momentum-candidate superset
+ 1m level-watching) serves swing alerts, the day-trading corpus, and
intraday GEX-vs-price studies.

## Strategy R&D — MCPT extensions (parked)
- **Fitness-across-permutations (Build Alpha "pre-simulation" use).** When
  parameter searching resumes (walkforward_search / improve_strategy),
  average the selection fitness across the real history AND K permuted
  variants (`permutation.permute_frames`) so parameters fit to the one
  historical sequence are penalized during selection, not just caught
  after. Only worth wiring if a family survives the EXP-39 battery and
  earns further parameter work. Source: buildalpha.com/monte-carlo-permutation.

## Reporting — quantstats tearsheets (parked until the paper record has meat)
Add `quantstats` (prefer the maintained `quantstats-lumi` fork, pinned) as a
REPORTING-ONLY dependency: monthly HTML tearsheets for the FOMC paper
strategies (rolling Sharpe, drawdown table, benchmark-relative) attached to
the findings doc, and a cross-check on the sim engine's metric math. Engine
metrics stay canonical; quantstats renders, never validates — it has no
nulls/FDR and must not creep into the promotion gate. Trigger: first
monthly paper-record review (~Aug 2026, after the 2026-07-29 FOMC trades).

## Vol Premium — remaining build
Data state, validated baseline and known gaps:
[`options_vol_premium_state.md`](trading/options_vol_premium_state.md). Merged to main
2026-11-03 (PRs #28, #30-33).

- ~~**Historical premium percentile.**~~ **DONE 2026-11-03.**
  `vol_premium_history`: 81,015 rows, 40 symbols, 2016-01 → 2026-08, built by
  `scripts/build_vol_premium_history.py`. GJR-GARCH refit monthly with the
  variance rolled daily; no look-ahead, tested by rewriting the future after a
  cut point and asserting no past forecast moves. Wired through service + CLI.
- **API + page.** `routes_vol_premium.py` + `vol-premium.tsx`, per spec §5.
  **The only thing left before this is a product** — the engine, the baseline
  and the percentile all exist, but nothing in the app can reach them; the sole
  entry point is `scripts/vol_premium_screen.py`. Needs a scheduled job writing
  to ClickHouse first (a GARCH fit per symbol is ~0.2s, so 40 symbols is ~8s:
  fine for a job, unacceptable on a page load).
- **Backtest the premium.** Ten years of history makes it possible now. MCPT,
  pre-registered in `research/hypotheses.md`, before any return claim.
- **Reparse the lake's canonical option quotes.** Deprioritized: ThetaData
  covers history better and the rebuild is slow. Raw payloads are intact so it
  stays recoverable. NOTE: do it as a full-table rebuild, never an upsert —
  PyIceberg falls back to copy-on-write and rewrites every matching file
  (>10 min for a single symbol).

## Nightly 1-minute backfill for the 115 stream-capped symbols
Schwab streams only **300** equity symbols for this account — a hard
subscription cap, confirmed 2026-11-03, not fixable in code (see
`schwab-300-symbol-account-cap` in ISSUES). The other 115 of the 415-symbol
universe receive **nothing** live.

**REST is not subject to that cap, and returns full 1-minute history** —
verified on symbols that are silent on the stream:

```
SBUX 487 bars · WMT 819 · SHOP 572 · XLF 535 · SCHW 412   (Nov 2-3, 1m, via REST)
```

So the shape is: stream the 300 live, backfill the other 115 nightly at the
**same 1-minute resolution**. All 415 end up with complete intraday history;
the 115 simply lag by a day, which costs real-time alerting on them and costs
research nothing.

- **Not happening today.** Checked 2026-11-02, 10-30, 10-29: **zero** 1m bars
  for any of the 115. This is new work, not a config flag.
- **The machinery exists.** `scripts/schwab_history_backfill.py` already pulls
  REST 1-minute bars into `equities.schwab_universe`; it is simply not run
  against the symbols that need it. Scope is roughly: pick the universe
  symbols NOT currently delivering, run that puller for them nightly, then
  `rebuild_ch_from_lake` / `fill_ch_from_lake` for the CH side.
- **Load-bearing, so monitor it.** Schwab's 1-minute history reaches back only
  ~48 days. Miss this job for more than ~7 weeks and that window is gone
  permanently — exactly how the 2026-08→11 options gap became unrecoverable.
- **Do it in the AWS session.** Where this runs and how it is alerted is a
  deployment question; building it before that means building it twice.
- **Update 2026-12-02 (AWS audit): still not built, and the gap is bigger than "lags a day".**
  Lake `equities.schwab_universe` holds **zero** minute rows for the un-streamed symbols outside the
  one window backfilled by hand (SPY, for example, has rows only for 2026-11-11 from the
  2026-12-02 manual run; none for 11-09/10/30, 12-01, 12-02). Cause: `nightly_schwab_refresh` finds gaps per
  DAY, and a day the 300 streamed symbols already populated counts as loaded for everyone — the
  "gap-detection single-symbol poison" in a new form. The charts still work (the hydration tier fetches on
  view) but nothing is stored, so SPY, the `XL*` sector ETFs and S–Z have no minute history.
  **Design to approve:** make the nightly gap detection per (symbol, day) over the Schwab 48-day window and
  run it for all active symbols with a 0.2 s pacing; log per-symbol outcomes (a symbol error must not look
  like a successful day). This is the missing "auto-run backfill" for the AWS deployment.
- **Hand-backfilled 2026-12-02 and 2026-12-09 (one-off, not automated).** Lake and ClickHouse now hold full minute days
  for all 415 symbols for 2026-11-11..27 (12 sessions), and for the 115 un-streamed symbols also 2026-11-09, 11-10,
  11-30..12-07, plus 2026-12-08 for everyone. **Still partial for the 300 streamed symbols** (stream was down; the
  backfill script appends whole days, which would duplicate the rows already stored): 2026-11-09 (before 15:35 ET),
  11-10 (after 15:35 ET), 11-30 (before 09:50 ET), 12-07 (after 09:52 ET) and 12-09 (before 13:50 ET). **Not covered
  by anything**: 2026-12-09 for the 115 un-streamed symbols (fill it after the close). Schwab's 48-day window means
  the oldest of these (2026-11-09) must be filled before about 2026-12-27 or it is gone. The per-(symbol, day, minute)
  gap healer above would close all of it without manual runs.
- **Related and more important than the backfill itself:** the health panel
  must compare *delivered* against *subscribed*. The cap hid for three months
  because `/stream/status` reported 424 subscribed while 131 delivered nothing,
  and nothing anywhere compared the two numbers.

## Identity / auth — optional enhancements
Core flows are **production-ready** (signup, login, logout, session isolation,
tenant scoping, audit trail). Local dev must use `scripts/dev/run_auth_api.sh`
— see [`architecture/runbook.md`](operations/runbook.md#auth-enabled-local-development)
for why a bare uvicorn breaks auth silently. Module:
[`app/services/identity/README.md`](../app/services/identity/README.md).

- **MFA enforcement** (~2-3h, high value). Wire TOTP and SMS OTP into the login
  flow — the service stubs already exist in
  `app/services/identity/mfa_service.py`. Extend the login endpoint in
  `routes_customer_auth.py` to check a user's `mfa_required` flag and issue a
  challenge, wire `verify_totp()` / `verify_sms_otp()`, enable MFA device
  tracking in the Cognito user pool, and add the frontend code-entry dialog.
  Required for compliance-driven customers.
- **Provider credential management UI** (~3-4h, high value). Let users
  link/unlink their own Schwab and Polygon credentials per account instead of
  one hardcoded set in `.env`. `provider_session.py` has the foundation; needs
  `/providers/connect` + `/providers/revoke` endpoints, a "Connected Accounts"
  settings page, and a storage decision (AWS Secrets Manager vs encrypted DB
  column — pick one).
- **Link Stripe customer to Cognito user** (~1h). On signup, create the Stripe
  customer and store `stripe_customer_id` on the `users` row, so billing events
  tie to accounts. Prerequisite for the Billing activation above.
- **Audit dashboard** (low priority). UI over the existing security-event trail
  (login attempts, session creation, account changes) per account.

## Futures lake — optional enhancements
Production-ready for backtesting. Pipeline and nightly behaviour:
[`architecture/README.md`](architecture/README.md#4-the-futures-pipeline-mirror--raw--continuous).

- **Parse session-aggregates** (~1-2h, low priority). The mirror already
  captures Polygon's `session_aggs_v1/` (daily bars) alongside
  `minute_aggs_v1/`, but only the minute → raw → continuous path was built. Add
  `scripts/polygon_futures_parse_session_daily.py` parallel to
  `polygon_futures_parse_raw.py`. No new Polygon calls needed. Niche — Schwab
  nightly already covers recent days.
- **Move the nightly rebuild to CodeBuild** (~30 min + IAM approval). Roll-day
  rebuilds (~1-2 min per root) currently run in the API event loop via
  `asyncio.to_thread`. Blocked on an IAM grant:
  `stockalert-codebuild-silver-role` needs `glue:CreateDatabase` +
  `glue:PutTable` on the `futures` namespace (it has equities only).
  `scripts/codebuild/buildspec_futures_parse_raw.yml` is the template.
- **Archive the flat-file mirror** (~15 min, cost only). The 88 GB
  `polygon_flatfiles_mirror/` plus trades files are write-once and read-never
  after parsing. An S3 lifecycle policy (Intelligent-Tiering at 30d, Glacier at
  90d) saves ~$2-3/month with no correctness impact.

## Frontend: 60 hand-declared types duplicate generated OpenAPI schemas
`frontend/src/api/queries.ts` declares 85 shapes, **60 of which already exist**
in `src/api/types.gen.ts` as `components["schemas"][...]` — effectively a
parallel type system. Nothing is broken today; the hazard is **drift**: the
backend changes a shape, TypeScript still compiles against the hand-written
copy, and it fails at runtime instead of at build time.

**Deliberately not done before the AWS deployment** (decided 2026-11-05): it
touches every page's data layer for zero functional gain, which is the wrong
risk to take on the eve of a deploy. Land it early in the next cycle instead.

- **Root cause is already fixed.** `npm run codegen` needs a running API, so it
  got skipped and `types.gen.ts` went months stale (missing `/api/v1/ppl/*` and
  `/api/v1/health/freshness` entirely) — which is what let the duplicates
  diverge unnoticed. `tests/contract/test_openapi_types_in_sync.py` now fails
  the suite when a schema is missing from the generated file.
- Migration order: start with the newest shapes (PPL, freshness), which have
  had the least time to be depended on, then the high-traffic ones.
- Replace `fetchJson<T>(path)` with the typed `openapi-fetch` client wherever a
  generated path exists, so the URL is compile-checked too. 11 call sites.
- Keep `fetchJson` only for endpoints genuinely absent from the schema, with a
  comment saying why.

## AWS dev box — cost and operations improvements (audit 2026-12-02)
Not needed to run the box today; ordered by value. Cost figures are Cost Explorer, last 30 days
(about $91 total: EC2 compute $45, S3 $29, EBS $15, public IPv4 $3, Route 53 $1, snapshots $2).

- **Compute Savings Plan.** The `t4g.large` runs 24/7 (about $48/month on demand). A 1-year,
  no-upfront Compute Savings Plan is roughly 25-35% cheaper (about $12-17/month). It is a spend
  commitment, so it is the operator's decision; wait until `worker-cpu-saturated-credit-surplus` is
  resolved so the instance size is settled first.
- **S3 GET requests are $9.6 of the $29 S3 bill** (about 24M GETs/month; storage is $15.7). Find the
  caller — likely Iceberg metadata/planning reads from the 5-minute `live_lake_writer`, the options
  upserts and `lake_completeness_guard` — and cache catalog/metadata or lengthen cadences.
- **AWS Budget.** No budget exists. Add a monthly budget (about $120) with an email alert so a runaway
  loop or a forgotten instance shows up before the invoice.
- **Idle devbox volume.** `stockalert-devbox` is stopped but its 100 GB gp3 volume costs about $8/month;
  snapshot-and-delete it, or shrink it (the dev box root is 23 GB used of 100 GB, so 50 GB would do for
  new instances).
- **Alarms that do not exist yet:** Schwab token days-left and REST-auth failure (spec: auth/token
  automation), `ch_state_snapshot` / nightly job failure (alert on `ingestion_runs.status='error'`), and
  the paper-pipeline cron not running (already listed above). The Route 53 health check only proves
  `/health` on the api container; it cannot see a dead stream or a failed nightly.
- **Multi-day gap healer.** The nightly jobs only look at the previous day, so an outage longer than one
  night (2026-11-10..30) is not healed by itself. A "heal everything missing in the 48-day window" mode in
  the nightly (per symbol) would have closed it without a manual backfill.
- **Confirm the SNS email once** (see `alerts-topic-has-no-subscribers`) before relying on any alarm.

## Scheduled tasks and the laptop (AWS deployment) - mostly resolved 2026-11-06
`daily-paper-trade-momentum` is **retired**: the dev box's cron (`infra/dev/cron/stockalert`,
23:30 UTC Mon-Fri) runs `scripts/paper_daily_pipeline.py` in the `worker` image against the box's
ClickHouse, and the laptop task was disabled in the same change. Never enable both: two runs
double-advance the forward paper record. The paper files live on the `paperdata` volume and the
nightly state snapshot carries them to S3. The versioned copy in
[`.claude/scheduled-tasks/`](../.claude/scheduled-tasks/README.md) is kept for history.

- **Still open: `ewt-email-scan`** needs access to the operator's inbox, so it stays on the
  laptop. It writes only `ewt/` (committed), nothing in the lake or ClickHouse.
- **Still open: alerting** when the box's cron does not run or the pipeline exits non-zero (the
  pipeline logs to `/var/log/stockalert-paper.log`; nothing watches it yet).

## Public marketing landing page (AWS deployment)
Not built. Decided 2026-07-05 and still the plan of record:
[`product/customer_surfaces.md`](product/customer_surfaces.md) Part 2.

- **Separate static site on S3 + CloudFront**, deliberately decoupled from the
  app: no coupling to auth or customer data, so minimal attack surface, and
  cheapest to run.
- Apex / `www` serves marketing; the app stays on `app.` / `/app`.
- Sections: hero, features (alerts, backtesting, the honest forward track
  record, AI assistant), pricing → CTA into Cognito signup / Stripe checkout.
  **Both of those already exist**, so this is a static site plus two links.
- Deploy is a bucket sync + CloudFront invalidation; no server.
- Sequence it with the rest of the AWS work — it shares the CloudFront/DNS
  decisions, and doing it separately means making them twice.

