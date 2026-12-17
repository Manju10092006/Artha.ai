> Historical Dot checkpoint. See [current operations](operations.md) and [release procedure](release.md) before running or deploying Artha.

# FastAPI analytics query boundary

The Artha Lens client calls `POST /query` on port 8000. Both the generated-SQL and local fallback handlers now use the same read-only SQLite connection. The SQLite authorizer allows reads only against the marketing table and permits a short list of analytics functions. Results are limited to the first 100 rows and to a one MiB cell-data budget. An instruction and time budget can interrupt expensive SQLite execution. The fallback escapes identifiers taken from the uploaded schema, and a failed fallback returns a generic 503.

Earlier results were cached by query text alone. This path no longer caches them: after an upload, the same SQL reads the current dataset rather than returning the previous dataset's results.

**Verify locally** from the repository root after installing `requirements.txt` and `httpx` in a test environment:

```sh
python -m unittest discover -s tests -p 'test_query_boundary.py' -v
```

These tests use a temporary synthetic SQLite database, with provider calls mocked. They do not run FastAPI startup or access the shipped dataset. From the repository root, the FastAPI import path is `backend.api:app`.

**Scope and remaining work:** This does not add identity, tenant isolation, or upload controls; the shared write path and separate summary endpoints are unchanged. Streamlit has an independent query implementation. Some dashboard pages also request `/analysis`, which is not registered by this FastAPI entry point. Direct this patch to the Lens/FastAPI path, not those other surfaces. The 100-row bound is not pagination, and no load or provider performance claim is made.
