# Artha AI

[Open the live analytical workspace](https://artha-intelligence-lab.vercel.app) · [Architecture and operations](docs/operations.md) · [How calculations work](docs/analysis.md) · [Measured performance](docs/performance.md)

This recovery branch contains a [separate homepage, Lens, simulation, forecast and executive reports](docs/recovery.md). See the [pre-recovery parity audit](docs/parity.md). The live link above may run a different revision.

Artha turns a CSV or a plain single-sheet XLSX into an editable analysis. Select a dataset, inspect the inferred schema and ask a question. The Evidence Ledger keeps the result, calculation and chart together. Switch to the table for exact values, adjust a filter or add the result to a printable report.

The public deployment uses a bundled marketing file and synthetic education and inventory examples. Select the dataset name at the top to switch. Try **Total Clicks by Campaign Type** on the marketing data or **Average Score by Subject** on the education example. Follow up with **where Score > 60**. Public bookmarks last only until refresh or a dataset switch.

The built-in language parser supports a [bounded set of questions](docs/analysis.md). It requires no AI account or API key. No rows are automatically sent to a model. Unsupported questions get an explanation. The calculation editor exposes the available operations. The old dashboard, Puter integrations, Express server and Streamlit code remain historical experiments outside this build.

## Run the compiled local edition

With the Python environment installed and the nested client built using `npm ci --ignore-scripts` and `npm run build`, run `python -m backend.local` in the project root. This serves the examples and API on port 4173 in one process. See [local setup](docs/local.md) for private initialization and restart. To generate a portable archive after a clean build, run `python tools/package_local.py ../Artha-local.zip`. The destination must be new.

## Run locally for development

Use Python 3.13 and Node 22.14 or newer within the 22 series. From the repository root in PowerShell, start the read-only API.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn backend.api:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

For accounts, CSV uploads and durable saved plans, first follow [local storage setup](docs/operations.md#start-and-verify). Choose a separate database, key and backup path. Never expose local mode through a tunnel or hosted proxy.

Start the client from a second terminal.

```powershell
Set-Location Admin-Dash-Board/Admin-Dash-Board
npm ci --ignore-scripts
npm run dev
```

Open http://127.0.0.1:5173. Local accounts use a one-time recovery code. Store it securely. Import a UTF-8 CSV or plain XLSX up to 1 MiB. Every import creates a new ID. To correct a role, open Schema, select a field and create a revised copy. Open the dataset selector to return to an older copy or delete it. Deleting a dataset also removes its saved plans. Conversation and report drafts live only in the open page.

## Verify

Use `python -m unittest discover -s tests -v` from the repository root in the virtual environment. In the client directory run `npm run check`, `npm audit`, `npm run build` and `npx playwright install chromium`. Use `npm start` to preview the production build on port 4173. With a **disposable** local private database on port 8000, run `npm run e2e -- --grep-invert 'Sample server'` in a separate client terminal. Tests create random synthetic accounts. The [workflow](.github/workflows/workspace.yml) includes the complete setup.

- [Release and deployment](docs/release.md) describes packaging, live checks, rollback and unresolved gates.
- [Audit](docs/audit.md) records the defects reproduced before replacement and the status of the original implementations.
- [Design decisions](docs/design.md) covers the Spectral Instrument interface, responsive controls and research.
- [Operations](docs/operations.md) covers the API, database, security model, key rotation, backups, restoration and troubleshooting.
- [Load harness](tools/load_workspace.py) starts its own isolated server. It never targets a live deployment.

## History

This work continues [Snehith-0607/ai-marketing-dashboard](https://github.com/Snehith-0607/ai-marketing-dashboard) and [Dot's Artha branch](https://github.com/Manju10092006/Artha.ai/pull/1). The [previous README](https://github.com/Manju10092006/Artha.ai/blob/87b2aca197436ca382f58ff173cfe39197cac379/README.md) documents the earlier concept. Its provider and speed claims do not describe this implementation. Third-party client acknowledgments are packaged in [notices.txt](Admin-Dash-Board/Admin-Dash-Board/client/public/notices.txt).
