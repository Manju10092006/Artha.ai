# Artha workspace performance

**100 independent local sessions completed 3,820 checked API requests with zero errors or timeouts.** The sustained phase issued 3,000 requests over 31.85 seconds. It reached 94.18 requests per second with p95 of 113.9 ms. All operation budgets passed on this workload. Production capacity remains unverified.

## Release rerun

A [separate run on the release code](release-performance.json) on 18 December at 01:03 IST also passed all 3,820 checks with 100 independent users. The sustained phase took 33.09 seconds, throughput was 90.66 requests per second and p50, p95 and p99 were 40.1, 268.3 and 511.5 ms. The upload and uncached filtered spikes had p95 of 2,231.9 and 1,916.3 ms. Recovery p95 was 50.6 ms. The harness shared the host with concurrent browser testing. Use this run to evaluate the shipped code. The earlier run below provides a comparison under different machine contention.

## Scope

The [raw run](performance.json) records a real HTTP workload against a fresh loopback API. The script cannot target a remote service. It launches a single Uvicorn process bound to an OS-assigned port on 127.0.0.1 with proxy headers and access logging off, warning-level logs, an isolated temporary SQLite database and key, and no backup destination. It checks the database after graceful shutdown and removes the temporary directory. No external model, paid infrastructure, production accounts or private data were used.

Run from the repository root inside the backend virtual environment after installing the project dependencies.

```sh
python -m pip install psutil==7.2.2 httpx==0.29.0
python tools/load_workspace.py > local-run.json
```

Phase summaries go to stderr and the full report goes to stdout. Compare a fresh run with the checked-in report. The JSON includes line-ending-normalized input hashes, exact versions and the local start time. Results vary with machine contention and storage latency.

## Test design and objectives

Use one persistent [HTTPX async client](https://www.python-httpx.org/async/) per virtual user with an independent cookie jar and connection pool. This uses the [closed model](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/open-vs-closed/) because each user waits for a result before proceeding. A slow server reduces offered load in this model. The figures cannot establish maximum sustainable arrival rate. The Python harness keeps service launch, validation, monitoring and cleanup in one command.

Following [k6 threshold guidance](https://grafana.com/docs/k6/latest/using-k6/thresholds/), the script exits unsuccessfully on a missing operation, any failed request or check, a p95 over 1,000 ms for list, profile, preview or switch, a p95 over 3,000 ms for registration, upload or any analysis, or incorrect database count or integrity. These are local engineering targets. They apply by operation over the run. The 12-second request deadline includes network time. Timings also include JSON decoding and assertions. Percentiles use the nearest rank.

1. Register 100 accounts with independent random passwords and a client limit of three simultaneous registrations. Each successful registration returns a session. Session resolution and owner checks continue during the workload. This measures authentication setup without sending 100 simultaneous password hashes.
2. Upload 100 different inventories simultaneously, all named inventory.csv. Each file contains 250 records and three fields, SKU, Category and Units. Together they contain 497,167 CSV bytes. Repeated names and distinct values let the client catch stale reads or mixed owners.
3. Each journey lists exactly the public sample and that user's upload, checks the private profile, pages 15 rows at offset 20, asks “Sum of Units by Category”, switches to the public sample and computes total Clicks. The client checks SKU ownership and four subtotals against independent Python counters. For marketing it expects 55,555 usable rows and 260,445,757 Clicks, independently summed from the source CSV.
4. Normal and growth run one journey with 10 then 50 users. Sustained runs five journeys per user with 100 users. Each operation including the last is followed by a 150 ms pause or a one-second pause in sustained. Throughput includes pauses. The two spikes each issue 100 requests together, first for repeated total Clicks and then for Clicks over 5,000. The latter bypasses the public result cache and checks 21,500 matches totaling 173,099,374. Recovery repeats normal immediately afterward.

## Results on 18 December 2026

The driver shared the Windows 11 machine with the API. The machine had a Core i7-13650HX, 14 physical cores, 20 logical processors and 15.7 GiB RAM. The backend virtual environment used Python 3.13.2, SQLite 3.45.3, FastAPI 0.168.1, Uvicorn 0.58.0 and HTTPX 0.29.0.

| Phase | Users | Peak in flight | Requests | Seconds | Req/s | p50 ms | p95 ms | p99 ms | CPU cores | RSS MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| accounts | 100 | 3 | 100 | 1.95 | 51.25 | 55.3 | 65.2 | 129 | 2.03 | 180.1 |
| ingest | 100 | 100 | 100 | 1.75 | 57.27 | 980.9 | 1587.7 | 1659.4 | 0.72 | 158.7 |
| normal | 10 | 10 | 60 | 1.16 | 51.86 | 28.4 | 62.2 | 69.7 | 0.38 | 158.7 |
| growth | 50 | 50 | 300 | 1.42 | 211.34 | 41.4 | 189.7 | 207.5 | 0.89 | 158.7 |
| sustained | 100 | 100 | 3000 | 31.85 | 94.18 | 26.9 | 113.9 | 235.4 | 0.56 | 160.5 |
| spike | 100 | 100 | 100 | 0.43 | 230.81 | 334.6 | 384.5 | 390.8 | 1.12 | 159.9 |
| filtered | 100 | 100 | 100 | 2.51 | 39.88 | 2127.3 | 2464.4 | 2493.7 | 0.97 | 164.2 |
| recovery | 10 | 10 | 60 | 1.17 | 51.49 | 29.5 | 66.5 | 70 | 0.23 | 161.1 |

The peak in-flight column counts unfinished client requests. The API independently peaked at 100 pending requests sampled every 10 ms against a limit of 160. Pending includes executing and waiting requests. This measurement cannot isolate queue time. [psutil](https://psutil.io/) measures mean service CPU as the change in user and system CPU seconds divided by elapsed wall seconds, and samples peak API resident memory about every 100 ms. Shorter spikes can be missed. Client resource use is excluded.

| Operation | Requests | p50 ms | p95 ms | p99 ms | p95 budget ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| register | 100 | 55.3 | 65.2 | 129 | 3000 |
| upload | 100 | 980.9 | 1587.7 | 1659.4 | 3000 |
| list | 570 | 29.4 | 238 | 275.4 | 1000 |
| profile | 570 | 31.7 | 108.4 | 124.7 | 1000 |
| preview | 570 | 29.1 | 92.7 | 133.5 | 1000 |
| inventory | 570 | 40.2 | 112.5 | 131.1 | 3000 |
| switch | 570 | 21 | 56.3 | 69.8 | 1000 |
| marketing | 670 | 29.5 | 342.5 | 384.2 | 3000 |
| filtered | 100 | 2127.3 | 2464.4 | 2493.7 | 3000 |

Every phase and operation had zero failed checks, HTTP errors and timeouts. Recovery p95 was 66.5 ms versus 62.2 ms in normal traffic. The SQLite file was 643,072 bytes after shutdown, with 100 dataset records and an integrity check of `ok`. These data do not establish long-term memory stability, storage durability or resilience under failover.

## What changed during testing

Two exploratory runs on 17 December used the system interpreter with FastAPI 0.133.1, Uvicorn 0.41.0 and HTTPX 0.28.1. They exercised the new API under development. The old shared-table application cannot run this multi-owner workload. In the initial run, 3,720 requests completed without errors and the separate filtered spike was absent. In the follow-up, all 3,820 requests passed. Two more runs on 18 December used the project virtual environment. The second followed final changes to the API and analytical engine. Both passed all 3,820 checks. The table compares equivalent phases. These were single observations on a shared machine, with multiple changes between runs.

| p95 in milliseconds | Initial | After writer lock and public result cache | First venv run | Second venv run |
| --- | ---: | ---: | ---: | ---: |
| 100 simultaneous uploads | 2520.0 | 1697.4 | 2686.5 | 1587.7 |
| Sustained mixed workload | 446.1 | 122.4 | 163.5 | 113.9 |
| Repeated public sample spike | 1422.8 | 197.5 | 281.7 | 384.5 |
| Uncached filtered spike | Not run | 1248.2 | 1429.9 | 2464.4 |

The initial upload burst used only 0.23 CPU cores on average and had a long latency tail. [SQLite WAL](https://www.sqlite.org/wal.html) permits a single writer. A process-local writer lock queues competing transactions before SQLite busy retries, with BEGIN IMMEDIATE retained for atomic quota checks. Upload p95 varied across runs, so the evidence cannot establish a consistent write speedup. Measure lock wait, transaction time and durable disk latency separately before increasing limits.

The service now caches up to 64 validated, unfiltered public result plans. Filtered and private queries recompute. The private parse cache fits all 75,000 inventory cells in this experiment. The repeat and filtered spikes show why a single cached query is a poor predictor of fresh-analysis latency.

## Limits and follow-up

This short, closed-model test exercises APIs that supply the workspace. It excludes browser layout, chart rendering, real network distance, TLS termination, cold start, concurrent backups, large private files, provider inference and long-running traffic. Registration is paced. A simultaneous 100-user login burst was not tested. Before raising quotas or enabling hosted private use, repeat in isolated staging with durable storage, near-limit files, eviction pressure, a longer soak, separate open-arrival traffic and browser timings. Test account recovery and backup restoration independently.
