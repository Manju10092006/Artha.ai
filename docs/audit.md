# Artha baseline and release checks

This audit describes commit `f23e7ff` on top of Artha main `87b2aca`, before the workspace changes. It records what to verify on the replacement path. Severity P0 blocks using private data. P1 blocks trusting results or a production launch. P2 affects maintainability or usability. These findings do not describe the status of a live deployment.

## What ran

On Windows, Python 3.13.2, I extracted only `backend` and `tests` from `git archive f23e7ff` into an empty temporary directory. `python -m unittest discover -s tests -v` passed all 14 tests in 1.247 seconds. Starlette emitted a TestClient dependency deprecation warning. Two tests exercise locked access, seven cover the read-only query boundary and API paths, and five cover the detached owner store. Keep the SQL authorizer, table allowlist, byte, row and VM budgets as regression coverage for legacy reads. The legacy API tests explicitly expect a substitute metric when ROI is absent, so passing them does not establish analytical accuracy.

For a separate reproducible smoke test in the same disposable copy, set `ARTHA_DATASET_MODE=local-development`, use FastAPI TestClient on loopback without lifespan startup, and patch `backend.api.HAS_ADVANCED_ENGINES` to false. Never point this old upload test at a persistent installation. It replaces the shared table. No provider calls are needed.

| Step | Expected | Observed |
| --- | --- | --- |
| POST /upload with CSV header Subject,Score and 600 repetitions of Physics,72 and Math,87 | 1,200 rows, two named fields | HTTP 200, 1,200 rows, columns as an array |
| GET /summary | 1,200 total | 1,000 total |
| POST /query with “Average score by subject” | Physics 72, Math 87 | Pie chart of counts 600 and 600. Text declared Physics the leader. Suggestions included ROI and revenue. |
| Upload Item,Qty with one row X,4 and repeat the question | Explain absent fields and keep education separately selectable | Returned count 1 for X. Summary now showed only Item and Qty. |
| Separately call query_engine.generate_query with the same education question and an empty OPENROUTER_API_KEY | No invented metric | Revenue by Campaign Type |

An independent UTF-8 CSV reader found 55,555 complete 16-field records and **two trailing single-field records** after the header in `data/marketing_data.csv`. Complete records sum to 260,445,757 Clicks. The sample needs explicit handling separate from user uploads. Channel_Used contains combinations, so grouping on the original label measures combinations, not individual channel attribution.

## Product paths at the baseline

| Path | Role and evidence |
| --- | --- |
| Admin-Dash-Board/Admin-Dash-Board | Vercel configuration runs Vite with client as its root. App.tsx routes to landing, login, preview, upload, chat and dashboard. The new preview has cancellation and keyboard pagination but operates on /summary only. Login collects no credentials. |
| Same folder, server/routes.ts and storage.ts | npm dev runs an Express server with in-memory maps and unauthenticated chat and dataset metadata routes. Its /api/datasets conflicts with the new FastAPI contract. The static Vercel build omits this server. |
| backend/api.py | Port 8000 FastAPI service. Health remains accessible while other endpoints require explicit local mode plus loopback. Summary, upload and query share one marketing table. Dot removed stale SQL-result caching from data_engine.run_query. owner_dataset_store.py is an independent, unwired storage prototype. |
| Dashboard-Mirror | Separate client with hard-coded localhost /analysis polling, /summary and links to port 3000. No such analysis route on the baseline FastAPI app. |
| SecondDashboard/Admin-Dashboard | Separate React template. pages/analytics.tsx supplies static KPI and ROI arrays. Neither this client nor either nested attached_assets application is the main Vite entry. |
| streamlit_app/app.py and frontend | Standalone Streamlit uses a separate SQLite connection, generated sample fallback and Gemini provider, including direct pd.read_sql_query. The root frontend Python files are empty. These paths do not inherit the API's guards. |

## Prioritized backlog with acceptance conditions

Paths referring to client code below are relative to the primary app. Keep these checks in regression coverage as legacy code moves out of the release path.

| Priority | Root cause and impact | Release check |
| --- | --- | --- |
| P0 | backend/upload_handler.store_dataset and data_engine.load_base_data both use replace. api.startup_event reseeds on local start. Owner store has no authenticated caller. | Two accounts upload the same filename concurrently, retain distinct datasets over restart, reject cross-owner reads, writes, saved plans and deletes and restore into an isolated environment. |
| P0 | backend/context_manager has a process-global five-question queue. chat.tsx saves chatSessions and queryHistory in localStorage. insight_engine constructs provider payloads from result rows. client/index.html loads remote Puter and html2canvas scripts. | No provider or third-party script receives data. Switching account or dataset mid-request cannot reveal earlier rows or context. Inspect network and persistent browser storage. |
| P0 | api.py configures wildcard credentialed CORS. Loopback by itself cannot authenticate the user. Express and Streamlit offer parallel unscoped paths. | Serve only the intended client and API. Check hostile origins, forged owner fields, expired sessions, CSRF protection, locked hosted writes and default private data denial. |
| P0 | Root marketing.db is tracked, distinct from the runtime backend/marketing.db. Five tracked Replit state DBs also include WAL and SHM files. Ignore rules cannot protect already tracked files. | Keep build artifacts and static roots allowlisted. Review provenance and repository history with the owner before any redistribution, rotate exposed credentials if found, and handle history remediation separately. No database contents inspected for this inventory. |
| P1 | api.summary_endpoint counts a LIMIT 1000 sample. upload.tsx expects numeric columns and column_names while the ordinary API returns an array in columns. Alternate upload path rereads a consumed file stream and leaks exception text. | One schema and count contract for all valid uploads. Verify pagination after row 1,000, UTF-8, duplicate headers, malformed rows, missing cells, byte limits and safe errors. |
| P1 | query_engine fixes the schema and fallback to marketing. api.smart_sql substitutes metrics, basic_insight assumes the first row wins, pick_chart uses row count, response_formatter converts missing values to zero. | Compare grouped, filtered and ungrouped values with independent fixtures. Refuse unknown metrics and unsupported requests. Make tie, missingness, unit, ordering and time semantics explicit. |
| P1 | dashboard.tsx supplies fallback data and exports values by joining with commas. Sidebar defaults to a marketing dataset and calls an absent endpoint. | No fictional values on failures. Reopen a saved plan after switching. Round-trip quoted and multiline export fields and neutralize spreadsheet formulas. |
| P1 | Python requirements unpinned, no workflow in baseline, Vercel SPA catch-all and localhost fallback in client/src/lib/api.ts. Blocking pandas and SQLite operations run in async endpoints. | Verify clean installs, routing, dependency checks, synthetic staging workflow, resource limits and representative load. Treat production access, protected storage, backup recovery and rollback as separate gates. |
| P2 | More than 2,600 nonblank lines in chat.tsx combine data access, provider handling, conversation and rendering. HTML maximum-scale=1 restricts zoom. | Separate transport, exploration, calculations and conversation. Verify keyboard focus, zoom, narrow views, reduced motion, errors, loading and empty states with the real service. |

The test run above covers the original branch only. Recheck the replacement using current tests and [measured load results](performance.md). Preserve unverified local checkouts, experimental source and commit history independently of what is reachable in the release build.


## Release review

Dot's subsequent b44113b fixed the upload response for the shared store. The integrated test now asserts both the confirmed counts and names and the continued existence of both datasets after a rejected import. The active entry points are App.tsx, client/src/workspace and backend.api. Old Lens, Express, Mirror, Streamlit and dashboard template source remains outside the client module graph and deployment allowlist. Running those historical servers separately is unsupported.

- Access control and storage. Local signed-in uploads are immutable, encrypted and owner-scoped. The sample deployment refuses accounts and writes. The shared table, wildcard CORS, startup reseed and provider fallback are absent from the active path. The older tracked artifacts still require separate historical review.
- Analytical accuracy. Full profiles, strict parsing, structured plans, single-source charts, filter evidence, time coverage warnings and IQR screening replace inferred marketing fallbacks. Tested questions use synthetic education and inventory files and a digest-pinned marketing sample. Unrestricted natural language, causal inference, scenario simulation and forecasting are outside the current grammar.
- Client. Removed browser AI scripts and the dependency on missing endpoints. The initial Vite bundle was 1,016.14 kB JS, 305.25 kB gzip. The release measured 219.46 kB JS and 72.66 kB gzip. npm audit initially reported 27 advisories. The reduced dependency set was updated and audited again. Only active client source, browser tests and Vite configuration participate in type checks.
- Release controls. Browser tests use the running API. The workload and restore tests apply to a local machine. Neither test resolves the production gates in the release guide. The minimum acceptance scenarios involving hosted private identity and storage remain open.
