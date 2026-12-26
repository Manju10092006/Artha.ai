# Artha recovery audit • 87b2aca to 4e6be8b

This matrix was recorded before recovery changes. Status means reachable in the 4e6be8b release. A retained file outside the entry graph does not count as a working feature. Historical claims are distinguished from source evidence. See the separate Source-comparison.csv for the two Git blob IDs and keyword inventory of 474 source and documentation paths across both trees (430 originally). It includes the attached application copies and excludes generated bundles, environments and editor metadata. Keyword hits guide inspection and do not establish working behavior.

| Original surface or claim | Evidence at 87b2aca | At 4e6be8b |
| --- | --- | --- |
| Navigation | App.tsx registered landing, chat, login, dashboard, analytics, upload and not-found | Missing. One Workspace entry replaces the router |
| Landing | pages/landing.tsx navigation, hero, customer logos, problem, solution, features, technology, CTA, footer | Missing. Avoid unsupported customer endorsements and speed claims |
| Identity | pages/login.tsx collected email and password without verified backend identity | Retained and improved locally. Disabled on public host |
| File picker and drop | pages/upload.tsx CSV-only drop zone, progress, metadata and summary | Partial. Private file picker, no drop workflow |
| Encoding and headers | api.py and upload_handler.py read CSV with permissive encoding attempts | Partial. UTF-8 strict parsing, original field names and revisions. Legacy encoding guesses disabled |
| Excel | No Excel importer in original active upload path | Missing. New requirement |
| Preview, profile, columns, types | /summary sampled 1,000 rows. Mirror sidebar used summary metadata | Retained and improved. Full profile, preview paging, missing and duplicate counts |
| Durable upload | Original shared marketing table replacement through /upload | Retained locally as isolated encrypted immutable datasets. Hosted writes disabled |
| Automatic executive dashboard | pages/dashboard.tsx mixed defaults with data. Mirror called /analysis on a 30-second timer | Missing. One default chart. Original FastAPI has no /analysis route |
| KPI totals, leaders, segments, trend | Mirror OverviewPage and AnalyticsPage use marketing-specific mappings | Partial. Available as separate plans. No combined KPI display |
| Dashboard PDF and health badges | Mirror html2canvas export, sidebar, health check | Partial. Print report only. No dashboard download or quality summary |
| Multi-chart prompt | chat.tsx detects full analysis, sends three /query requests and prompts Puter for synthesis | Missing |
| Artha Lens | chat.tsx greeting, question gating, suggestions, typing feedback, model descriptions, error prompts | Partial. Deterministic schema grammar, suggestions and conversation panel |
| Model-backed dialogue | Puter browser calls, separate query_engine, llm_agent and Streamlit Gemini paths | Disabled. No external generation or credential requirement |
| Grouping and ranking | api.smart_sql guessed group, metric and fallback totals | Retained via bounded typed operations with explicit refusal |
| Follow-up filters | chat.tsx sends displayed records to model for sort, limit, include and exclude | Partial. Validated plan follow-ups, no unrestricted natural language |
| History and sessions | Browser localStorage stored ten questions and session messages. context_manager had a five-query FIFO | Partial. Current in-memory ledger, no persistent thread library |
| Saved analysis | Historical queries via browser history | Retained and enhanced. Private replayable plans and temporary sample bookmarks |
| Voice | SpeechRecognition or webkitSpeechRecognition | Missing |
| Confidence and unsupported input | README percentage example, model labels, keyword gate, fallback metric substitution | Partial. Typed rejection and evidence, no confidence meter |
| Chart choices | README bar, line, pie and donut. API pick_chart and per-page rendering differed | Partial. Interactive line, bar, value and table. No pie or donut |
| Scenario | Puter prompt for Current, Predicted, breakdown, risk, confidence and advice | Missing. No reproducible model in original |
| Forecast | Chat keyword only. No fit, interval or holdout implementation found | Missing. New statistical requirement |
| Detective | runAnomalyDetection asks Puter over /analysis, cards, rescan, winners and opportunities | Partial. On-demand grouped IQR only |
| Executive report | generateExecutiveReport prompts over /analysis for summary, highlights, leaders, concerns, actions and TXT | Partial. Manual ledger selection and print, CSV and JSON results |
| Query, chart, insight and suggestion engines | data_engine, query_engine, chart_engine, insight_engine, data_summary, suggestion_engine and response_formatter | Partial. Replaced with analysis, question, analytical_plan and workspace Chart |
| SQL, cache and throttling | sql_validator, cache_manager and SQL execution helpers in legacy engines | Retained as bounded capabilities. Active raw SQL disabled, cached immutable sample results and owner-scoped snapshots |
| Independent prototypes | Dashboard-Mirror product, discounts, world map and orders screens. SecondDashboard calendar, stocks, CRM, commerce, profile and template pages. Attached copies, Express maps, Streamlit and empty frontend Python files | Disabled. These prototypes are not active analytical features. No simulated transaction or geography data will be restored |
| Service controls | README describes live backend and universal two-second performance | Partial. Real API routing, CI, health and measured local workloads. No universal latency guarantee |

The priority is to restore the analytical journeys using the current owner checks and computation boundary. Keep the originals for provenance. Prohibit model-generated totals, automatic third-party transmission, browser-local private transcripts and cross-owner SQL.
